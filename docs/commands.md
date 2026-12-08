---
layout: default
title: Commands
description: i3's commands, criteria, the ring command line and the IPC socket.
permalink: /commands/
---

# Commands

Commands are [i3's](https://i3wm.org/docs/userguide.html#list_of_commands). They run from key bindings,
from `for_window` rules, from the command line and over the socket.

```sh
ring workspace 3                      # the same as: ring msg workspace 3
ring 'split v; exec open -a Notes'
ring '[class="Safari"] focus'
```

`;` separates commands. `,` separates commands that share the criteria in front. A command without
criteria acts on the focused container. `ring -C` checks a config file, including that every bound key
exists on the keyboard layout in use.

## Criteria

`[key=value ...]` picks the windows a command acts on. Every condition has to match. Values are regular
expressions, and `__focused__` stands for the focused window's value. In the config file write a regex
backslash once (`"^com\.apple\.Safari$"`), as in i3.

| Key | Matches |
|---|---|
| `class` | the app's name: `Safari`, `Ghostty` |
| `instance`, `app_id` | the app's bundle identifier: `com.apple.Safari` |
| `title` | the window's title |
| `window_role` | the Accessibility subrole: `AXStandardWindow`, `AXDialog` |
| `window_type` | `normal`, `dialog`, `utility`, `popup_menu` |
| `workspace` | the name of the window's workspace |
| `con_mark` | a mark on the container |
| `con_id` | the container's id, as `GET_TREE` reports it |
| `id` | the WindowServer window number |
| `pid` | the app's process id |
| `urgent` | `latest` or `oldest` urgent window |
| `floating`, `tiling`, `floating_from`, `tiling_from` | by state, and by who set it (`auto` or `user`) |
| `all` | every window |

## Focus

| Command | |
|---|---|
| `focus left\|right\|up\|down` | the neighbour in that direction, across displays at the edge |
| `focus parent`, `focus child` | up and down the tree |
| `focus next\|prev [sibling]` | the next container in the tree order |
| `focus floating\|tiling\|mode_toggle` | between the floating and tiled windows of the workspace |
| `focus output left\|right\|up\|down\|next\|prev\|primary\|<name>` | another display |
| `[criteria] focus` | a matching window, on whatever workspace it is |

## Moving

| Command | |
|---|---|
| `move left\|right\|up\|down [<px>]` | in the tree when tiled, by pixels when floating |
| `move [container] [to] workspace <name>\|number <n>\|next\|prev\|back_and_forth\|current` | |
| `move [container] [to] output <output>` | |
| `move workspace to output <output>` | the whole workspace |
| `move [container] [to] mark <mark>` | next to the marked container |
| `move [absolute] position <x> <y>`, `move position center\|mouse` | floating windows. As in i3 the numbers are screen coordinates, and `absolute position center` is the middle of all displays |
| `move scratchpad`, `scratchpad show` | see [the scratchpad](concepts.md#the-scratchpad) |
| `swap container with id\|con_id\|mark <value>` | trade places with another container |

## Layout

| Command | |
|---|---|
| `split h\|v\|toggle` | put the focused container in a new split |
| `layout default\|splith\|splitv\|tabbed\|stacking` | the layout of the focused container's parent |
| `layout toggle [split\|all]`, `layout toggle <layout> <layout>...` | |
| `floating enable\|disable\|toggle` | |
| `fullscreen enable\|disable\|toggle [global]` | |
| `sticky enable\|disable\|toggle` | keep a floating window on screen across workspaces |
| `resize grow\|shrink width\|height\|left\|right\|up\|down [<px> px] [or <ppt> ppt]` | |
| `resize set [width] <n> [px\|ppt] [height] <n> [px\|ppt]` | |
| `border normal\|pixel\|none\|toggle [<px>]` | |
| `gaps inner\|outer\|horizontal\|vertical\|top\|right\|bottom\|left current\|all set\|plus\|minus\|toggle <px>` | |
| `title_format <format>` | `%title`, `%class`, `%instance` |

## Workspaces

| Command | |
|---|---|
| `workspace <name>`, `workspace number <n>` | go there, creating it if needed |
| `workspace next\|prev\|next_on_output\|prev_on_output` | |
| `workspace back_and_forth` | the one you came from |
| `rename workspace [<old>] to <new>` | |

## Windows and marks

| Command | |
|---|---|
| `kill` | close the window, as its close button does |
| `mark [--add\|--replace] [--toggle] <mark>`, `unmark [<mark>]` | name a container; `[con_mark="x"] focus` finds it |

## ring itself

| Command | |
|---|---|
| `exec [--no-startup-id] <command>` | run a shell command |
| `mode <name>` | switch the binding mode |
| `reload` | read the config again |
| `restart` | restart ring in place, keeping the layout |
| `exit` | quit: every hidden window comes back first |
| `nop [<comment>]` | do nothing; useful to swallow a key |

`open` and `append_layout` are not supported and say so. `title_window_icon`, `shmlog` and `bar` commands
are accepted so that configs written for i3 run; ring's title bars carry no icons and it draws no bar.

## The command line

```
ring                      start the window manager
ring --replace            start it in place of the ring that is running
ring <command>            send a command to the running ring
ring msg [-t <type>] [-q] [-m] [-r] [-s <socket>] [<message>]
ring list-workspaces | list-windows | list-outputs [options]
ring doctor               check the config, permissions and private APIs
ring -C [-c <file>]       check a config file
ring --get-socketpath
ring --version
```

`ring --replace` takes over from a ring that is already running, as `i3 --replace` does. The running one
saves the layout and lets go without moving a window, and the new one carries on from there. It is how a new
build takes the place of the old one: `open -a ring --args --replace`.

`ring msg` is `i3-msg`: `-t` is `command` (the default), `get_workspaces`, `get_outputs`, `get_tree`,
`get_marks`, `get_bar_config`, `get_version`, `get_binding_modes`, `get_config`, `get_binding_state`,
`send_tick` or `subscribe`; `-m` keeps printing events. It exits with 2 when a command failed.

```sh
ring msg -t get_workspaces | jq -r '.[] | select(.focused).name'
ring msg -t subscribe -m '["workspace","mode"]'
```

`ring-msg`, beside `ring` in the app (`ring.app/Contents/MacOS/ring-msg`), is the same client as a small
program of its own: the same options, output and exit status. It starts in about a millisecond where `ring`
takes five, so it is the one to call from a script, a bar or a hotkey daemon that runs a command per key press.

```sh
ring-msg workspace number 3
```

### Lists

The `list-*` commands print one line per row for shell scripts, from the same data as the JSON replies.

```sh
ring list-workspaces --all                              # every workspace, also empty ones your bindings name
ring list-workspaces --focused
ring list-windows --workspace 3 --format '%{app-name}'
ring list-windows --focused --format '%{workspace}%{tab}%{app-bundle-id}'
ring list-outputs
```

`--format` takes text with `%{variable}` in it; `%{tab}` and `%{newline}` are those characters and
`%{right-padding}` aligns columns.

| | Variables |
|---|---|
| `list-workspaces` | `workspace` `workspace-number` `workspace-is-focused` `workspace-is-visible` `workspace-is-urgent` `workspace-is-empty` `output` |
| `list-windows` | `window-id` `window-title` `window-role` `window-marks` `window-is-focused` `window-is-floating` `window-is-fullscreen` `window-is-urgent` `window-layout` `con-id` `app-name` `app-bundle-id` `app-pid` and the workspace variables |
| `list-outputs` | `output` `output-is-primary` `output-is-focused` `workspace` `x` `y` `width` `height` |

Filters: `--all`, `--focused`, `--visible`, `--output <name>`, `--empty yes|no` for workspaces;
`--focused`, `--workspace <name>|focused|visible`, `--output <name>`, `--app-id <bundle-id>`,
`--scratchpad` for windows.

## The socket

ring listens on a Unix socket and speaks [i3's IPC protocol](https://i3wm.org/docs/ipc.html). The path is
printed by `ring --get-socketpath` and is in `$I3SOCK` and `$RINGSOCK` for everything ring starts, so
i3 IPC libraries such as i3ipc-python connect without changes.

Requests: `RUN_COMMAND`, `GET_WORKSPACES`, `SUBSCRIBE`, `GET_OUTPUTS`, `GET_TREE`, `GET_MARKS`,
`GET_BAR_CONFIG`, `GET_VERSION`, `GET_BINDING_MODES`, `GET_CONFIG`, `SEND_TICK`, `SYNC`,
`GET_BINDING_STATE`.

### Events

| Event | `change` |
|---|---|
| `workspace` | `init`, `empty`, `focus`, `move`, `rename`, `urgent`, `reload` |
| `window` | `new`, `close`, `focus`, `title`, `fullscreen_mode`, `move`, `floating`, `urgent`, `mark` |
| `output` | `unspecified` |
| `mode` | the mode's name |
| `binding` | `run` |
| `shutdown` | `restart`, `exit` |
| `tick` | |

In the tree, a window node has i3's `window_properties` (`class`, `instance`, `title`, `window_role`) and
two fields of ring's own, `app_id` and `pid`. `window` is the WindowServer window number.
