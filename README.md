<img src="docs/assets/icon.png" alt="ring" width="128">

# ring

> oh wow. you moved a rectangle.

i3 for macOS: i3's container tree, commands, config file and IPC protocol, with System Integrity Protection
left on.

- Windows are leaves of a tree of containers that split horizontally or vertically, or show their children
  as tabs or as a stack.
- Workspaces switch in a few milliseconds with no animation, however many windows are on them: each one is
  on a Space of its own that is slid on and off the screen. The Dock switches nothing; see
  [Concepts](docs/concepts.md#workspaces-and-spaces).
- The config is i3's format at `~/.config/ring/config`, and the socket speaks i3's IPC, so i3 configs and
  tools mostly carry over.

## Build and run

Needs macOS 15 or later, Swift 6 and [`just`](https://github.com/casey/just).

```sh
IDENTITY="Apple Development: Your Name (TEAMID)" just install
open build/ring.app
```

Grant Accessibility when asked. Then:

```sh
ring workspace 3
ring 'split v; layout tabbed'
ring msg -t get_tree
ring doctor
```

## Documentation

- [Introduction](docs/index.md): install, first run, the default keys
- [Concepts](docs/concepts.md): the tree, workspaces and Spaces, focus, and where ring differs from i3
- [Layouts](docs/layouts.md)
- [Configuration](docs/configuration.md)
- [Commands](docs/commands.md): commands, criteria, the command line and the socket
- [ARCHITECTURE.md](ARCHITECTURE.md): how the code is put together and why

## Development

```sh
just build     # swift build
just test      # swift test
just run       # build a debug bundle and run it in the terminal
```

Rebuilt from [mikker/Dinky](https://github.com/mikker/Dinky). MIT licensed.
