---
layout: default
title: Layouts
description: A container shows its children side by side, one above the other, as tabs or as a stack. Splits, gaps, floating and fullscreen.
permalink: /layouts/
---

# Layouts

A layout belongs to a container, not to a workspace. Every container, the workspace included, shows its
children in one of four ways.

## Split

<figure>
{% include figures/splith.svg %}
{% include figures/splitv.svg %}
<figcaption><code>layout splith</code> and <code>layout splitv</code>. The children share the container's space; <code>resize</code> changes the shares.</figcaption>
</figure>

A new workspace splits along the longer side of its display: horizontally on a landscape display,
vertically on a portrait one. `default_orientation` fixes it.

## Tabbed and stacking

<figure>
{% include figures/tabbed.svg %}
{% include figures/stacked.svg %}
<figcaption><code>layout tabbed</code> and <code>layout stacking</code>. One child shows; the others are a title away.</figcaption>
</figure>

Only the focused child is on screen. `focus left` and `focus right` walk the tabs, `focus up` and
`focus down` walk a stack, and clicking a title or scrolling over the title row does the same.

```
bindsym $mod+s layout stacking
bindsym $mod+w layout tabbed
bindsym $mod+e layout toggle split
```

`layout toggle split` goes back to a split and, pressed again, flips between `splith` and `splitv`.
`layout toggle all` cycles through all four. `workspace_layout tabbed` makes new workspaces start out
tabbed.

## Building a layout

`split` puts the focused window into a new container of its own, so the next window lands beside it rather
than beside its siblings.

<figure class="steps">
{% include figures/split-1.svg %}
{% include figures/split-2.svg %}
{% include figures/split-3.svg %}
<figcaption>Two windows; <code>split v</code> on the right one; the next window opens below it.</figcaption>
</figure>

`move left|right|up|down` moves the focused container past its sibling, out of its container when it is at
the edge, and into the neighbouring container beyond. Moving against the direction of a split makes a new
split around it. A container with one child left is folded away.

`focus parent` selects the container around the focused one. Then `layout tabbed` turns the whole group into
tabs, `move` moves the group and `resize` resizes it.

## Resizing

```
resize grow width 10 px or 10 ppt
resize shrink height 10 px or 10 ppt
resize set width 60 ppt
```

For a tiled container the size is a share of its parent, and its neighbour gives or takes the difference.
Dragging the edge of a tiled window with the mouse does the same thing. The default config has a resize
mode on `$mod+r`.

## Gaps

<figure>
{% include figures/gaps.svg %}
<figcaption><code>gaps inner 8</code> with <code>output * reserve top 30</code>.</figcaption>
</figure>

```
gaps inner 8
gaps outer 4
smart_gaps on
workspace 3 gaps inner 0
```

`inner` is the space between windows and between windows and the screen edge; `outer` adds to it at the
edge only. `smart_gaps on` drops the gaps on a workspace with a single window. `gaps` is also a command, so
a binding can change them while ring runs. Space for a bar that is not part of ring is set with
[`output ... reserve`](configuration.md#outputs).

## Floating

<figure>
{% include figures/floating.svg %}
<figcaption>A floating window keeps its own size and sits above the tiled ones.</figcaption>
</figure>

`floating toggle` takes the focused window out of the tiling or puts it back. `focus mode_toggle` switches
focus between the floating and the tiled windows of a workspace. `sticky enable` keeps a floating window on
screen across workspace switches.

## Fullscreen

<figure>
{% include figures/fullscreen.svg %}
<figcaption><code>fullscreen toggle</code> fills the display with the focused container.</figcaption>
</figure>

The container keeps its place in the tree and goes back there when fullscreen ends. A tabbed or stacked
container can be fullscreen as a whole. This is ring's own fullscreen: the window stays on its workspace
and does not move to a macOS full-screen Space.

## Borders and title bars

```
default_border pixel 2
default_floating_border normal
hide_edge_borders smart
client.focused #4c7899 #285577 #ffffff #2e9ef4 #285577
```

`border pixel <n>` draws a line of n points around a window in the colour of its state: focused, focused
inactive (the last focused window of a container that does not have focus), unfocused or urgent. The edge
where the next window would open is drawn in the indicator colour. `border normal` adds a title bar above
the window, `border none` draws nothing. Tabbed and stacked containers always show their title row.
