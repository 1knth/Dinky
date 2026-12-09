# How ring is made

ring is i3 for macOS: i3's container tree, i3's commands, i3's config file and i3's IPC protocol, on a Mac
with System Integrity Protection on. This document is the map of the code and the reasons behind it.

## Principles

1. **The tree is the truth.** Every window ring manages is a leaf in one tree (root, outputs, workspaces,
   containers), exactly i3's model. Commands change the tree and nothing else. One function then compares the
   tree with the screen and makes the screen match. No command moves a window itself.
2. **A workspace is ring's, not macOS's.** Every workspace lives on a native Space of its own that ring made
   and the Dock knows nothing of. All of them are drawn all the time; the one a display shows is in place and
   the others are slid far off screen. Switching workspaces slides two Spaces: two WindowServer requests
   whatever is on them, no animation, and no app is asked, so a hung app cannot hold up a switch and twenty
   windows switch as fast as one. The Dock is never involved.
3. **Never wait for an app.** Accessibility calls are IPC into other processes and can stall for seconds. They
   run on one queue per app, with a timeout, and report back. The main thread only ever talks to WindowServer.
4. **Read the present, not the event.** Events from macOS arrive late, twice, or out of order. A handler treats
   an event as a hint to look again: it reads the current state and reconciles. No decision rests on an event's
   payload or on a timer guessing what the user did.
5. **Private API in one place.** Everything undocumented is in `RingPrivate`, each call checked before use.
   `ring doctor` reports what the running macOS provides. Where a private call is missing, ring degrades
   (hides windows at the screen corner instead of on a Space) rather than fails.

## Targets

One Swift package; each row is a target under `Sources/` with its tests under `Tests/`.

| Target | What it is | Depends on |
|---|---|---|
| `RingModel` | The container tree as data: `Con`, `Tree`, settings, events. | |
| `RingTree` | Every operation on the tree: attach, close, split, move, focus, resize, floating, fullscreen, scratchpad, marks, workspaces, outputs. A port of i3's semantics. | Model |
| `RingRender` | The layout pass (tree to rectangles, borders, title bars, visibility), i3's IPC JSON, and the saved-state format. | Model |
| `RingLang` | Parsers for i3's command language, criteria and config file; the default config. | Model |
| `RingPolicy` | Decisions as pure functions: what a window is, who gets focus, which Space plays which role. | |
| `RingIPC` | The i3-ipc wire protocol, socket server, client, and `ring msg`. | |
| `RingTrace` | Where the time of one key binding or command goes, written to the log when `RING_TRACE` is set. | |
| `RingPrivate` | Objective-C shims over SkyLight: Spaces, bridged window moves, WindowServer events, window queries, focus. | |
| `RingAX` | Accessibility: one worker per app, frame writes, window facts, notifications. | |
| `RingInput` | The event tap: key and mouse bindings, modes, drags, the keymap. | |
| `RingOverlay` | Borders and title bars, drawn as ring's own windows. | |
| `RingApp` | The window manager that ties the above together, the command runner, config loading, IPC replies, the menu bar item, the command line. | all |
| `ring` | The executable: `main.swift` and nothing else. | App |
| `ring-msg` | `ring msg` as a C program of its own with the same options, output and exit status. It starts in 1 ms where `ring` takes 5, which is most of what a command from a script costs. | |

Everything above `RingPrivate` in the table is pure Swift with no AppKit and is tested without a screen.
`RingApp` reaches macOS only through five protocols (`Ports.swift`: `WindowServer`, `Accessibility`,
`Overlays`, `Input`, `Scheduler`), so its tests run the whole window manager against a simulated desktop
(`Tests/RingAppTests/Support/FakeDesktop.swift`).

`just test` runs everything that needs no desktop. `just test-live` runs the suites that drive real windows
(`RingPrivateTests`, `RingAXTests`) and the one that creates real event taps (`RingInputLiveTests`).
`just live-check` runs a whole ring on throwaway windows through tabs, moves between workspaces, fullscreen,
a restart, a crash and a clean exit, and checks each against what WindowServer has on screen (`Benchmarks/livecheck.py`; with `--from <older binary>` it takes over from an
older build first, as an update does). `just soak` throws random tree operations at the tree for as long as
asked. To try a build on a desktop that is in use, `RING_ONLY=<app name or bundle id>,...` makes ring look at
those apps' windows only and leave every other window alone.

## One cycle

```text
event (WindowServer, Accessibility, key binding, IPC command, display change)
   │
   ▼
handler: read current state ─► change the tree (RingTree) ─► schedule a commit
   │
   ▼
commit, once per run loop turn:
   render the tree (RingRender)        frames, visibility, borders, title bars, focus
   Spaces    move windows that changed workspace     WindowServer, ~1 ms per window
             slide the stages that change places     WindowServer, one request per Space
   frames    write changed frames                    Accessibility, per-app queues, newest wins
   focus     make the tree's focused window key      SkyLight, without raising tiled windows
   overlays  borders and title bars                  ring's own windows, kept on their window's Space
   current   tell each display its current Space     WindowServer; nothing on screen waits for it
   notify    i3 IPC events, `on` hooks, menu bar, saved state
```

i3 works the same way (`tree_render` then `x_push_changes`). Frames are written for hidden workspaces too, and
their borders and title bars stay up on their Space, so a workspace arrives on screen laid out and decorated
without anything being drawn for it.

`RING_TRACE=1` writes one line per key binding or IPC command with the time each of these steps took, from
the moment the key event was made (`RingTrace`).

## Workspaces on Spaces

Each display has these Spaces (`RingPolicy/Stages.swift`):

- **home**: the user Space the Dock believes the display is on. ring keeps nothing there by choice. It stays
  drawn, so a window ring does not manage that was opened there is on screen with every workspace.
- **a stage per workspace**: a user Space ring makes when a workspace first has a window or is first shown,
  and removes a second after the workspace is gone. A stage is always drawn (`SLSBridgedShowSpacesOperation`);
  what decides whether its windows are on screen is where it is. The stage of the visible workspace is in
  place, every other one is slid 400,000 points up (`SLSBridgedSpaceSetTransformOperation`). A window on a
  slid Space is off screen, takes no clicks, and its app is told it is no longer visible, as if it were on a
  Space that is not shown.
- **a spare**: one empty stage kept ready, so that going to a new workspace makes no Space. A workspace that is
  left empty hands its stage back as the spare.
- **backstage**: one Space that is never drawn, for windows that are in a workspace but not to be seen in it:
  the unselected tabs of a tabbed or stacked container, what a fullscreen container covers, the scratchpad.
  Keeping them off the stage is what lets a switch be two slides and nothing else.

After the slides and after focus has been asked for, the display is told that the visible workspace's stage is
its current Space (`SLSBridgedManagedDisplaySetCurrentSpaceOperation`). That is what makes the stage the active
Space as far as apps go: new windows open on it, Accessibility lists its windows, Cmd-backquote cycles through
them. It is the slow part, about a millisecond per window on the two Spaces, and it is last because nothing on
screen waits for it. WindowServer also keeps a front app per Space and brings it forward when the Space
becomes current, so every focus request tells the focused window's Space which app that is
(`SLSBridgedSpaceSetFrontPSNOperation`); without it a switch hands the keyboard to another app of the workspace.

The Dock hears of none of this. It goes on believing in home, Mission Control shows only its own desktops, and
when it takes a display somewhere itself (a full-screen app, a swipe to another desktop) ring slides the
visible stage away for a full-screen Space and makes it current again otherwise.

One thing only works from the Space the Dock is on: macOS full screen. Asked for from any other Space, by the
green button, the menu, a shortcut or the app itself, it does nothing and nothing says so. So the focused
window is kept on home instead of on its stage (`settleFocusedWindow`). Home is drawn like a stage in place,
so the move changes nothing on screen. The window goes there once it has had focus for a quarter of a second,
which keeps flipping through workspaces free of window moves, and goes back to its stage when it loses focus
or its workspace is left: that one move is sent before the slides, so the window is gone before the next
workspace comes in under it. It is not kept there while a display is about to be told its current Space,
because WindowServer then brings forward an app that has a window on that Space.

When a stage cannot be had, because macOS will make no more Spaces for the display, a workspace does without:
while it is visible its windows are on home, and while it is not they are on the backstage, moved one by one.
That is how ring worked before stages; `hide_method space` asks for it everywhere.

After a crash the windows stay where they were: the visible workspace on screen, the others out of sight.
The next ring reads the saved tree, which is written a second after every change, and carries on. A saved
tree from before stages is read too: its windows move to their workspaces' stages on the first commit.

Measured on macOS 15.7.7 with SIP on (see RESULTS.md for the full log):

| Fact | Result |
|---|---|
| Slide two Spaces with six tiled windows each past each other | 2 ms until WindowServer reports the frames, the same with one window each |
| Move the same twelve windows between two Spaces instead (`SLSBridgedMoveWindowsToManagedSpaceOperation`) | 9 to 13 ms; about 3 ms per request and 1 ms per window that is visible |
| Show one Space and hide another (`SLSBridgedShowSpacesOperation`, `...HideSpaces...`) | 4 to 13 ms: it costs per window like a move |
| Several of these requests in one `performWindowManagementBridgeTransactionUsingBlock:` | works, no faster |
| Make another Space current without the Dock | works; WindowServer is busy about 1 ms per window afterwards |
| macOS full screen for a window on the Dock's Space, another Space being current | works; the window comes back to the Dock's Space and the Dock makes that Space current again |
| macOS full screen for a window on any other Space: one ring made, or one of the Dock's that it is not on | nothing happens, and no Space is made even for a moment |
| A window on a slid Space | off screen, `kCGWindowIsOnscreen` still true, frame reported moved by the slide, app told it is occluded |
| A window on a drawn Space that is not the current one | on screen and takes input; not in its app's `kAXWindows` until the Space is made current |
| Mission Control and the Dock | list only the Spaces the Dock made; Spaces made through the bridge are not shown |
| Make a Space (`SLSBridgedSpaceCreateOperation`) | 3 ms; needs AppKit loaded |
| Accessibility on a window on a Space that is not current, element obtained earlier | position and size writes work |
| `kAXWindows` for such a window | not listed; the remote-token sweep finds its element (about 0.7 s per app, once) |
| Focus without raising (`_SLPSSetFrontProcessWithOptions` with 0x400 plus key-window records) | key window changes, stacking does not; 1.5 to 4 ms |
| Give the keyboard to the desktop (focus the Finder's desktop-level window of a screen the same way) | Finder in front, its focused window the desktop's scroll area. Fronting the Finder without naming a window makes its last window key instead, even one that is not on screen |
| A window on all Spaces (ring's own border panels, before they were kept on their window's Space) | drawn with the Dock's Space, under the windows of a stage |
| A Dock swipe to another Space, for comparison | 55 to 65 ms at best |

When Spaces cannot be used at all, `hide_method corner` is used instead: hidden windows are moved by
Accessibility to the bottom corner of their display, as AeroSpace does.

## What counts as a window

WindowServer's own view of a window decides whether it is there to manage (`WindowClassifier.presence`):

| WindowServer says | ring treats it as |
|---|---|
| visible, on a Space | present (a window parked on the stash reads the same, with the stash as its Space) |
| minimized, or its app hidden | suspended: its container is taken out of the tree whole and put back when it returns |
| on a full-screen Space | suspended |
| ordered out by its app | gone, like a closed window |
| not visible and on no Space | an inactive tab of a native tab group: its group is one container |
| a child window, a non-document window, a level above panels, or ring's own | not a window |

A present window is then asked about once through Accessibility. Standard resizable windows tile; dialogs,
panels, fixed-size windows and windows without a full-screen button float; bare popups are left alone
(`WindowClassifier.disposition`). `for_window`, `assign` and `no_focus` rules from the config run after that.

## A window's life

`WindowManager.sync` reads every window from WindowServer and moves each one through these stages. It is
level-triggered: any event that says "windows changed" schedules one sync, and the sync looks at what is there.

A read that WindowServer does not answer says nothing, and is kept apart from an answer that is empty: the
window list and the display list come back as "no answer" (`nil`), the sync or the look at the Spaces then
changes nothing, and everything is looked at again (`WindowManager.read`), a few times soon and after that
with the heartbeat. A display list with no display in it is treated the same way. Which display an output's
Spaces belong to comes from that one display list, and a Space of ring's that no display lists is forgotten
only when WindowServer no longer has it.

Whether Mission Control is up is read the same way (`WindowManager.checkMissionControl`). Nothing is arranged
while it is, so it is never taken from an event: the Space that comes and goes with it is a hint to look a few
times, the heartbeat looks again, and a change counts when two readings a moment apart agree.

| Stage | Meaning | Leaves it when |
|---|---|---|
| dormant | exists, nothing to manage: minimized or hidden when first seen, an unselected native tab | it becomes present |
| describing | its app is being asked what it is (asynchronous, retried with backoff while an app launches) | the app answers |
| ignored | a popup or panel ring leaves alone | it is destroyed (asked once more shortly after, some apps set a window's role late) |
| held | may be the next tab of a window already managed (`TabTracker`) | that window leaves (it takes its place) or 250 ms pass (it is a window of its own) |
| managed | a leaf in the tree | it is suspended, replaced by a tab, or gone |
| suspended | was managed; minimized, app hidden or in macOS full screen. Its container is kept outside the tree as it was (`Tree.park`), with the place it had | it is present again and its container goes back where it was (`Tree.unpark`) |

When ring starts, windows are admitted together once their apps have answered, in Space order and left to
right, so the first layout follows the arrangement that was on screen.

## Frames

Frame writes go to the app asynchronously and the newest wins. `FrameLedger` records, per window, the frame
last asked for and where the app actually put the window. A frame WindowServer reports is then expected (ours,
or the app's answer to ours), in flight, or foreign:

- foreign, and the window is held: the user is dragging or resizing. Nothing is written to that window until
  the button is released. Then a floating window's new frame goes into the tree; a tiled window that was
  resized changes its share of the split, and one that was moved is dropped where the pointer is
  (`tiling_drag`) or put back. A window is held while the left button is down and the pointer was on it as
  the button went down (`checkHold`). Whether the button is down is read from WindowServer each time; the
  event tap's press and release are hints, and one that is missed changes only what is known about where;
- foreign, not held: an app moved itself, wherever the mouse button is. A floating window's frame is adopted. A tiled window is put
  back, at most three times in two seconds, after which the app gets its way until the layout changes.

An app that answers with another size than asked (a minimum width, a terminal's character grid) is not asked
again for the same frame.

## Focus

The tree records which container has focus. macOS also moves focus by itself: an app activates, a window closes
and its app picks another. Each time macOS reports focus somewhere else, `FocusPolicy.decide` is asked with the
present state:

- a window on screen was clicked or made key: the tree adopts it;
- the focused window went away and macOS picked a successor: the tree's own successor (the next in i3's focus
  stack on the same workspace) is focused instead;
- a window on a hidden workspace was activated: `focus_on_window_activation` decides. With `smart`, the default,
  a switch the user made (Cmd-Tab, the Dock, a click) is followed and an app activating itself only marks its
  window urgent;
- a panel or popover took the keyboard: nothing changes;
- the desktop has the keyboard: right for an empty workspace. Otherwise it is put back on the tree's window
  when macOS fell back to the desktop because the focused window went away, and left alone when the user
  clicked the desktop.

Tiled windows are focused without being raised, so floating windows stay above them as in i3. Floating and
fullscreen windows are raised.

"The focused window went away" is a latch, not a timer: it is set when the tree's focused window is unmanaged
or suspended and cleared when macOS and the tree agree again or the user presses a key or button. The key
window of the front app is asked of the app, so a focus check is asynchronous and an answer that arrives
after the front app changed again is dropped.

## Input

One event tap (`RingInput`). A bound key is swallowed, its key-up included; anything else passes through.
`bindsym` names are resolved through the current keyboard layout. The same tap provides `--release` bindings,
mouse bindings, `floating_modifier` drags and `focus_follows_mouse`. `Mod1` is Option and `Mod4` is Command.

The tap lives only while ring has Accessibility. The grant is read every second (`Ring.keepTap`): a tap
left switched on after the grant is taken away holds all keyboard and mouse input for every app, so it is
removed as soon as the grant is seen to be gone and made again when it is back.

## Borders and title bars

i3 draws inside its own frame windows. ring cannot draw in another app's window, so borders and the title
bars of tabbed and stacked containers are ring's own click-through panels placed around the windows
(`RingOverlay`). Each panel is kept on the Space of the window it decorates and stays up while that window's
workspace is hidden, drawn as it will look when the workspace is shown, so it comes and goes with the slide
and a workspace switch draws nothing. A panel is put next to its window in the stacking order again only when
the order of its workspace's windows changed. Title bars take clicks and scrolling, as in i3. `tab_bars no`
leaves out the titles of tabbed and stacked containers, for a bar that shows them instead; their windows then
get a border on all four sides.

Which Space a panel is on is read, not assumed (`WindowManager.placeOverlays`). AppKit puts a window on the
display's current Space a moment after it is ordered in (2 to 11 ms later on macOS 15.7.7), wherever it was
sent in between, and a Space that is removed leaves its windows on the current one. A panel left on the
Dock's Space shows on every workspace that has no window to cover it: a border around nothing. So every sync
reads where the panels are along with the windows, a panel that is not with its window is moved, and a panel
that just came on screen or was just moved is read again 50 ms later.

## IPC

A Unix socket speaking i3's protocol: `RUN_COMMAND`, `GET_TREE`, `GET_WORKSPACES`, `GET_OUTPUTS`, `GET_MARKS`,
`GET_VERSION`, `GET_BINDING_MODES`, `GET_CONFIG`, `GET_BINDING_STATE`, `GET_BAR_CONFIG`, `SEND_TICK`,
`SUBSCRIBE` with `workspace`, `output`, `mode`, `window`, `binding`, `shutdown` and `tick` events. The path is
in `$I3SOCK` and `$RINGSOCK` for anything ring starts, so i3 IPC libraries work unchanged. `ring msg` is
`i3-msg`.

## Starting, restarting, quitting

- **Start.** With a saved tree from the same login session, windows that still exist go back where they were.
  Without one, each native Space's windows become a workspace numbered by the Space's position, so a desktop
  arranged by hand, or by an older ring, keeps its grouping.
- **`restart`** saves the tree and re-executes the binary in place. Nothing on screen moves.
- **`ring --replace`** is the same hand-over between two processes, for a new build: the newcomer finds the
  running ring through the socket and signals it (`Handover`); that one saves the tree and exits with the
  windows where they are, and the newcomer opens the socket and restores the tree.
- **`exit`** brings every window back to the Dock's Space at its layout frame, makes that Space current
  again and removes the Spaces ring made (`WindowManager.release`). Each of these is asked for and then read
  back from WindowServer every 50 ms, and asked for again while it has not happened; ring quits when all of
  it shows and every app has answered its frame write, or after 1.5 s. Quitting through AppKit takes the
  same path.

## Where ring is not i3

- An output's workspaces are its direct children; the `content` container and dock areas exist only in the IPC
  tree dump, for clients that expect them.
- Minimized windows, windows of hidden apps and windows in macOS full screen leave the tree until they return.
- `fullscreen` fills the display below the menu bar; `fullscreen global` fills one display, not all.
- `class` matches the app's name, `instance` and `app_id` its bundle identifier, `window_role` its Accessibility
  subrole.
- `focus_follows_mouse` defaults to `no` and `default_border` to `pixel 2`.
- There is no built-in bar. `bar { }` blocks are parsed and served over `GET_BAR_CONFIG`; the menu bar item
  shows workspaces and the binding mode, and `on <event> exec ...` drives external bars such as SketchyBar.
- `append_layout` and layout restoring with swallows are not implemented.
