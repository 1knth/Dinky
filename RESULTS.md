# Spike results

Run on 24 September 2026 in a Tart VM (`dinky`, cloned from `tuna-golden-gate-base`): macOS 27.0 build 26A5416b, SIP **disabled** (how the Cirrus Labs images ship), 1024x768 display at 2x, admin logged in on the console. The binary was built on the host (27.0 build 26A428, SIP on) and copied in. Commands ran over SSH with Accessibility, Screen Recording, Post Event and Apple Events granted to `/usr/libexec/sshd-keygen-wrapper` in the guest's TCC database. `mru-spaces` was set to false; the switch-on-activate setting and Reduce Motion were left at defaults.

The host itself has not been tested. Both differences from the plan's target (beta build, SIP off) should be closed by rerunning on the host.

## Step 1, `ls`: pass

Displays, Spaces and window membership matched Mission Control throughout.

## Step 2, `switch`: pass via mimi's swipe

| Path | Adjacent | Two away | 10 rapid alternations |
|---|---|---|---|
| Tuna swipe | timeout, Dock ignores it | timeout | not run |
| mimi augmented swipe | lands, screen changes | lands | min 41, median 66, max 99 ms, 0 timeouts |
| bridged set-current-Space | see below | not run | 13 to 34 ms but see below |

Tuna's form (no IOHID payload) is ignored by the Dock on this build, as mimi's comments say. mimi's form with the serialized IOHID payload and velocity 9999 works every time. Two-away switches take about 128 ms median because mimi waits 30 ms between steps.

The bridged `SLSBridgedManagedDisplaySetCurrentSpaceOperation` changes the Space ID that SkyLight reports but only sometimes changes the screen. Pixel sampling showed it never switched the display from Space 1 to 2, even after 3 s and a click, while it did switch from 2 back to 1 every time. Not usable.

Latency is measured to `SLSManagedDisplayGetCurrentSpace` flipping, a lower bound on the visual switch.

## Step 3, `move`: pass

All through `SLSBridgedMoveWindowsToManagedSpaceOperation`, no fallback. Every case landed in 3 to 14 ms with membership correct in `ls` and in Mission Control:

- move away, move back from the hidden Space, move and follow (follow via mimi swipe, 78 ms)
- frontmost window moved away: the app stays frontmost, the current Space does not change
- one TextEdit window moved while its sibling stayed on the source Space
- a TextEdit window with a Save sheet open: the sheet moved with it and was usable on the other Space
- the same window moved back and forth 5 times: all landed, max 10 ms

## Step 4, `focus`: pass with a caveat

- AX raise plus activate: hits for two windows of one app on the same Space, and with the sibling on another Space, without changing the Space.
- yabai's private path alone often misses when the app is not frontmost. With an AX raise added after it, which yabai also does, it hits in every same-Space case.
- Neither path can focus a window on another Space. AX does not list it, and the private path does nothing. Neither pulls the current Space away. A window manager must switch first, which is what we want.

## Step 5, `tile`: pass

Five windows on Space 1 landed where computed except for known size refusals: Safari enforces a 574 pt minimum width in a 512 pt column, and Terminal snaps to its character grid. Neither blocked the other windows. Two Spaces tiled separately and switched between with mimi's swipe felt like a working tiler in screenshots.

## Decision

All five gates pass on this VM. The winning paths are mimi's augmented Dock swipe for switching, the bridged operation for moving, and AX raise for focus. Rerun on the host with SIP on before starting the real app.

## Addendum, 25 September: Mission Control's own shortcuts instead of the swipe

Added `--path keys` (Control-Left/Right, one keystroke per step) and `--path number` (Control-N). Findings in the same VM:

- Synthetic Control-Arrow is ignored unless the events carry the secondary-fn flag as well as Control (the hotkey is registered with flags 0x840000, since arrow keys carry fn on Apple keyboards). Modifier flags-changed events alone do not help. With the fn bit it works every time.
- Control-N is off by default. Enabling symbolic hotkeys 118 to 120 through `defaults` and restarting the Dock or running `activateSettings -u` did not take effect within the session, so it was not measured.
- Latency, Control-Arrow, adjacent, 10 alternations: min 554, median 558, max 601 ms to the Space ID flip. Two away: about 610 ms. Two keystrokes posted back to back: 738 ms, and it lands on the right Space.
- Visual settle, sampled every 100 ms: the target Space is on screen by about 290 ms with the keys path, and the Space ID flips only when the slide animation ends. With mimi's swipe the screen has already changed at the first 32 ms sample.
- Reduce Motion set through `defaults` made no measurable difference, but that setting may also need a logout to apply.

The keyboard route is the plain, supported way to switch and it works, but it is roughly 10x slower to the eye than the high-velocity swipe, which skips the animation entirely.

## Addendum, 25 September: Cmd-Tab and Dock activation

Cmd-Tab or a Dock click on an app whose windows are on another Space makes macOS switch there with its own slide, because of the "When switching to an application, switch to a Space with open windows" setting (`com.apple.dock workspaces-auto-swoosh`). With the setting on, activating TextEdit from another Space took about 294 ms to the Space ID flip, plus the animation.

With the setting off, macOS only activates the app. The `dinky hotkeys` daemon now observes `NSWorkspace.didActivateApplicationNotification`, finds the app's frontmost normal window through the CG window list and its Space through SkyLight, and swipes there with the mimi path. Measured through a coarse polling loop: TextEdit 77 ms, Terminal 62 ms, with the app frontmost afterwards. So every route to another Space, keyboard, Cmd-Tab or Dock, can go through the fast switch. Not yet tested: apps with windows on several Spaces, activation of an app with no windows, and what the real Cmd-Tab switcher does versus `open -a`.

## Display targeting for switching

Research from source only; there is no two-display machine to test on, and the VM has one display. Checkouts: mimi 1107d3e, yabai dd84572, bobrwm 537627f, Tuna as of 25 September.

**1. Which display the Dock swipes.** The display under the cursor. None of the four projects routes the swipe any other way:

- mimi `MimiFocusSpaceUsingGesture` (internal/native/space.m:487) finds the cursor's display (`mimiCursorDisplayID`, space.m:110-124, `SLSGetCurrentCursorLocation` plus `CGGetDisplaysWithPoint`) and warps if the target differs (space.m:493-502). Its comment at space.m:504-506: "Swipe gestures navigate spaces on the active display only", which is why it computes indices on the target display only after the warp.
- yabai's SIP-on path, `space_manager_focus_space_using_gesture` (src/space_manager.c:927-983, added 18 April 2026 in 7c4c5ba "#2780 implement space --focus with SIP enabled"), does the same: `cur_did = display_manager_cursor_display_id()` (display_manager.c:232-237), then `if (focus_display) CGWarpMouseCursorPosition(point);` (space_manager.c:939-942). `space_manager_focus_space` falls back to it when the scripting addition is unavailable (space_manager.c:1001-1006).
- bobrwm `routeDockSwipeToDisplay` (src/skylight.zig:843-859), called before any multi-step swipe (skylight.zig:251), returns early when the cursor is already on the display and otherwise warps to the display's centre. The function name states the assumption.
- Tuna has no targeting at all. `cursorDisplayIdentifier` (app/SystemExtension/SpacesRuntime.swift:146-155) takes `CGEvent(source: nil).location` and passes that display to `CGSCopyManagedDisplaySpaces` (SpacesRuntime.swift:55-63) only to read the current index and count; the swipe itself (SpacesRuntime.swift:109-143) carries no display. It works because the Dock swipes that same cursor display.

**2. Does the event name a display?** No. The CGEvent fields set are the type, HID type, motion, phase and phase alias, progress, `PositionX` = 0.1, `ZoomDeltaY` = 3 and, on the ended phase, velocity (mimi space.m:360-366 and 431-449). `PositionX` is a normalised trackpad position ("empirically required", space.m:365), not a screen point, and `PositionY` is never set. Field 169, `kCGEventSourceUnixProcessIDAlias`, gets `mach_absolute_time()` (space.m:443), a timestamp-like value rather than a display. The IOHID payload (mimi dockswipe.m:23-58, filled at 136-145) is a queue header (timestamp, a `senderID` left at 0, options, event count) plus a fluid-touch gesture record (position, swipe mask, motion, flavor, progress) and a velocity record, with no display field. So the only display information the Dock gets is where the cursor is: the event's location, which `CGEventCreate(NULL)` fills with the current pointer position, or the WindowServer's own cursor position. Not the display with the key window: all three projects that target a display move the cursor, not focus.

**3. What each does when the target is not the cursor's display.**

- mimi warps and does not restore the cursor: `CGWarpMouseCursorPosition(point);` then `mimiPumpRunLoop(kMimiSpaceGestureProcessingDelay);` (30 ms, space.m:497-502), posts the swipes, waits (space.m:579), then `mimiSetActiveMenuBarDisplay(new_did)` (`SLSSetActiveMenuBarDisplayIdentifier`, space.m:128-136) and, if the display's Space is still wrong, a synthetic left click at the display centre (space.m:580-594). There is one `CGWarpMouseCursorPosition` in the file and no restore.
- yabai: the same without the wait. `if (focus_display) CGWarpMouseCursorPosition(point);`, the swipes, then `display_manager_set_active_display_id(new_did); if (space_manager_active_space() != new_sid) { CGPostMouseEvent(point, false, 1, true); CGPostMouseEvent(point, false, 1, false); }` (space_manager.c:942-980). No restore. `CGAssociateMouseAndMouseCursorPosition` appears nowhere in yabai (nor in mimi, bobrwm or Tuna).
- bobrwm: warp only, `return c.CGWarpMouseCursorPosition(center) == c.kCGErrorSuccess;` (skylight.zig:858). No restore, no menu bar or click follow-up.
- Tuna: nothing; it always acts on the cursor's display.

**What dinky does now** (Sources/DinkyPrivate/switch.m). `dinky_switch_to_space_index` looks up `displayUUID` in `dinky_displays()` and refuses with `switch: no display with UUID ...` on stderr when it is not there, for every path. The mimi path, `mimi_post_swipes`, checks whether the pointer is inside the target display's bounds. If it is, nothing changes from before. If not, it warps the pointer to the display's centre, waits 30 ms as mimi does, posts the swipes, waits 30 ms after the last one as well so the Dock reads them before the pointer moves, warps the pointer back, and calls `CGAssociateMouseAndMouseCursorPosition(true)` to end the short freeze of real mouse movement a warp causes. Restoring is dinky's own choice; none of the sources do it. It does not copy the menu-bar and click follow-up from mimi and yabai, because dinky switches the focused display, which should already own the menu bar; step 6 below checks that. The Tuna, bridged, keys and number paths are unchanged. In the VM (one display, pointer always on it) `switch 2` and `switch 1` with `--path mimi` still land, and `--times 10` landed 10 of 10, median 110 ms, just after a VM reboot.

Untested alternative: set the swipe events' location (`CGEventSetLocation`) to the target display instead of moving the pointer. No source does this, and it only helps if the Dock reads the event location rather than the WindowServer cursor. Worth one try on two displays if the warp flicker bothers.

**Test procedure for the host with two displays**

Setup: two displays attached, "Displays have separate Spaces" on (the default), at least 2 Spaces on each display, `mru-spaces` false, `swift build` done. Run everything from the repo with `.build/debug/dinky`. `dinky switch` always acts on the main display (the one with the menu bar in System Settings > Displays, Switch.swift:47), so the display under test is chosen by moving the pointer, not by a flag. `sleep 3;` gives you time to move the pointer after pressing Return.

1. Build and launch the app (`just bundle`, open `build/dinky.app`, grant Accessibility). `dinky list-displays` must show two displays, one marked main and one focused; `dinky list-workspaces` shows each display's Spaces with the current one starred. Note both current Spaces.
2. Pointer on the focused display: `dinky workspace 2`. Expect that display on workspace 2 within about 100 ms, the other display unchanged, and the pointer not moving. `dinky workspace 1` to go back.
3. The case this ticket is about: click a window on display A so A has focus, then move the pointer to display B and leave it still; run `sleep 3; dinky workspace 2` from a terminal on either display (the terminal window's display is what has focus, so put the terminal on A). Expect A on workspace 2, B unchanged, and the pointer back where you left it after at most a brief flicker to A's centre. `dinky list-workspaces` should agree.
4. With the pointer still on B: ten alternating `dinky workspace 2` and `dinky workspace 1` runs back to back. Expect A to settle on the last one and B never to change.
5. Keep moving the mouse on B during a `sleep 3; dinky workspace 2`. Expect the switch on A and the pointer not to stick or freeze after it jumps back.
6. After step 3, note which display shows the active menu bar and which window has keyboard focus. Expect both unchanged. If the menu bar moved to A, record it: mimi and yabai set it explicitly after a warp.
7. `dinky move-window-to-display next` on a tiled window, then `--follow` on another. Expect the window to land on the other display's current workspace, both displays re-tiled, and focus on the moved window in the follow case.
8. Swap which display is main in System Settings > Displays > Arrange and repeat steps 2, 3 and 7. Move the menu bar back afterwards.
9. If step 3 switches B instead, or times out: the warp did not reach the Dock in time. Record the output; the next things to try are a longer wait after the warp in `mimi_post_swipes`, then the `CGEventSetLocation` alternative above.

Pass means steps 3, 4 and 7 behave as described. Then close din-8j6i.

**Host run, 28 September 2026.** macOS 27.0 build 26A428, SIP on, Apple M1 Max with the lid closed. Two externals: PG27UCDM at 2560x1440 as main, and LS24D60xU rotated to 1440x2560 portrait, placed left of main at (-1440, -647). "Displays have separate Spaces" on, `mru-spaces` false. Main had 5 workspaces and the portrait display 1 (`[display.secondary] workspaces = 1`). Pointer moved with synthetic mouseMoved events; commands ran from a Ghostty window on main. The user was working on the machine during the run.

| Step | Result |
|---|---|
| 1 | Pass. Two displays, main marked, each with its current Space. |
| 2 | Pass. Pointer on main: `workspace 1` landed in 160 ms, no warp. |
| 3 | Pass. Pointer on the portrait display, focus on main: main switched (184 ms), the portrait display kept its Space, the pointer ended where it was left. |
| 4 | Pass. Ten alternating switches with the pointer on the portrait display: 10 of 10 landed on main in 93 to 176 ms, the pointer read the same after every one. |
| 5, 6, 8 | Not run. They need a hand on the mouse, eyes on the menu bar, and System Settings. |
| 7 | Pass for `--follow`: the window moved to the portrait display's workspace, both displays re-tiled, focus followed. Plain `move-window-to-display` not run. |

0.7 s after step 4's last switch, the follower logged `activate Helium: followed 1 -> 2` and took main back to workspace 2, where Helium's window was. The same happened 2.6 s after a single switch in step 2. With the user active it is not clear whether these were their activations; din-ame0 has the trail.

Found and fixed in the same run: a display connected after launch never got its workspaces, since the count was only ensured at launch and on reload. The app now ensures it a second after a new display appears. `[display.<pattern>]` tables take `workspaces`, so one display can have a different count. A new workspace whose default layout is accordion now starts with `auto` orientation, so on the portrait display it runs top to bottom (AeroSpace's `default-root-container-orientation = 'auto'`).

## Space creation spike: works

Run on 25 September 2026 in the same VM (macOS 27.0 26A5416b, SIP off, one 1024x768 display, 3 Spaces at the start). Ticket din-19v3.

**Result: dinky can create a user Space on a display with `SLSBridgedSpaceCreateOperation`, through SkyLight's synchronous bridged dispatcher. Mission Control shows it, windows move to it, the swipe switches to it, and it survives `killall Dock`.** Nothing is injected into the Dock, so SIP should not matter, but the host has not been tried.

### What the runtime says

A probe that walks `objc_copyClassList` for `SLSBridged*` gives the same answer on the host (26A428) and in the VM (26A5416b):

```
SLSBridgedSpaceCreateOperation : SLSSynchronousBridgedWindowManagementOperation
  - initWithOptions:values:   @28@0:8I16@20     (uint32 options, NSDictionary values)
  - makeResultWithSpaceID:    @24@0:8Q16
  - invokeFallback            @16@0:8
  @ options TI,R   @ values T@"NSDictionary",R,C
SLSBridgedWindowManagementOperationSpaceIDResult
  - spaceID Q16@0:8
SLSBridgedSpaceDestroyOperation : SLSAsynchronousBridgedWindowManagementOperation
  - initWithSpaceID: @24@0:8Q16
```

It is a *synchronous* operation, so the asynchronous dispatcher from move.m does not fit. SkyLight has a synchronous twin, also non-exported: `__ZL54_SLSPerformSynchronousBridgedWindowManagementOperationP46SLSSynchronousBridgedWindowManagementOperation`. It returns the result object. Disassembly shows:

- The dispatcher and `-performWithWMBridgeDelegate` are the same code: both hand the operation to `SLSWMBridgeDelegate()`. In a client process that is `SLSWindowManagementFallbackBridge`, which calls `-invokeFallback`. For this class that means `SLSWindowServerClientSpaceCreate(…, options, values)`, a MIG call to WindowServer. The Dock is not involved.
- The exported `SLSSpaceCreate(cid, options, values)` builds the same operation when `SLSWindowManagementClientOperationsEnabled()` is true, and otherwise calls `SLSWindowServerClientSpaceCreate` directly.

No option or dictionary key is documented. The values follow bobrwm (below): `type` = 0 (user) and `Display Identifier` = the display UUID. `options` = 0.

### What other window managers do

- **yabai** (`space_manager_add_space`): only through its scripting addition. It injects into the Dock and calls the Dock's own `addSpace` on a new `ManagedSpace`. That needs SIP off, so it is not an option for dinky.
- **bobrwm** (`skylight.zig createNativeSpace`): exactly this path. It calls `[[SLSBridgedSpaceCreateOperation alloc] initWithOptions:0 values:@{type: 0, "Display Identifier": uuid}]`, then `performWithWMBridgeDelegate`, and reads `spaceID` from the result. It then polls `SLSCopyManagedDisplaySpaces` until the count grows. It also uses `SLSBridgedSpaceDestroyOperation initWithSpaceID:` to remove Spaces.

### Calls and results on 26A5416b

| Call | Process | Result |
|---|---|---|
| `dinky spaces create` (bridged op through the sync dispatcher) | dinky (links AppKit) | `SpaceIDResult` with spaceID 23. In `SLSCopyManagedDisplaySpaces` immediately, type 0 |
| same, `--display <uuid> --restart-dock` | dinky | spaceID 32. Still listed after `killall Dock` |
| bridged op via `-performWithWMBridgeDelegate` | bare Foundation probe | result **nil**, nothing created |
| same, with `SLSCopyManagedDisplaySpaces` called first | bare Foundation probe | nil |
| same | probe linking AppKit (`NSApplicationLoad()` or just touching `NSScreen`) | spaceID 44 / 45, created |
| exported `SLSSpaceCreate(cid, 0, values)` | bare probe, and AppKit probe | returns 0, nothing created |
| `SLSBridgedSpaceDestroyOperation` via `-performWithWMBridgeDelegate`, and exported `SLSSpaceDestroy` | bare probe, on Spaces 23 and 32 | nothing removed (return 0) |

So the working form is the bridged op, sent from a process with AppKit loaded. dinky already links AppKit. Removing a Space from a bare process did not work, not even with the original creator gone. From a process with AppKit loaded it does; see "Removing Spaces" below. The test Spaces were removed with Mission Control's own close button.

### Mission Control and the Dock

Screenshots were taken in the VM with Control-Up and `screencapture`, and checked by eye. Copies are in the spike agent's scratchpad; they are not committed.

- Before: Desktop 1 to 3.
- After `spaces create`: **Desktop 4** appears at the end of the strip, with no Dock restart and no delay.
- `dinky move 47 4` moved a TextEdit window there in 15 ms. `dinky switch 4 --path mimi` switched to it in 437 ms. The screen showed an empty desktop with TextEdit, and the menu bar number read 4.
- **`killall Dock` was run twice** in the VM. After it, `spaces ls` still showed Space 23, and Mission Control still showed Desktop 4 with the TextEdit thumbnail on it. Space 32 also survived its restart.

The first two test Spaces (23, 32) were removed and 3 Spaces were confirmed. After the AppKit probe runs, the VM had 5 Spaces (44 and 45 added). The same Mission Control cleanup was sent, but the VM stopped answering on the network during it (tart still reports it running), so the final count is unverified. Expect 3, or 5 if the clicks did not land. Either way it is at least 3.

### Recommendation

Use it. `dinky_create_space(displayUUID)` in `Sources/DinkyPrivate/spaces.m` is the real function. It returns the new Space ID, or 0 with the reason on stderr. The "ensure workspace count" feature (din-son6) can call it once per missing Space, then wait until `dinky_displays()` lists the new ID; it showed up on the first poll here. Open points:

- **Host with SIP on:** not tested, per the brief. Nothing on this path touches the Dock, and the call is a plain client-to-WindowServer MIG call, so SIP should not matter. Confirm on the host before relying on it; it is a one-line `dinky spaces create`.
- **Multi-display:** not tested, since the VM has one display. `--display <uuid>` goes into `Display Identifier`, which is the only way the target display is chosen.
- **The exported `SLSSpaceCreate` does not work** on this build. Do not replace the dispatcher lookup with it.

## Removing Spaces, 29 September: works with AppKit loaded

The earlier probe tried removal only from a bare Foundation process. A probe that loads AppKit (`[NSApplication sharedApplication]`, `NSScreen`), creates a Space with `dinky_create_space` and then removes it gives:

| Call | Result |
|---|---|
| `SLSBridgedSpaceDestroyOperation initWithSpaceID:` then `-performWithWMBridgeDelegate` | removed at once. The delegate is AppKit's `NSWMWindowCoordinator`, which is why a bare process gets nothing |
| the same operation through the asynchronous dispatcher `move.m` uses | removed at once |
| `-invokeFallback` directly | nothing removed |
| exported `SLSSpaceDestroy(cid, sid)` | returns 0, nothing removed |

Also checked in the VM (26A5416b, SIP off): a Space created by another, exited process is removed; a Space with a window on it is removed and the window moves to the display's current Space, as with Mission Control's close button; removing the current Space drops the display to its first Space. The Dock's `com.apple.spaces` preferences agree afterwards, a `killall Dock` brings nothing back, and Mission Control shows no phantom desktop.

On the host (27.0, **SIP on**, two displays) a test Space created on the secondary display was removed the same way and left nothing behind in `com.apple.spaces`.

`dinky_destroy_space` in `Sources/DinkyPrivate/spaces.m` uses `-performWithWMBridgeDelegate`. Workspace arranging (`Sources/dinky/WorkspaceNumbers.swift`) calls it for empty Spaces no workspace is on, after moving any workspace's windows away, and switches a display to one of its workspaces before removing the Space it shows.

## Fuzzing, 26 September

`just fuzz <seed> <steps>` copies the debug binary and `scripts/fuzz.py` into the VM, restarts the app from that binary and runs the fuzzer there over ssh. Each step runs one weighted random action through the CLI: open, reopen, close, minimize, unminimize or quit TextEdit documents; Finder and Safari windows; hide and unhide apps (`dinky debug hide-app`, the AX hidden attribute, because `NSRunningApplication.hide()` answers false from ssh); `open -a` activations (the Cmd-Tab path); `workspace` and `move-window-to-workspace` with and without `--follow`, which put TextEdit documents on several Spaces; tree commands; native Control-Arrow switches (posted in dinky's `service` mode so dinky's own ctrl-arrow bindings do not take them); trips to empty workspaces by dinky or natively, sometimes followed by an activation 0.5 or 1.5 s later; and a "twin", a window shown at exactly another tile's frame, as Ghostty opens new windows. Between 3 and 8 windows are kept.

After each step it reads `dinky debug-state` at 0.8 s and at 2.3 s and checks: tiled windows on screen within 2 pt of their expected frames (unless a minimum size is recorded; TextEdit, Finder and Safari only, since Terminal snaps to its grid); no overlap between tiles whose expected frames do not overlap; every window in at most one tree and on that tree's Space; every normal window on a shown workspace placed; the focused tiled window on screen; `list-workspaces --focused` agreeing with the display; the display staying on its Space after actions that should not switch (close, quit, minimize, hide, tree commands); and nothing moving between the two reads ("spontaneous shift"). What was wrong at 0.8 s but right at 2.3 s is printed as "settled late", not counted.

Runs, 150 steps each: seeds 11, 21 and 22 found nothing (earlier fuzzer versions, without quit and the bounce check); seed 23 shift-frame x11; seed 31 shift-frame x11; seed 32 g-bounce x2, a-frame x1 (Terminal's grid, since excluded); seed 33 g-bounce x5, shift-frame x2, shift-tree x1. The app never died.

**Same-app window at a tile's exact frame took the tile** (din-y4b1, fixed). `Coordinator.tab(replacedBy:in:)` let any newly shown window of the same app at exactly a tile's frame replace that tile as if it were a native tab, leaving the old window untracked under it. Confirmed on the user's Mac with Ghostty. In the VM: TextEdit a and b on workspace 3; `move-window-to-workspace 4 --follow` with b; focus b; `move-window-to-workspace 3 --follow`: a untracked. Also: a alone and minimized, b opened (same full frame), a unminimized: b untracked. Now a window arriving from another Space's tree is never a tab, and a same-frame newcomer is held out for 250 ms: if the tile's window is ordered out or closed in that time the newcomer takes its tile, otherwise it is tiled normally. TextEdit Merge All Windows, Show Next/Previous Tab and closing a tab still keep one tile in place. Seed 33 steps 54 and 55 (twin) settled late but correctly; a newcomer that was held once is not held again, so later events tile it at once.

**Tiles shift two or three times when a window refuses its size** (din-9egq). Minimum sizes are learned from readback after a write, settle, retry and settle, and each one found triggers another layout. Three TextEdit documents on an empty workspace, then `open -a Safari`: tiles moved at 0.93, 1.25 and 1.52 s, the first TextEdit tile going 500, 418, then 303 pt wide. All the shift-frame reports in seeds 23 and 31 (for example seed 23 steps 5, 6 and 12, seed 31 steps 11, 24, 41 and 54) are this: the last pass lands after the 0.8 s read.

**Quitting or hiding the front app throws the display to another Space** (din-4wkw). macOS activates another app, often Finder, and the activation follower chases its window. TextEdit's only window on workspace 5, a Finder window on 6: `pkill -x TextEdit` gives "activate Finder: followed 5 -> 6". Seed 32 steps 53 and 72, seed 33 steps 63, 103, 109, 122 and 133.

**Cmd-Tab within 1 s of a Space change is ignored** (din-czpm). The follower's quiet period drops real activations too. TextEdit's a.txt on workspace 3; `workspace 5` (empty), 0.5 s, `open -a TextEdit`: the display stays on 5 with TextEdit front and its key window on 3. Across the runs, TextEdit or Safari activated from an empty workspace followed 3 of 14 times after 0.5 s and 13 of 15 times after 1.5 s.

**Opening a document from another workspace follows the app to its old Space** (din-2h2u). The app activates before its new window exists. TextEdit's a.txt on 3; `workspace 6`, then `open -a TextEdit b.txt`: "followed 6 -> 3". The same with `open ~/Documents` while Finder has a window elsewhere, and seed 23 step 59.

**`move-window-to-workspace --follow` leaves the moved window unfocused** (din-mocv). After the move the source Space loses the active app's window, macOS activates Finder, and nothing focuses the window on arrival: `list-windows --focused` says no window is focused.

On the "weirdness when switching to empty spaces" report: landing on an empty workspace by itself never moved the display in these runs (by dinky 38 of 38 times, by native Control-Arrow 32 of 32, seeds 21 to 23 and 31 to 33), and no frame changed during the idle period after a landing. What moves the user away from an empty workspace is the activation follower: din-4wkw when an app quits or hides there, din-2h2u when a document or window is opened from there, and din-czpm when a Cmd-Tab from there comes too soon and is dropped.

## Addendum, 6 December 2026: showing a workspace without switching Space

Run on a MacBook with macOS 15.7.7 (24G720), SIP on, one display, eight user Spaces. Probes were standalone tools posting to the live session; the windows were a throwaway host app's unless noted.

**The Dock swipe has a floor.** One legacy swipe at velocity 9999 flips `SLSManagedDisplayGetCurrentSpace` after 47 to 81 ms (mean 57 to 62 over six runs). Velocity 500, 100,000 and 10,000,000 measure the same; 50 is slower (mean 90). Two to five swipes posted back to back land in the same 55 to 65 ms and on the right Space, 76 of 78 (the two misses raced switches the running app posted). A 30 ms pause between swipes made a two-Space jump take 137 ms.

**Other ways to take another app's windows off screen, from a process that is not the Dock:**

| Route | Result |
|---|---|
| `SLSBridgedMoveWindowsToManagedSpaceOperation` | Works. The call returns in 0.05 ms and the windows are on the other Space, off screen, 0.8 ms per window later (6 windows 5 ms, 40 windows 31 ms). Apps get occlusion notifications both ways. One operation, one per window, and one per window from several threads all take the same time. |
| `SLSMoveWindowsToManagedSpace`, the compat-ID workaround | No effect. |
| `-invokeFallback` on the bridged operation | No effect: it is the same refused call. `-performWithWMBridgeDelegate` is the route that works. |
| `SLSBridgedRemoveWindowsFromSpacesOperation` / `AddWindowsToSpaces` | Remove has no effect. `SpaceAddWindowsAndRemoveFromSpaces` adds without removing, leaving the window on both Spaces. |
| `SLSSetWindowAlpha`, `SLSMoveWindow`, `SLSSetWindowTransform`, `SLSOrderWindow` | Return success (or error 1000 for order) and change nothing. |
| AX position past the screen corner | Works, 0.2 ms per window for an idle app, but macOS keeps a 1 by 28 point sliver on screen, the app sees every move, and a busy app answers late. |

**Swapping two Spaces' windows** with two bridged moves, incoming first: 4 + 4 host windows settled in 8 to 18 ms over eight swaps. In the app, on real windows (one or two a side, release build, 24 switches): on screen after 3.2 to 24.7 ms, median 5.6; hooks and trees added a median 3.8 ms. The first visit to a workspace after launch takes longer, 40 to 200 ms, while its windows are classified through Accessibility, as it does after a Space switch.

Not tried: `SLSBridgedShowSpacesOperation` and `HideSpaces` with `ManagedDisplaySetCurrentSpace`, which would be constant time but leave the Dock believing the display is on another Space.

## Addendum, 7 December 2026: a Space per workspace, slid on and off the screen

Same MacBook (Mac14,2, macOS 15.7.7, SIP on, one display at 60 Hz, on battery). Probes were standalone tools
on throwaway windows of the test host app, with the installed dinky stepped aside.

**The stopwatch was wrong by 20 ms for keys.** `wmbench` posted one key per process, and the first event a
process posts takes 20 to 40 ms to leave it (12 ms inside `CGEventPost` alone); every later one reaches an
event tap 0.3 ms after it is posted, at the session tap and the HID tap alike. Every "by key" row of the run
of 6 December carried that, for all three window managers. `wmbench` now posts a key nobody binds first.
With that, the dinky of 6 December switches two workspaces of two windows in 10 ms by key, not 33, and of six
windows in 22 ms.

**Where those 10 ms went** (`DINKY_TRACE=1`, times since the key event was made): the event tap has it after
0.15 ms, the command has run after 0.3, the layout pass is done after 0.4, both Space moves are sent after
0.6. Then the focus request, which is synchronous, waits 9 to 14 ms for WindowServer to finish the moves.
dinky's own code was 0.6 ms of the switch. The rest is WindowServer moving windows between Spaces: about 3 ms
per request and 1 to 1.5 ms per window that is visible (a window that is covered moves in 0.1 ms, which is
why an earlier probe with stacked windows read 0.8 ms).

**What else takes a set of windows off screen from an ordinary process**, measured on two Spaces with six
tiled, visible windows each, time until WindowServer reports the new state:

| Route | Result |
|---|---|
| Two `SLSBridgedMoveWindowsToManagedSpaceOperation`, as before | 8.5 to 13.5 ms |
| The same two inside `-[NSWMWindowCoordinator performWindowManagementBridgeTransactionUsingBlock:]` | works, 8 to 14 ms: batching buys nothing |
| `SLSBridgedShowSpacesOperation` for one Space and `SLSBridgedHideSpacesOperation` for the other | works, with the Dock's current Space untouched; 4.4 to 13 ms, so it costs per window like a move |
| `SLSBridgedSpaceSetTransformOperation`: one Space slid away, the other back | works; **1.9 to 2.4 ms, and the same with one window on each Space** |
| `SLSBridgedSpaceSetAlphaOperation` to 0 | works, but the windows stay where they are for the mouse and their apps are not told |
| `SLSBridgedManagedDisplaySetCurrentSpaceOperation` after showing the Space | works: SkyLight reports the new current Space and `kAXWindows` lists its windows. WindowServer is busy 7 to 26 ms afterwards |

The delegate these go through is found with SkyLight's non-exported `SLSWMBridgeDelegate()`; in a process with
AppKit loaded it is `NSWMWindowCoordinator`. `-performWithWMBridgeDelegate` on the operation is enough.

**What a slid Space is like.** Its windows are composited off screen. `kCGWindowIsOnscreen` stays true and the
frame WindowServer reports is the window's own minus the slide (a window at y 40 on a Space slid by 50,000
reads y -49,960; slides of 100,000 work). The app is told its window is occluded, and told it is visible
again when the Space comes back (`NSWindow.occlusionState`), the same as for hiding the Space. A frame
written through the app while the Space is away is kept. Mission Control opening and closing leaves the
slide alone.

**What a drawn Space that is not current is like.** Its windows are on screen and take focus and the
keyboard. They share one stacking order with the windows of the current Space. `kAXWindows` of their apps
does not list them. New windows open on the current Space, not on it. After the Space is made current
without the Dock, the Dock's own Space is still drawn, the Dock still believes in it, and Mission Control
lists only the Dock's desktops: a Space made through the bridge is not in its strip at all on 15.7.7, which
also holds for the one hidden Space dinky used until now. A Dock-driven switch (Control-arrow) from there
moves the current Space to the Dock's next desktop and leaves the drawn Space drawn.

**WindowServer keeps a front app per Space.** It notes the app that comes to the front against the Space that
is current at that moment, and when a Space becomes current it brings that Space's app forward if it has a
window there, else the owner of the frontmost window there. A switch that focuses first and makes the Space
current afterwards therefore ends with the wrong app in front unless the Space is told its front app
(`SLSBridgedSpaceSetFrontPSNOperation`) each time focus is asked for.

**Windows on all Spaces** (`NSWindowCollectionBehaviorCanJoinAllSpaces`, which dinky's border and title bar
panels were) are drawn with the Dock's Space once another Space is current: under the windows they were
ordered against. Kept on one Space and moved to their window's Space with the same bridged move, they stack
against it as before.

More exactly, they are drawn with the Space that was last drawn through `SLSBridgedShowSpacesOperation` on their
display, slid or not (measured on 15.7.7 with stages: another app's launcher panel, Finder's desktop window and
a Notification Center window all read y -399,771 and so on while a slid stage was the last drawn). Showing a
Space that is drawn already does not make it the last; hiding it and showing it again does. Sliding the Space
they are drawn with moves them with it, and sliding any other Space does not. Hence ring's anchor: an empty
Space per display that is never slid and is drawn again after any other Space is drawn.

**Making a Space** takes 3.3 ms. Removing one is refused while it is its display's current Space.

**Other costs found on the way.** The menu bar item asked the system for the name of every process after
every commit, 0.7 to 1.9 ms. `dinky msg` spends 5.5 of its 6.0 ms starting up (`/usr/bin/true` takes 1.3 on
this Mac); the socket round trip is 0.4 ms. One Accessibility frame write to an idle app is 2.7 ms when the
window only moves and 4.0 ms when it is resized too: reading Enhanced User Interface 0.26, size 1.0, position
0.5, size again 0.7, reading the frame back 0.15.

**macOS full screen is granted from the Dock's Space only.** A test window was asked to toggle full screen
(`-[NSWindow toggleFullScreen:]`) from five places: on the Dock's current desktop, it works; on a Space made
through the bridge, drawn, nothing happens; the same with that Space made current, nothing; on another of the
Dock's own desktops, drawn and made current behind the Dock's back, nothing; on that desktop merely drawn,
nothing. No full-screen Space appears even for a moment (the Space list was read every half millisecond), so
a refused request cannot be seen from outside. With the window on the Dock's desktop and a made Space current
it works: the full-screen Space is there after 200 ms and current after 770, and on the way out the window is
back on the Dock's desktop, which the Dock makes current. Hence the focused window is kept on the Dock's Space.

**The three window managers with the stopwatch put right** (`Benchmarks/results/stages-2`; median ms, n = 20 to
40 a row; AeroSpace 0.21.3 and upstream dinky 0.31 measured 30 minutes before ring in the same session; "ring,
6 Dec" is the installed build of the day before, measured the same evening):

| | ring | ring, 6 Dec | AeroSpace | dinky 0.31 |
|---|---|---|---|---|
| Workspace switch, 2 windows each, by key | 7.5 | 10.4 | 23.9 | 46.7 |
| Workspace switch, 6 windows each, by key | 8.5 | 20.7 | 46.2 | 57.2 |
| Workspace switch, 2 windows each, by command | 11.4 | 19.7 | 27.9 | 51.1 |
| Workspace switch, 6 windows each, by command | 12.7 | 26.3 | 41.5 | 61.0 |
| Focus the next window, by key | 6.6 | 6.2 | 9.4 | 8.6 |
| Focus the next window, by command | 6.6 | 14.0 | 17.2 | 15.7 |
| Swap two windows, by command | 13.6 | 20.9 | 27.9 | 22.4 |
| Send a window to another workspace | 35.4 | 41.1 | 35.7 | 40.0 |
| Bring a window from another workspace | 38.8 | 47.9 | 38.3 | 40.0 |
| New window: on screen to tiled | 28.0 | 30.6 | 48.2 | 9.3 |
| Closed window: gone to reflowed | 27.4 | 31.0 | 31.2 | 11.8 |
| Start: launch to windows tiled | 233 | 240 | 326 | 198 |
| Query all windows from the command line | 2.2 | 6.4 | 11.4 | 15.7 |

A switch is a time until WindowServer has finished everything the switch asked of it, focus included; the
slides themselves are done about 2 ms after the key. Before the focused window was kept on the Dock's Space
the same build measured 5.4 and 6.0 ms by key for two and six windows (`Benchmarks/results/stages-1`): taking
that one window off the Dock's Space first costs 2 to 3 ms of a switch from a workspace one has rested on, and
nothing when flipping through workspaces faster than four a second. ring's own code is under a millisecond of
any row; a trace of a switch reads tap 0.15, command 0.1, layout 0.15, Spaces 0.2, then 4 to 8 ms inside the
focus request waiting for WindowServer.

Not improved, and where the time is: a new or closed window is tiled 27 ms after it appears where upstream
dinky takes 9 to 12, and sending a window to another workspace takes 35 to 39 ms for all three. Both are
dominated by asking the app what its window is and by Accessibility frame writes, which this pass did not
touch.
