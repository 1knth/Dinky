---
layout: default
title: Concepts
description: The container tree, workspaces and how they sit on macOS Spaces, focus, floating windows and the scratchpad.
permalink: /concepts/
---

# Concepts

## The tree

Everything ring manages is in one tree, as in i3.

<figure>
{% include figures/tree.svg %}
<figcaption>A workspace split horizontally: a terminal, and a vertical split holding a browser above a tabbed container of two windows.</figcaption>
</figure>

- The **root** holds the **outputs**, one per display.
- An output holds **workspaces**. It shows one of them.
- A workspace holds **containers**. A container is a window, or a group of containers with a
  [layout](layouts.md): `splith`, `splitv`, `tabbed` or `stacking`.
- A workspace also holds its **floating** windows, which sit above the tiled ones.

A new window opens next to the focused one, inside the same container. `split h` and `split v` wrap the
focused window in a new container, so the next window opens beside it or below it. That is all there is to
building a layout: split, open, move.

Commands act on the focused container. `focus parent` moves focus up the tree, so that `move`, `layout`,
`resize`, `kill` and the rest apply to a whole group; `focus child` goes back down.

## Workspaces

A workspace has a name. A name that starts with a number (`3`, `3: mail`) sorts by that number and can be
reached with `workspace number 3`.

A workspace comes into being when you go to it and goes away when it is empty and you leave it. There is no
fixed count. Workspaces can be pinned to displays:

```
workspace 1 output built-in
workspace 9 output DELL
```

## Workspaces and Spaces

ring's workspaces are not macOS desktops, and Mission Control does not show them. Each workspace that has
windows is on a Space of its own, which ring makes and removes as workspaces come and go. All of them are
drawn all the time; the one you are looking at is in place and the others are slid far off the screen.

<figure>
{% include figures/workspaces.svg %}
<figcaption>Switching from workspace 1 to 2 slides one Space out and the other in.</figcaption>
</figure>

Switching workspaces slides two Spaces past each other. That is two requests to WindowServer whatever is on
the workspaces, without animation and without asking the apps: a workspace with twenty windows switches as
fast as one with a single window, and a busy app cannot slow a switch down. Hidden windows keep being laid
out and keep their borders, so a workspace is already arranged when it comes on screen.

To apps, the workspace you are on is the active Space: new windows open on it and Cmd-backquote cycles
through its windows. The Dock is not told, and Mission Control does not show these windows. macOS full
screen (the green button, a video's full-screen button) works for the focused window: ring keeps that one
on the Dock's own desktop, which is the only place macOS grants it from. If you go to another desktop yourself (Mission Control, a swipe),
the visible workspace stays on screen over it. Quitting with `ring exit` brings every window back to the
desktop the Dock is on and removes the Spaces ring made.

`hide_method` in the config chooses another way to hide windows. With `space` every hidden window is kept on
one hidden Space and a switch moves windows to it and from it, a millisecond or so per window; ring also
does this by itself for workspaces macOS will make no Space for. With `corner`, or when macOS does not let
ring use Spaces at all, hidden windows are parked at the bottom corner of their display with one point
showing. `ring doctor` says which is in use.

## Focus

One container has focus. Each container remembers which of its children had focus last, so going back to a
workspace or a split puts you where you were.

macOS also moves focus by itself. ring follows what you do and holds its own against the rest:

- Click a window, or pick one with Cmd-Tab or the Dock: it gets focus. If it is on a hidden workspace,
  ring shows that workspace.
- An app that activates itself in the background does not pull you to its workspace. Its window is marked
  urgent instead (`focus_on_window_activation` changes this).
- Close the focused window and focus goes to the window that had it before on the same workspace, as in i3,
  not to whichever window macOS would pick.

Tiled windows are focused without being raised, so floating windows stay above them.

## Floating windows

Dialogs, panels, windows that cannot be resized and windows without a full-screen button (About boxes,
Calculator) float when they open. `floating toggle` floats or tiles any window, and
`for_window [...] floating enable` does it by rule.

Drag a floating window by its title bar as usual. With `floating_modifier` set, hold the modifier and drag
anywhere in the window with the left button to move it, or with the right button to resize it.

## The scratchpad

`move scratchpad` hides the focused window in a workspace that is never shown. `scratchpad show` brings it
up, floating and centred, on whatever workspace you are on; the same command hides it again.

## Minimized, hidden and full-screen windows

A minimized window, a window of a hidden app (Cmd-H) and a window in macOS full screen leave the tree, and
the layout closes up. When the window comes back it returns to the container it was in, at its old place
and size.

ring's own `fullscreen` is separate from macOS full screen: it fills the display with the focused container
and stays on the workspace.

## Native tabs

A macOS tab group (Finder, Terminal, Ghostty tabs) is one container. Switching tabs changes which window
the container holds; the layout does not move.

## Where ring is not i3

- Minimized windows, windows of hidden apps and windows in macOS full screen leave the tree until they return.
- `fullscreen` fills the display below the menu bar. `fullscreen global` fills one display, not all.
- There is no X11: `class` matches the app's name, `instance` and `app_id` its bundle identifier,
  `window_role` its Accessibility subrole, `id` its WindowServer window number.
- `Mod1` is Option and `Mod4` is Command. `Mod2`, `Mod3` and `Mod5` do not exist.
- `focus_follows_mouse` defaults to `no` and `default_border` to `pixel 2`.
- Borders and title bars are drawn by ring around and above the windows. Windows keep their own macOS title
  bar; `border normal` adds i3's title bar above it.
- There is no i3bar. `bar { }` blocks are read and served to IPC clients; the menu bar item shows
  workspaces and the binding mode, and [`on <event> exec`](configuration.md#running-commands-on-events)
  drives an external bar such as SketchyBar.
- Apps decide their own minimum size. A window that will not shrink to its tile overlaps its neighbour.
- `popup_during_fullscreen` and the urgency delay are not implemented: a dialog that opens under a
  fullscreen window waits behind it.
- `append_layout`, `swallows` and `restart`-time layout files are not implemented. `restart` keeps the
  layout by other means.
- The output's `content` container and dock areas exist only in the IPC tree, for clients that expect them.
