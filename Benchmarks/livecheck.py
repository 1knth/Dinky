#!/usr/bin/env python3
"""Drives a ring on throwaway windows through the things that touch Spaces and says what went wrong.

    Benchmarks/livecheck.py [--ring <binary>] [--from <older binary>] [--take-over]

Tabbed containers, moving a window to another workspace, fullscreen, a restart, a crash, and a clean exit, each
checked against what WindowServer has on screen. With `--from`, the windows are first arranged by an older ring,
and the one under test takes over from it with `--replace`, as an update of the installed app does.

Like run.py it takes over the desktop for a minute. `--take-over` asks the installed ring to step aside first.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from run import (RING_APP, TMP, WMBENCH, Host, Ring, front_pid, log, pids_matching, run, snapshot, visible, wait_until)

SPACES = str(Path(__file__).resolve().parent / "spaces")
failures = []


def check(what, ok, detail=""):
    log(f"  {'ok  ' if ok else 'FAIL'} {what}{'' if ok else ': ' + str(detail)}")
    if not ok:
        failures.append(what)


def on_screen(wids):
    windows, display = snapshot(wids)
    return {wid for wid in wids if visible(windows.get(wid), display)}


def spaces():
    """The ids of the main display's user Spaces, as the `spaces` tool lists them."""
    words = run([SPACES, "list"]).stdout.splitlines()[0].split()
    return sorted(int(word.split(":")[0]) for word in words[2:] if word.endswith(":0"))


def expect_screen(what, wids, wanted, seconds=2.0):
    deadline = time.time() + seconds
    seen = None
    while time.time() < deadline:
        seen = on_screen(wids)
        if seen == set(wanted):
            break
        time.sleep(0.05)
    check(what, seen == set(wanted), f"on screen {sorted(seen)}, wanted {sorted(wanted)}")


def expect_front(what, pid, seconds=1.0):
    deadline = time.time() + seconds
    seen = None
    while time.time() < deadline:
        seen = front_pid()
        if seen == pid:
            break
        time.sleep(0.03)
    check(what, seen == pid, f"front app is {seen}, wanted {pid}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ring", default=f"{RING_APP}/Contents/MacOS/ring")
    parser.add_argument("--from", dest="older", help="an older ring binary to take over from")
    parser.add_argument("--take-over", action="store_true")
    parser.add_argument("--config", default="", help="extra config lines")
    args = parser.parse_args()

    installed = pids_matching(f"{RING_APP}/Contents/MacOS/ring")
    if installed and not args.take_over:
        sys.exit("the installed ring is running; pass --take-over to have it step aside for the run")
    awake = subprocess.Popen(["caffeinate", "-d", "-i", "-u"])
    scratch = Path(f"{TMP}/wm-livecheck")
    subprocess.run(["rm", "-rf", str(scratch)])
    hosts = []
    wm = None
    try:
        if installed:
            for pid in installed:
                os.kill(pid, signal.SIGUSR1)
            wait_until(lambda: not pids_matching(f"{RING_APP}/Contents/MacOS/ring"), 10, "ring to step aside")
            time.sleep(1.0)
        before = spaces()
        wm = Ring(scratch, args.older or args.ring)
        if args.config:
            with open(wm.config, "a") as config:
                config.write(args.config.replace("\\n", "\n") + "\n")
        hosts = [Host(f"live{n}") for n in range(4)]
        a, b, c, d = (h.wid for h in hosts)
        wids = [a, b, c, d]
        time.sleep(0.5)
        subprocess.run(wm.shell_launch())
        wm.started()
        time.sleep(1.0)

        def msg(command):
            out = run(wm.message(command))
            if '"success":false' in out.stdout.replace(" ", ""):
                check(f"command '{command}'", False, out.stdout.strip())
            time.sleep(0.15)

        for wid, workspace in ((a, 2), (b, 2), (c, 3), (d, 3)):
            msg(f"[id={wid}] move container to workspace number {workspace}")
        msg("workspace number 2")
        expect_screen("workspace 2 shows its two windows", wids, {a, b})

        if args.older:
            log(f"  taking over with {args.ring}")
            wm.binary = args.ring
            env, argv = wm.launch_command()
            exports = " ".join(f"{k}='{v}'" for k, v in env.items())
            subprocess.run(["/bin/sh", "-c", f"{exports} nohup '{args.ring}' -c '{wm.config}' --replace >> '{wm.log_path}' 2>&1 &"])
            time.sleep(2.5)
            wm.pid = pids_matching(wm.pattern)[0]
            expect_screen("after the takeover workspace 2 still shows its two windows", wids, {a, b})
            msg("workspace number 3")
            expect_screen("and workspace 3 its own", wids, {c, d})
            msg("workspace number 2")
            expect_screen("and back", wids, {a, b})

        pid = {h.wid: h.pid for h in hosts}
        msg("workspace number 3")
        expect_screen("workspace 3 shows its two windows", wids, {c, d})
        msg(f"[id={d}] focus")
        expect_front("a focused window has the keyboard", pid[d])
        msg("workspace number 2")
        expect_screen("back on workspace 2", wids, {a, b})
        msg(f"[id={b}] focus")
        expect_front("on workspace 2 too", pid[b])
        msg("workspace number 3")
        expect_front("a switch gives the keyboard to the window that had it there", pid[d])
        if os.environ.get("STOP_AFTER_FOCUS"):
            raise SystemExit("stopping after the focus steps")
        msg(f"[id={c}] floating enable")
        msg(f"[id={c}] focus")
        expect_front("a floating window takes the keyboard", pid[c])
        msg("workspace number 2")
        expect_front("back: the tiled one", pid[b])
        msg("workspace number 3")
        expect_front("and to the floating window again", pid[c])
        expect_screen("with both of its workspace on screen", wids, {c, d})
        msg(f"[id={c}] floating disable")
        msg("workspace number 2")

        msg(f"[id={a}] focus")
        msg("layout tabbed")
        expect_screen("a tabbed container shows one window", wids, {a})
        msg("focus right")
        expect_screen("the other tab", wids, {b})
        msg("workspace number 3")
        expect_screen("workspace 3 while 2 is tabbed", wids, {c, d})
        msg("workspace number 2")
        expect_screen("the tab that was showing shows again", wids, {b})
        msg("layout toggle split")
        expect_screen("split again: both", wids, {a, b})

        msg(f"[id={a}] move container to workspace number 3")
        expect_screen("a window sent away leaves the screen", wids, {b})
        msg("workspace number 3")
        expect_screen("and is on the other workspace", wids, {a, c, d})
        msg(f"[id={a}] move container to workspace number 2")
        expect_screen("sent back", wids, {c, d})
        msg("workspace number 2")
        expect_screen("workspace 2 has both again", wids, {a, b})

        msg(f"[id={a}] focus")
        msg("fullscreen toggle")
        expect_screen("fullscreen covers the other window", wids, {a})
        msg("fullscreen toggle")
        expect_screen("and uncovers it", wids, {a, b})
        msg("floating toggle")
        expect_screen("a floating window stays on screen", wids, {a, b})
        msg("floating toggle")

        # macOS full screen takes the window to a Space of its own and back, each with a second of animation.
        # It is granted to the focused window, once it has had focus for a moment.
        msg(f"[id={a}] focus")
        time.sleep(0.8)
        expect_front("the window about to go full screen has the keyboard", pid[a])
        hosts[0].say("fullscreen w1")
        time.sleep(2.5)
        check("a window in macOS full screen fills the display", snapshot([a])[0][a]["w"] >= snapshot([a])[1][2] - 2,
              snapshot([a])[0][a])
        hosts[0].say("fullscreen w1")
        time.sleep(2.5)
        expect_screen("out of macOS full screen both windows are back", wids, {a, b}, seconds=4)
        frames = sorted((w["x"], w["w"]) for w in snapshot([a, b])[0].values())
        check("and tiled side by side", frames[0][0] + frames[0][1] <= frames[1][0], frames)
        msg("workspace number 3")
        expect_screen("and the other workspace still switches in", wids, {c, d})
        msg("workspace number 2")
        expect_screen("and out", wids, {a, b})

        msg("workspace number 5")
        expect_screen("an empty workspace shows nothing", wids, set())
        msg("workspace number 2")
        expect_screen("and back", wids, {a, b})

        log("  restart")
        run(wm.message("restart"))
        time.sleep(2.5)
        wm.pid = pids_matching(wm.pattern)[0]
        expect_screen("after a restart the same windows are on screen", wids, {a, b})
        msg("workspace number 3")
        expect_screen("and the other workspace is intact", wids, {c, d})

        log("  crash")
        time.sleep(1.5)  # the state is written a second after a change
        os.kill(wm.pid, signal.SIGKILL)
        time.sleep(0.8)
        expect_screen("a ring that died leaves the screen as it was", wids, {c, d}, seconds=0.5)
        subprocess.run(wm.shell_launch())
        wm.started()
        time.sleep(1.5)
        expect_screen("the next one picks up where it left off", wids, {c, d})
        msg("workspace number 2")
        expect_screen("with the hidden workspace intact", wids, {a, b})

        log("  exit")
        made = len(spaces()) - len(before)
        check("it made Spaces to keep windows on", made >= 1, f"{made} more Spaces than before")
        wm.stop()
        time.sleep(1.0)
        expect_screen("after exit every window is on screen", wids, {a, b, c, d})
        check("and the Spaces it made are gone", spaces() == before, f"{spaces()} now, {before} before")
        wm = None
    finally:
        for host in hosts:
            host.close()
        if wm is not None and (wm.pid or pids_matching(wm.pattern)):
            wm.pid = wm.pid or pids_matching(wm.pattern)[0]
            try:
                wm.stop()
            except Exception as error:
                log(f"  could not stop ring cleanly: {error}")
        awake.terminate()
        if installed:
            log("starting the installed ring again")
            subprocess.run(["open", "-n", "-a", RING_APP])
    log("all good" if not failures else f"{len(failures)} failed: {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
