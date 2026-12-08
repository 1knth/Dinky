---
layout: default
title: Configuration
description: The config file is i3's format. Every directive ring reads, and the few of its own.
permalink: /configuration/
---

# Configuration

ring reads `~/.config/ring/config` (or `$XDG_CONFIG_HOME/ring/config`), in [i3's config
format](https://i3wm.org/docs/userguide.html#configuring). The first run writes a default one. `ring -c
<file>` uses another file.

- `reload` reads the file again. `restart` restarts ring and keeps the layout.
- `ring -C` checks the file and prints every error with its line. A running ring that meets errors keeps
  going with the lines it understood and shows a `!` in the menu bar.
- One directive per line. `#` starts a comment, a trailing `\` continues a line.

## Variables and includes

```
set $mod Mod1
set $term open -na Ghostty
include ~/.config/ring/config.d/*.conf
```

`set` defines a variable that is replaced, as text, in every later line. `include` reads other files
(relative paths start at the including file's directory, `~` and glob patterns work).

## Key bindings

```
bindsym $mod+Return exec $term
bindsym $mod+Shift+q kill
bindsym --release $mod+x exec screencapture -ic
bindcode $mod+50 workspace back_and_forth
```

`bindsym <modifiers>+<key> <command>`. Several commands go on one line separated by `;`.

| Modifier | Key |
|---|---|
| `Mod1`, `Alt`, `Option` | Option |
| `Mod4`, `Super`, `Cmd`, `Command` | Command |
| `Control`, `Ctrl` | Control |
| `Shift` | Shift |

Keys are named as in i3: letters and digits, `Return`, `Escape`, `Tab`, `space`, `BackSpace`, `Delete`,
`Left` `Right` `Up` `Down`, `Home`, `End`, `Prior`, `Next`, `F1`…`F20`, `minus`, `equal`, `comma`, `period`,
`slash`, `backslash`, `semicolon`, `apostrophe`, `grave`, `bracketleft`, `bracketright`, `KP_0`…`KP_9`.
A letter binds the key that types it on the current keyboard layout. `bindcode` takes a macOS virtual key
code instead of a name.

| Flag | |
|---|---|
| `--release` | run when the key is released |
| `--no-repeat` | do not repeat while the key is held |
| `--whole-window`, `--border`, `--exclude-titlebar` | for mouse bindings: where on the window the click counts |

A bound key never reaches the app. An Option binding therefore takes that key away from typing: with
`$mod+l` bound, Option-l no longer types `¬`.

Mouse buttons are bound the same way: `bindsym --whole-window $mod+button2 kill`. `button1` is the left
button, `button2` the middle, `button3` the right, `button4` and `button5` the scroll wheel.

### Modes

```
mode "resize" {
    bindsym h resize shrink width 10 px or 10 ppt
    bindsym l resize grow width 10 px or 10 ppt
    bindsym Return mode "default"
    bindsym Escape mode "default"
}
bindsym $mod+r mode "resize"
```

In a mode only that mode's bindings are active. The menu bar shows the mode's name.

## Windows

| Directive | Default | |
|---|---|---|
| `default_border normal\|pixel\|none [<px>]` | `pixel 2` | border of new tiled windows |
| `default_floating_border normal\|pixel\|none [<px>]` | `pixel 2` | border of new floating windows |
| `hide_edge_borders none\|vertical\|horizontal\|both\|smart\|smart_no_gaps` | `none` | drop borders at the screen edge |
| `smart_borders on\|off\|no_gaps` | `off` | no border on a workspace's only window |
| `title_align left\|center\|right` | `left` | |
| `font pango:<family> <size>` | the system font | title bar font. Sizes are i3's (points at 96 dpi), so `monospace 9` is 12 points on screen; `13px` is taken as it is |
| `default_orientation horizontal\|vertical\|auto` | `auto` | how a new workspace splits |
| `workspace_layout default\|stacking\|tabbed` | `default` | layout of a new workspace |
| `floating_modifier <modifier>` | none | hold it and drag to move (left button) or resize (right button) a floating window |
| `floating_minimum_size <w> x <h>` | `75 x 50` | |
| `floating_maximum_size <w> x <h>` | none | `-1 x -1` for no limit |
| `tiling_drag modifier\|titlebar\|off` | `modifier titlebar` | drop a dragged tiled window onto another to move it there |
| `show_marks yes\|no` | `yes` | show marks in title bars |

### Colours

```
# class                 border  background text    indicator child_border
client.focused          #4c7899 #285577 #ffffff #2e9ef4   #285577
client.focused_inactive #333333 #5f676a #ffffff #484e50   #5f676a
client.unfocused        #333333 #222222 #888888 #292d2e   #222222
client.urgent           #2f343a #900000 #ffffff #900000   #900000
```

`border`, `background` and `text` colour a title; `child_border` is the border around the window and
`indicator` the edge where the next window opens. Colours are `#rrggbb` or `#rrggbbaa`. The values above
are the defaults.

### Rules

```
for_window [app_id="^com\.apple\.systempreferences$"] floating enable
for_window [class="Ghostty" title="^scratch$"] move scratchpad
assign [app_id="com.tinyspeck.slackmacgap"] workspace 4
assign [class="Music"] output DELL
no_focus [window_role="AXDialog"]
```

`for_window` runs commands on every new window its [criteria](commands.md#criteria) match. `assign` opens
matching windows on a workspace or display. `no_focus` keeps matching windows from taking focus when they
open.

Without a rule, a window tiles when it is an ordinary resizable window with a full-screen button, and floats
otherwise: dialogs, panels, fixed-size windows, About boxes.

## Workspaces and focus

| Directive | Default | |
|---|---|---|
| `workspace <name> output <output>...` | | keep a workspace on the first of these displays that is connected |
| `workspace_auto_back_and_forth yes\|no` | `no` | going to the workspace you are on goes to the previous one |
| `focus_follows_mouse yes\|no` | `no` | focus the window under the pointer |
| `mouse_warping output\|none` | `output` | move the pointer along when focus changes display |
| `focus_wrapping yes\|no\|force\|workspace` | `yes` | what `focus` does at the edge of a container |
| `focus_on_window_activation smart\|urgent\|focus\|none` | `smart` | an app activates a window on a hidden workspace |

With `focus_on_window_activation smart`, a switch you make yourself (Cmd-Tab, the Dock, a click) is followed
to the window's workspace, and an app that activates itself only marks its window urgent.

A new window takes focus when macOS gave its app the keyboard, which it does for an app you just opened or
are working in. A window that an app opens in the background is tiled without taking focus. `no_focus` goes
further: for about two seconds after a matching window opens, the keyboard is given back to the window that
had it, unless you click.

## Gaps

```
gaps inner 8
gaps outer 0
gaps top 4
smart_gaps on|off|inverse_outer
workspace 3 gaps inner 0
```

`inner`, `outer`, `horizontal`, `vertical`, `top`, `right`, `bottom`, `left`. See
[Layouts](layouts.md#gaps).

## Outputs

An output is a display. Its name is the display's name as System Settings shows it; a part of the name is
enough wherever a name is asked for, and `primary` means the display with the menu bar. `ring
list-outputs` prints them.

```
output built-in reserve top 9
output DELL reserve top 42
output * reserve bottom 4
```

`output <name> reserve top|right|bottom|left <px>` keeps a strip of that display free of windows, for a bar
that is not a Dock or menu bar. This directive is ring's own.

## Starting programs

```
exec open -a Ghostty
exec_always sketchybar --reload
```

`exec` runs once when ring starts, `exec_always` also on every `restart` and when a ring takes over from
another with `--replace`. Commands run with `/bin/sh -c`
and get ring's socket in `$I3SOCK` and `$RINGSOCK`.

## Running commands on events

```
on workspace exec sketchybar --trigger workspace_change WORKSPACE="$RING_WORKSPACE"
on window exec sketchybar --trigger window_change
on mode exec sketchybar --trigger mode_change MODE="$RING_MODE"
```

`on <event> exec <command>` runs a shell command every time ring emits that [IPC
event](commands.md#events): `workspace`, `window`, `output`, `mode`, `binding`, `shutdown` or `tick`. It is
the simple way to drive a bar; a program that needs the details subscribes to the socket instead. This
directive is ring's own.

Events that come in a burst (a terminal retitling its window on every key press) run the command once, a
moment after the last one, with that event's values; a change of focus among them is the one reported.

| Variable | Set for | |
|---|---|---|
| `RING_EVENT` | all | the event's type |
| `RING_CHANGE` | all | the event's `change` field: `focus`, `init`, `empty`, `new`, `close`, `title`… |
| `RING_WORKSPACE` | `workspace`, `window` | the focused workspace's name |
| `RING_PREV_WORKSPACE` | `workspace` | the workspace focus came from |
| `RING_OUTPUT` | `workspace`, `window` | the focused output's name |
| `RING_MODE` | `mode` | the binding mode's name |

## ring's own settings

| Directive | Default | |
|---|---|---|
| `start_at_login yes\|no` | `no` | open ring at login |
| `hide_method auto\|stage\|space\|corner` | `auto` | how the windows of hidden workspaces are taken off screen. `stage`: every workspace on a Space of its own, slid out of sight, so a switch costs the same whatever is on it. `space`: one hidden Space for all of them, and a switch moves windows. `corner`: the corner of the display. `auto` takes the first of these that macOS allows |
| `tab_bars yes\|no` | `yes` | whether tabbed and stacked containers draw their titles. With `no` their windows fill the whole container with a border on every side, and a bar can show the tabs from `GET_TREE` |

## Bars

`bar { ... }` blocks are read without error and served to IPC clients through `GET_BAR_CONFIG`, so a bar
written for i3's protocol can ask for its settings. ring itself draws no bar.

## Read but without effect

- `set_from_resource` takes its fallback value: there are no X resources.
- `force_xinerama`, `fake_outputs` and `disable_randr15` are accepted with a warning.
- `popup_during_fullscreen`, `force_display_urgency_hint`, `restart_state` and `ipc_kill_timeout` are
  accepted and stored. A dialog that opens under a fullscreen window waits behind it, and a window stops
  being urgent as soon as it has focus.
- `bindsym --locked` and `--to-code` are accepted; they change nothing.
