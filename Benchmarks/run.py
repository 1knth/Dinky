#!/usr/bin/env python3
"""Benchmarks ring against AeroSpace and upstream dinky on throwaway windows.

Every window manager gets the same windows (one AXTestHost process per window), a config with the same gaps and
key bindings, and the same operations. Nothing is asked of the window manager under test: `wmbench` watches the
windows through WindowServer and reports when they changed, so one stopwatch times all three.

    Benchmarks/run.py --aerospace <dir with AeroSpace.app and bin/aerospace> --dinky <dinky.app> [--only ring]
                      [--ring <binary>] [--scenes switch,six,...] [--quick] [--take-over]

The run takes over the desktop: workspaces flip for several minutes and the keyboard must be left alone.
`--take-over` asks the installed ring to step aside first (its layout is kept) and starts it again at the end.

`--ring` measures another build than the installed app; with `ring-msg` beside it, commands go through that.
`RING_CONFIG` in the environment is added to ring's config (`\n` between lines), and `RING_TRACE=1` has ring
write where each key binding's and command's time went to its log in the scratch directory.

What the stopwatch can see: `wmbench` asks WindowServer where the windows are, about once a millisecond, and
WindowServer answers a question only after it has finished what it was asked before. A time here is when
WindowServer was done with the change and everything queued with it, which is at or after the moment the
screen changed.
"""

import argparse
import ctypes
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WMBENCH = str(ROOT / "wmbench")
HOST = str(ROOT.parent / ".build/debug/AXTestHost")
RING_APP = "/Applications/ring.app"
TMP = os.environ.get("TMPDIR", "/tmp").rstrip("/")

# US ANSI virtual key codes for the bindings every config has.
KEYS = {"workspace 2": "19:alt", "workspace 3": "20:alt", "focus left": "4:alt", "focus right": "37:alt",
        "move left": "4:alt:shift", "move right": "37:alt:shift"}
WORKSPACES = (2, 3)


def log(text):
    print(time.strftime("%H:%M:%S"), text, flush=True)


def run(argv, **kwargs):
    return subprocess.run(argv, capture_output=True, text=True, **kwargs)


def pids_matching(pattern):
    out = run(["pgrep", "-f", pattern]).stdout.split()
    return [int(p) for p in out if int(p) != os.getpid()]


def wait_until(condition, seconds, what):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if condition():
            return
        time.sleep(0.05)
    raise RuntimeError(f"timed out waiting for {what}")


# ---------------------------------------------------------------------------------------------------------------
# Process accounting

class RUsage(ctypes.Structure):
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size", "resident_size",
        "phys_footprint", "proc_start_abstime", "proc_exit_abstime", "child_user_time", "child_system_time",
        "child_pkg_idle_wkups", "child_interrupt_wkups", "child_pageins", "child_elapsed_abstime",
        "diskio_bytesread", "diskio_byteswritten")]


class Timebase(ctypes.Structure):
    _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]


_libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
_libc = ctypes.CDLL("/usr/lib/libSystem.dylib")
_timebase = Timebase()
_libc.mach_timebase_info(ctypes.byref(_timebase))


def usage(pid):
    """CPU milliseconds used so far, wakeups so far, and memory now."""
    info = RUsage()
    if _libproc.proc_pid_rusage(pid, 2, ctypes.byref(info)) != 0:
        return None
    ticks = info.user_time + info.system_time
    return {"cpu_ms": ticks * _timebase.numer / _timebase.denom / 1e6,
            "wakeups": info.pkg_idle_wkups + info.interrupt_wkups,
            "footprint_mb": info.phys_footprint / 1048576, "rss_mb": info.resident_size / 1048576}


# ---------------------------------------------------------------------------------------------------------------
# The windows

class Host:
    """One AXTestHost process with one window, and a second window kept off screen for the open/close test."""

    def __init__(self, tag):
        self.process = subprocess.Popen([HOST, "--windows", "1", "--prefix", tag, "--keep-activation"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, bufsize=1)
        ready = self.process.stdout.readline().split()
        if len(ready) < 3 or ready[0] != "ready":
            raise RuntimeError(f"AXTestHost did not start: {ready}")
        self.pid = int(ready[1])
        self.wid = int(ready[2].split("=")[1])
        self.spare = None

    def say(self, line):
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        return self.process.stdout.readline().split()

    def make_spare(self):
        self.spare = int(self.say("open spare")[2])
        self.say("orderout spare")

    def close(self):
        try:
            self.process.stdin.close()
            self.process.wait(timeout=3)
        except Exception:
            self.process.kill()


def watch(wids, trigger=None, key=None, front=False, timeout=3000, settle=150):
    argv = [WMBENCH, "watch", "--wids", ",".join(str(w) for w in wids), "--timeout", str(timeout),
            "--settle", str(settle)]
    if front:
        argv.append("--front")
    if key:
        argv += ["--key", key]
    if trigger:
        argv += ["--exec", *trigger]
    out = run(argv, timeout=timeout / 1000 + 20)
    if out.returncode != 0:
        raise RuntimeError(f"wmbench failed: {out.stderr.strip()}")
    return json.loads(out.stdout)


def visible(window, display):
    if not window or not window["exists"] or not window["on"] or window["w"] * window["h"] == 0:
        return False
    dx, dy, dw, dh = display
    across = max(0, min(window["x"] + window["w"], dx + dw) - max(window["x"], dx))
    down = max(0, min(window["y"] + window["h"], dy + dh) - max(window["y"], dy))
    return across * down / (window["w"] * window["h"]) > 0.5


def states(result):
    """The watched state after each moment something changed: (time, windows by id, front pid)."""
    windows = {w["wid"]: w for w in result["first"]}
    front = result["front"]
    yield 0.0, dict(windows), front
    changes = result["changes"]
    i = 0
    while i < len(changes):
        t = changes[i]["t"]
        while i < len(changes) and changes[i]["t"] == t:
            change = changes[i]
            if "wid" in change:
                windows[change["wid"]] = change
            else:
                front = change["front"]
            i += 1
        yield t, dict(windows), front


def first_time(result, predicate):
    for t, windows, front in states(result):
        if predicate(windows, front):
            return t
    return None


def last_change(result):
    return result["changes"][-1]["t"] if result["changes"] else None


def snapshot(wids):
    result = watch(wids, timeout=1, settle=1)
    return {w["wid"]: w for w in result["first"]}, result["display"]


def front_pid():
    return int(run([WMBENCH, "front"]).stdout.strip() or 0)


def overlapping(frames):
    for i, (ax, ay, aw, ah) in enumerate(frames):
        for bx, by, bw, bh in frames[i + 1:]:
            if min(ax + aw, bx + bw) - max(ax, bx) > 2 and min(ay + ah, by + bh) - max(ay, by) > 2:
                return True
    return False


def visible_now(wids):
    windows, display = snapshot(wids)
    return {wid for wid in wids if visible(windows.get(wid), display)}


# ---------------------------------------------------------------------------------------------------------------
# The window managers

class Manager:
    name = ""
    pattern = ""

    def __init__(self, scratch):
        self.scratch = Path(scratch)
        self.scratch.mkdir(parents=True, exist_ok=True)
        self.pid = None
        self.log_path = self.scratch / f"{self.name}.log"

    def launch_command(self):
        raise NotImplementedError

    def answers(self):
        raise NotImplementedError

    def shell_launch(self):
        env, argv = self.launch_command()
        exports = " ".join(f"{k}={shell_quote(v)}" for k, v in env.items())
        command = " ".join(shell_quote(a) for a in argv)
        return ["/bin/sh", "-c", f"{exports} nohup {command} >> {shell_quote(str(self.log_path))} 2>&1 &"]

    def started(self):
        wait_until(lambda: pids_matching(self.pattern), 10, f"{self.name} to start")
        self.pid = pids_matching(self.pattern)[0]
        wait_until(self.answers, 20, f"{self.name} to answer")

    def stop(self):
        raise NotImplementedError

    def prepare(self):
        """Anything the desktop needs before the test windows open."""

    def wait_gone(self):
        pid = self.pid
        if pid is None:
            return
        try:
            wait_until(lambda: not alive(pid), 8, f"{self.name} to quit")
        except RuntimeError:
            os.kill(pid, signal.SIGKILL)
        self.pid = None

    def do(self, argv):
        return run(argv, timeout=10)

    def key(self, command):
        return KEYS[command]


def installed_ring_login_line():
    """The `start_at_login` line of the installed ring's config, so that the benchmark config asks for what is
    already so: the benchmark runs the installed app, and the login item belongs to the app, not the config."""
    config = Path.home() / ".config/ring/config"
    if config.exists():
        for line in config.read_text().splitlines():
            words = line.split()
            if len(words) == 2 and words[0] == "start_at_login":
                return line.strip() + "\n"
    return ""


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def shell_quote(text):
    return "'" + str(text).replace("'", "'\\''") + "'"


class Ring(Manager):
    name = "ring"

    def __init__(self, scratch, binary=f"{RING_APP}/Contents/MacOS/ring"):
        super().__init__(scratch)
        self.binary = binary
        self.socket = f"{TMP}/ring-bench.sock"
        self.config = self.scratch / "ring.config"
        self.home = self.scratch / "home-ring"
        self.home.mkdir(exist_ok=True)
        self.pattern = f"ring -c {self.config}"
        self.config.write_text(f"""ipc-socket {self.socket}
{installed_ring_login_line()}default_border none
default_floating_border none
gaps inner 8
focus_follows_mouse no
bindsym Mod1+2 workspace number 2
bindsym Mod1+3 workspace number 3
bindsym Mod1+h focus left
bindsym Mod1+l focus right
bindsym Mod1+Shift+h move left
bindsym Mod1+Shift+l move right
""" + os.environ.get("RING_CONFIG", "").replace("\\n", "\n") + "\n")

    def launch_command(self):
        # Only the test windows are managed, and state goes to a home of its own, not the installed ring's.
        env = {"RING_ONLY": "AXTestHost", "CFFIXED_USER_HOME": str(self.home)}
        for name in ("RING_TRACE", "RING_DEBUG"):
            if os.environ.get(name):
                env[name] = "1"
        return env, [self.binary, "-c", str(self.config)]

    def version(self):
        return run([self.binary, "--version"]).stdout.strip()

    def client(self):
        """`ring-msg` beside the binary when there is one: the same client, without the app's start-up."""
        small = Path(self.binary).with_name("ring-msg")
        return [str(small)] if small.exists() and not os.environ.get("RING_SLOW_CLIENT") else [self.binary, "msg"]

    def message(self, command):
        return [*self.client(), "-s", self.socket, command]

    def answers(self):
        return run(self.message("nop")).returncode == 0

    def workspace(self, number):
        return self.message(f"workspace number {number}")

    def focus(self, direction):
        return self.message(f"focus {direction}")

    def move(self, direction):
        return self.message(f"move {direction}")

    def send(self, wid, number):
        return self.message(f"[id={wid}] move container to workspace number {number}")

    def query(self):
        return [*self.client(), "-s", self.socket, "-t", "get_tree"]

    def stop(self):
        run(self.message("exit"))
        self.wait_gone()


class AeroSpace(Manager):
    name = "aerospace"

    def __init__(self, scratch, directory):
        super().__init__(scratch)
        self.app = f"{directory}/AeroSpace.app/Contents/MacOS/AeroSpace"
        self.cli = f"{directory}/bin/aerospace"
        self.config = self.scratch / "aerospace.toml"
        self.pattern = f"AeroSpace --config-path {self.config}"
        self.config.write_text("""start-at-login = false
after-startup-command = ['layout --root h_tiles']
enable-normalization-flatten-containers = true
enable-normalization-opposite-orientation-for-nested-containers = true
default-root-container-layout = 'tiles'
default-root-container-orientation = 'horizontal'
automatically-unhide-macos-hidden-apps = false

[gaps]
inner.horizontal = 8
inner.vertical = 8
outer.left = 8
outer.bottom = 8
outer.top = 8
outer.right = 8

[mode.main.binding]
alt-2 = 'workspace 2'
alt-3 = 'workspace 3'
alt-h = 'focus left'
alt-l = 'focus right'
alt-shift-h = 'move left'
alt-shift-l = 'move right'

# Every window that is not a test window floats on workspace 1, away from the test workspaces: AeroSpace's
# `focus right` goes to a floating window too, and a floating window is hidden and shown with its workspace.
[[on-window-detected]]
if.app-name-regex-substring = '^(?!AXTestHost$)'
run = ['layout floating', 'move-node-to-workspace 1']
""")

    def launch_command(self):
        return {}, [self.app, "--config-path", str(self.config)]

    def version(self):
        return run([self.app, "--version"]).stdout.strip()

    def answers(self):
        return run([self.cli, "list-workspaces", "--focused"]).returncode == 0

    def workspace(self, number):
        return [self.cli, "workspace", str(number)]

    def focus(self, direction):
        return [self.cli, "focus", direction]

    def move(self, direction):
        return [self.cli, "move", direction]

    def send(self, wid, number):
        return [self.cli, "move-node-to-workspace", "--window-id", str(wid), str(number)]

    def query(self):
        return [self.cli, "list-windows", "--all", "--json"]

    def stop(self):
        # SIGINT is the signal AeroSpace intercepts to bring every hidden window back before it goes.
        self.do(self.workspace(1))
        time.sleep(0.5)
        if self.pid:
            os.kill(self.pid, signal.SIGINT)
        self.wait_gone()


class Dinky(Manager):
    name = "dinky"

    def __init__(self, scratch, app):
        super().__init__(scratch)
        self.binary = f"{app}/Contents/MacOS/dinky"
        self.home = self.scratch / "home-dinky"
        self.pattern = f"{self.binary} app"
        config = self.home / ".config/dinky/dinky.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text("""start-at-login = false
workspaces = 3
default-layout = 'tiles'

[gaps]
inner = 8
outer = 8

[borders]
enabled = false

[animations]
enabled = false

# Every window that is not a test window is left floating.
[[rules]]
app-name = '^(?!AXTestHost$)'
run = 'layout floating'

[mode.main]
alt-2 = 'workspace 2'
alt-3 = 'workspace 3'
alt-h = 'focus left'
alt-l = 'focus right'
alt-shift-h = 'move left'
alt-shift-l = 'move right'
""")

    def prepare(self):
        # dinky's workspaces are macOS desktops, and it moves a window only from the desktop on screen. The test
        # windows open on the desktop on screen, so that has to be workspace 1's: macOS may have gone to another
        # one when the windows of the run before closed.
        subprocess.run(self.shell_launch())
        self.started()
        self.do(self.workspace(1))
        time.sleep(1.0)
        self.stop()
        time.sleep(1.0)

    def launch_command(self):
        # Its config, log and journal are read from the home directory, so it gets one of its own.
        return {"CFFIXED_USER_HOME": str(self.home)}, [self.binary, "app"]

    def version(self):
        plist = str(Path(self.binary).parent.parent / "Info.plist")
        return "dinky " + run(["defaults", "read", plist, "CFBundleShortVersionString"]).stdout.strip()

    def answers(self):
        return run([self.binary, "list-workspaces", "--focused"]).returncode == 0

    def workspace(self, number):
        return [self.binary, "workspace", str(number)]

    def focus(self, direction):
        return [self.binary, "focus", direction]

    def move(self, direction):
        return [self.binary, "move", direction]

    def send(self, wid, number):
        return [self.binary, "move-window-to-workspace", str(number), "--window-id", str(wid)]

    def query(self):
        return [self.binary, "list-windows", "--all"]

    def stop(self):
        self.do(self.workspace(1))
        time.sleep(0.5)
        if self.pid:
            os.kill(self.pid, signal.SIGTERM)
        self.wait_gone()


# ---------------------------------------------------------------------------------------------------------------
# The measurements

class Bench:
    def __init__(self, manager, quick, scenes=None):
        self.wm = manager
        self.quick = quick
        self.scenes = scenes
        self.hosts = {2: [], 3: []}
        self.results = {"manager": manager.name, "version": manager.version(), "samples": {}, "notes": []}

    def count(self, full):
        return max(4, full // 6) if self.quick else full

    def wids(self, workspace=None):
        if workspace is None:
            return [h.wid for hosts in self.hosts.values() for h in hosts]
        return [h.wid for h in self.hosts[workspace]]

    def note(self, text):
        log(f"  note: {text}")
        self.results["notes"].append(text)

    def record(self, name, sample):
        self.results["samples"].setdefault(name, []).append(sample)

    def with_cpu(self, name, operations, body):
        before = usage(self.wm.pid)
        body()
        after = usage(self.wm.pid)
        if before and after and operations:
            self.results.setdefault("cpu_ms_per_operation", {})[name] = (after["cpu_ms"] - before["cpu_ms"]) / operations

    # Set-up -------------------------------------------------------------------------------------------------

    def open_hosts(self, per_workspace):
        for workspace in WORKSPACES:
            while len(self.hosts[workspace]) < per_workspace:
                self.hosts[workspace].append(Host(f"bench{workspace}"))
        time.sleep(0.5)

    def place(self):
        """Sends every test window to its workspace and shows the first one."""
        for workspace in WORKSPACES:
            for host in self.hosts[workspace]:
                self.wm.do(self.wm.send(host.wid, workspace))
                time.sleep(0.15)
        self.show(WORKSPACES[0])

    def show(self, workspace):
        other = WORKSPACES[1] if workspace == WORKSPACES[0] else WORKSPACES[0]
        for _ in range(3):
            self.wm.do(self.wm.workspace(workspace))
            try:
                wait_until(lambda: visible_now(self.wids()) == set(self.wids(workspace)), 3, "the workspace")
                return
            except RuntimeError:
                self.wm.do(self.wm.workspace(other))
                time.sleep(0.3)
        raise RuntimeError(f"{self.wm.name}: workspace {workspace} does not show its windows: "
                           f"{sorted(visible_now(self.wids()))} visible, {sorted(self.wids(workspace))} expected")

    def describe(self, workspace):
        deadline = time.time() + 4
        previous = None
        while True:
            windows, display = snapshot(self.wids(workspace))
            frames = sorted((w["x"], w["y"], w["w"], w["h"]) for w in windows.values())
            if (frames == previous and not overlapping(frames)) or time.time() > deadline:
                break
            previous = frames
            time.sleep(0.3)
        log(f"  workspace {workspace} frames: {frames} on {display}")
        if overlapping(frames):
            raise RuntimeError(f"{self.wm.name}: the windows of workspace {workspace} overlap, so they are not tiled")
        return frames

    def focus_on(self, host):
        """Brings focus to the leftmost window with the manager's own `focus left`, however often that takes:
        a manager that wraps around goes from the left window to the right one first."""
        for _ in range(6):
            before = front_pid()
            if before == host.pid:
                time.sleep(0.2)
                return
            self.wm.do(self.wm.focus("left"))
            try:
                wait_until(lambda: front_pid() != before, 1, "focus")
            except RuntimeError:
                pass
            time.sleep(0.15)
        raise RuntimeError(f"{self.wm.name}: focus left does not reach window {host.wid} (front is {front_pid()})")

    def attempt(self, label, scenario):
        """One scenario failing is noted and the rest still run."""
        log(f"  {label}")
        try:
            scenario()
        except RuntimeError as error:
            self.note(f"{label}: {error}")

    def left_to_right(self, workspace):
        windows, _ = snapshot(self.wids(workspace))
        return sorted(self.hosts[workspace], key=lambda h: windows[h.wid]["x"])

    # Scenarios ----------------------------------------------------------------------------------------------

    def startup(self, measured_starts):
        wids = self.wids()
        for attempt in range(measured_starts):
            # Every start finds the windows where a person left them, not where the start before tiled them.
            for index, host in enumerate(h for hosts in self.hosts.values() for h in hosts):
                host.say(f"setframe w1 {160 + 36 * index} {140 + 36 * index} 420 300")
            time.sleep(0.8)
            result = watch(wids, trigger=self.wm.shell_launch(), timeout=25000, settle=1500)
            self.wm.started()
            settled = last_change(result)
            if settled is None:
                self.note("startup: no test window moved")
            else:
                self.record("startup", {"tiled": settled})
            if attempt + 1 < measured_starts:
                self.wm.stop()
                time.sleep(1.0)

    def switch(self, name, samples, via):
        a, b = WORKSPACES
        self.show(a)
        wids = self.wids()
        current = a

        def body():
            nonlocal current
            for index in range(samples + 3):
                target = b if current == a else a
                shown_set, hidden_set = set(self.wids(target)), set(self.wids(current))
                trigger = self.wm.workspace(target) if via == "command" else None
                key = self.wm.key(f"workspace {target}") if via == "key" else None
                result = watch(wids, trigger=trigger, key=key)
                display = result["display"]
                shown = first_time(result, lambda w, _f: all(visible(w.get(i), display) for i in shown_set)
                                   and not any(visible(w.get(i), display) for i in hidden_set))
                if not shown:
                    self.note(f"{name}: switch {index} to {target} did not show its windows ({shown})")
                    self.show(target)
                elif index >= 3:
                    self.record(name, {"shown": shown, "settled": last_change(result), "exited": result["exited"]})
                current = target
                time.sleep(0.1)

        self.with_cpu(name, samples + 3, body)
        self.show(a)

    def focus(self, name, samples, via):
        a = WORKSPACES[0]
        self.show(a)
        ordered = self.left_to_right(a)
        left, right = ordered[0], ordered[1]
        self.focus_on(left)

        def body():
            at_left = True
            for index in range(samples + 3):
                direction, target = ("right", right) if at_left else ("left", left)
                trigger = self.wm.focus(direction) if via == "command" else None
                key = self.wm.key(f"focus {direction}") if via == "key" else None
                result = watch([left.wid, right.wid], trigger=trigger, key=key, front=True, timeout=1500, settle=100)
                focused = first_time(result, lambda _w, front: front == target.pid)
                if not focused:
                    self.note(f"{name}: focus {direction} {index} did not reach the window ({focused}, front {result['front']})")
                elif index >= 3:
                    self.record(name, {"focused": focused, "exited": result["exited"]})
                at_left = not at_left
                time.sleep(0.08)

        self.with_cpu(name, samples + 3, body)

    def move(self, name, samples):
        a = WORKSPACES[0]
        self.show(a)
        self.focus_on(self.left_to_right(a)[0])
        wids = self.wids(a)

        def body():
            at_left = True
            for index in range(samples + 2):
                direction = "right" if at_left else "left"
                result = watch(wids, trigger=self.wm.move(direction), timeout=2000)
                changed = {c["wid"] for c in result["changes"] if "wid" in c}
                if len(changed) < 2:
                    self.note(f"{name}: move {direction} {index} changed {len(changed)} windows")
                elif index >= 2:
                    self.record(name, {"settled": last_change(result), "first": result["changes"][0]["t"],
                                       "exited": result["exited"]})
                at_left = not at_left
                time.sleep(0.1)

        self.with_cpu(name, samples + 2, body)

    def send(self, samples):
        a, b = WORKSPACES
        self.show(a)
        wids = self.wids(a)
        subject = self.left_to_right(a)[0].wid

        def body():
            for index in range(samples + 1):
                away = watch(wids, trigger=self.wm.send(subject, b), timeout=2500)
                display = away["display"]
                hidden = first_time(away, lambda w, _f: not visible(w.get(subject), display))
                time.sleep(0.15)
                back = watch(wids, trigger=self.wm.send(subject, a), timeout=2500)
                shown = first_time(back, lambda w, _f: visible(w.get(subject), display))
                if not hidden or not shown:
                    self.note(f"send {index}: the window did not leave and come back")
                elif index >= 1:
                    self.record("send away", {"hidden": hidden, "settled": last_change(away), "exited": away["exited"]})
                    self.record("send back", {"shown": shown, "settled": last_change(back), "exited": back["exited"]})
                time.sleep(0.15)

        self.with_cpu("send", 2 * (samples + 1), body)

    def open_close(self, samples):
        a = WORKSPACES[0]
        self.show(a)
        host = self.hosts[a][0]
        if host.spare is None:
            host.make_spare()
            time.sleep(1.0)
        wids = self.wids(a) + [host.spare]

        def one(command):
            result = {}
            worker = threading.Thread(target=lambda: result.update(watch(wids, timeout=4000, settle=300)))
            worker.start()
            time.sleep(0.12)
            host.say(command)
            worker.join()
            return result

        def body():
            for index in range(samples + 1):
                opened = one("reopen spare")
                display = opened["display"]
                appeared = first_time(opened, lambda w, _f: visible(w.get(host.spare), display))
                time.sleep(0.3)
                closed = one("orderout spare")
                vanished = first_time(closed, lambda w, _f: not visible(w.get(host.spare), display))
                if not appeared or not vanished:
                    self.note(f"open/close {index}: the window did not appear and vanish")
                elif index >= 1:
                    tiled = last_change(opened) - appeared
                    reflowed = last_change(closed) - vanished
                    self.record("open", {"tiled": tiled, "changed": len({c["wid"] for c in opened["changes"]})})
                    self.record("close", {"reflowed": reflowed, "changed": len({c["wid"] for c in closed["changes"]})})
                time.sleep(0.3)

        self.with_cpu("open_close", 2 * (samples + 1), body)

    def queries(self, samples):
        argv = self.wm.query()
        for _ in range(3):
            run(argv)
        for _ in range(samples):
            start = time.perf_counter()
            run(argv)
            self.record("query", {"ms": (time.perf_counter() - start) * 1000})

    def idle(self, seconds):
        before = usage(self.wm.pid)
        time.sleep(seconds)
        after = usage(self.wm.pid)
        if before and after:
            self.results["idle"] = {"seconds": seconds, "cpu_percent": (after["cpu_ms"] - before["cpu_ms"]) / (seconds * 10),
                                    "wakeups_per_second": (after["wakeups"] - before["wakeups"]) / seconds,
                                    "footprint_mb": after["footprint_mb"], "rss_mb": after["rss_mb"]}

    # The whole run ------------------------------------------------------------------------------------------

    def run(self):
        wm = self.wm
        log(f"== {wm.name} ({self.results['version']})")
        try:
            wm.prepare()
            self.open_hosts(2)
            wants = lambda scene: self.scenes is None or scene in self.scenes
            log("  startup")
            self.startup((1 if self.quick else 5) if wants("startup") else 1)
            self.place()
            first = self.describe(WORKSPACES[0])
            self.results["frames"] = {"two windows": first}
            if wants("switch"):
                log("  workspace switch, 2 windows each")
                self.switch("switch (command)", self.count(40), "command")
                self.switch("switch (key)", self.count(40), "key")
            if wants("focus"):
                self.attempt("focus by command", lambda: self.focus("focus (command)", self.count(40), "command"))
                self.attempt("focus by key", lambda: self.focus("focus (key)", self.count(40), "key"))
            if wants("move"):
                self.attempt("move", lambda: self.move("move (command)", self.count(30)))
            if wants("send"):
                self.attempt("send to workspace", lambda: self.send(self.count(20)))
            if wants("open"):
                self.attempt("open and close", lambda: self.open_close(self.count(12)))
            if wants("query"):
                log("  queries")
                self.queries(self.count(40))
            if wants("idle"):
                log("  idle")
                self.idle(4 if self.quick else 20)
            if wants("six"):
                log("  workspace switch, 6 windows each")
                self.open_hosts(6)
                time.sleep(1.5)
                self.place()
                self.results["frames"]["six windows"] = self.describe(WORKSPACES[0])
                self.switch("switch, 6 windows (command)", self.count(30), "command")
                self.switch("switch, 6 windows (key)", self.count(30), "key")
            self.results["end"] = usage(wm.pid)
        finally:
            for hosts in self.hosts.values():
                for host in hosts:
                    host.close()
            time.sleep(0.5)
            if wm.pid or pids_matching(wm.pattern):
                wm.pid = wm.pid or pids_matching(wm.pattern)[0]
                try:
                    wm.stop()
                except Exception as error:
                    log(f"  could not stop {wm.name} cleanly: {error}")
        return self.results


def other_tilers():
    names = []
    for pattern, name in (("AeroSpace.app/Contents/MacOS/AeroSpace", "AeroSpace"), ("dinky.app/Contents/MacOS/dinky", "dinky"),
                          ("yabai", "yabai"), ("Amethyst", "Amethyst")):
        if pids_matching(pattern):
            names.append(name)
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aerospace", help="directory with AeroSpace.app and bin/aerospace")
    parser.add_argument("--dinky", help="path to upstream dinky.app")
    parser.add_argument("--ring", help="a ring binary to measure instead of the installed app's")
    parser.add_argument("--scenes", help="comma separated: startup,switch,focus,move,send,open,query,idle,six (default all)")
    parser.add_argument("--only", action="append", choices=["ring", "aerospace", "dinky"])
    parser.add_argument("--quick", action="store_true", help="a sixth of the samples, to check the set-up")
    parser.add_argument("--take-over", action="store_true", help="ask the installed ring to step aside, and start it again after")
    parser.add_argument("--scratch", default=f"{TMP}/wm-bench")
    parser.add_argument("--out", default=str(ROOT / "results" / time.strftime("%Y-%m-%d-%H%M%S")))
    args = parser.parse_args()

    scratch = Path(args.scratch)
    managers = []
    wanted = args.only or ["ring", "aerospace", "dinky"]
    if "ring" in wanted:
        managers.append(Ring(scratch, args.ring) if args.ring else Ring(scratch))
    if "aerospace" in wanted:
        managers.append(AeroSpace(scratch, args.aerospace))
    if "dinky" in wanted:
        managers.append(Dinky(scratch, args.dinky))

    installed = pids_matching(f"{RING_APP}/Contents/MacOS/ring")
    if installed and not args.take_over:
        sys.exit("the installed ring is running; pass --take-over to have it step aside for the run")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    machine = {"macos": run(["sw_vers", "-productVersion"]).stdout.strip(),
               "model": run(["sysctl", "-n", "hw.model"]).stdout.strip(),
               "chip": run(["sysctl", "-n", "machdep.cpu.brand_string"]).stdout.strip(),
               "power": run(["pmset", "-g", "batt"]).stdout.strip().splitlines()[0],
               "low_power_mode": "lowpowermode         1" in run(["pmset", "-g"]).stdout,
               "date": time.strftime("%Y-%m-%d %H:%M:%S"), "quick": args.quick}
    (out / "machine.json").write_text(json.dumps(machine, indent=1))
    awake = subprocess.Popen(["caffeinate", "-d", "-i", "-u"])
    try:
        if installed:
            log("asking the installed ring to step aside")
            for pid in installed:
                os.kill(pid, signal.SIGUSR1)
            wait_until(lambda: not pids_matching(f"{RING_APP}/Contents/MacOS/ring"), 10, "ring to step aside")
            time.sleep(1.0)
        running = other_tilers()
        if running:
            sys.exit(f"other window managers are running: {', '.join(running)}")
        for manager in managers:
            try:
                results = Bench(manager, args.quick, set(args.scenes.split(",")) if args.scenes else None).run()
            except Exception as error:
                log(f"{manager.name} failed: {error}")
                results = {"manager": manager.name, "failed": str(error)}
            (out / f"{manager.name}.json").write_text(json.dumps(results, indent=1))
            time.sleep(2.0)
    finally:
        awake.terminate()
        if installed:
            log("starting the installed ring again")
            subprocess.run(["open", "-n", "-a", RING_APP])
    log(f"results in {out}")


if __name__ == "__main__":
    main()
