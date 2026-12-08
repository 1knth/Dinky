---
layout: default
title: Documentation
description: i3 for macOS. i3's container tree, commands, config file and IPC, with System Integrity Protection left on.
permalink: /
---

<img class="app-icon" src="{{ '/assets/icon.png' | relative_url }}" alt="ring's icon: a sketched face, laughing" width="128" height="128">

# i3 for macOS, SIP left on.

<p class="tagline">oh wow. you moved a rectangle.</p>

<pre><code>$ ring workspace 3
$ ring split v, layout tabbed
$ ring msg -t get_workspaces <span class="cursor">█</span></code></pre>

ring is a tiling window manager that works the way [i3](https://i3wm.org) does. Windows are leaves of a
container tree. Containers split horizontally or vertically, or show their children as tabs or as a stack.
Workspaces are named, belong to a display, and exist while they hold a window. The config file is i3's
format, the commands are i3's commands, and the socket speaks i3's IPC protocol, so an i3 config mostly
carries over and i3 tools mostly work.

If you know i3, read [where ring differs](concepts.md#where-ring-is-not-i3) and you are done.

Switching workspaces takes a few milliseconds and has no animation. ring does not switch macOS Spaces to
do it: it keeps the windows of hidden workspaces on a Space that is not on screen and moves windows in and
out. See [Concepts](concepts.md#workspaces-and-spaces).

> **Private APIs.** macOS has no public way to move another app's window to a Space or to focus a window
> without raising it. ring uses a few private SkyLight calls for those. A macOS update can break them;
> `ring doctor` says which ones work, and ring falls back to hiding windows at the screen corner when the
> Space calls are missing.

## Requirements

- macOS 15 or later.
- Accessibility permission. The first run asks.

## Install from source

Needs Swift 6 and [`just`](https://github.com/casey/just).

```sh
git clone https://github.com/1knth/Dinky.git ring && cd ring
IDENTITY="Apple Development: Your Name (TEAMID)" just install
open build/ring.app
```

`just install` builds and signs `build/ring.app` and links the command line into `~/.local/bin`. Sign with
a stable identity (`security find-identity -p codesigning`): macOS ties the Accessibility grant to the
signature, so an ad hoc build loses it on every rebuild.

## First run

ring writes `~/.config/ring/config` with i3's stock bindings on the Option key, asks for Accessibility,
and offers once to turn off "When switching to an application, switch to a Space with open windows"
(System Settings, Desktop & Dock, Mission Control). With that setting on, Cmd-Tab to an app on a hidden
workspace slides to the Space where ring keeps hidden windows before ring can show the right workspace.
It works either way; off is smoother.

The windows already open become workspaces: each macOS Space's windows form the workspace with that
Space's number.

| Keys | |
|---|---|
| `Option+Return` | open a terminal |
| `Option+h/j/k/l` or arrows | focus left, down, up, right |
| `Option+Shift+h/j/k/l` | move the window |
| `Option+1` … `Option+0` | workspace 1 … 10 |
| `Option+Shift+1` … | move the window to that workspace |
| `Option+b`, `Option+v` | split horizontally, vertically |
| `Option+s`, `Option+w`, `Option+e` | stacking, tabbed, back to split |
| `Option+f` | fullscreen |
| `Option+Shift+Space` | float or tile the window |
| `Option+r` | resize mode |
| `Option+Shift+q` | close the window |
| `Option+Shift+c`, `Option+Shift+r` | reload the config, restart ring |

The menu bar item lists the workspaces of the focused display and shows the binding mode when it is not
the default one. `ring doctor` checks the config, the permission, the macOS settings that matter and the
private calls.

Run one tiling window manager at a time. With AeroSpace, Amethyst or yabai also running, each undoes the
other's layouts; ring shows a `!` in the menu bar and names the one to quit.

## Uninstall

Quit ring with `ring exit` (it brings every hidden window back), then delete the app, `~/.config/ring`,
`~/Library/Application Support/ring` and `~/Library/Logs/ring.log`, and remove ring from Accessibility
and Login Items.

## Credits

- [i3](https://i3wm.org) (BSD): the model, the command and config languages, the IPC protocol and the
  rendering rules, all reimplemented from its documentation and behaviour.
- [yabai](https://github.com/asmvik/yabai) (MIT): SkyLight signatures, window filtering and the focus calls.
- [AeroSpace](https://github.com/nikitabobko/AeroSpace) (MIT): hiding windows at the screen corner.
- [alt-tab-macos](https://github.com/lwouis/alt-tab-macos) (GPL-3.0): reaching windows on other Spaces
  through Accessibility, studied only.
- [JankyBorders](https://github.com/FelixKratz/JankyBorders) (GPL-3.0): borders, studied only.
- [mikker/Dinky](https://github.com/mikker/Dinky) (MIT): the project this one was rebuilt from.

MIT licensed.
