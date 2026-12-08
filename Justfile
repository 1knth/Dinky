build:
    swift build

# Everything that runs without touching the desktop.
test:
    swift test --skip RingPrivateTests --skip RingAXTests --skip RingInputLiveTests

# Tabs, moves, fullscreen, a restart, a crash and a clean exit on throwaway windows, checked against what
# WindowServer has on screen. Takes over the desktop for a minute; the installed app steps aside meanwhile.
live-check *flags:
    swift build -c release --product ring
    swift build --product AXTestHost
    Benchmarks/livecheck.py --ring "$PWD/.build/release/ring" --take-over {{flags}}

# The tests that need the desktop: they open small windows of their own, one makes and removes a Space, and
# two create listen-only event taps. Needs Accessibility for the terminal, an unlocked screen, and no other
# tiling window manager running.
test-live:
    swift test --filter RingPrivateTests
    swift test --filter RingAXTests
    swift test --filter RingInputLiveTests

# A long run of random tree operations: just soak 200
soak seeds="200":
    RING_SOAK={{seeds}} swift test --filter everyOperationKeepsTheTreeSound

bundle *flags:
    scripts/bundle.sh {{flags}}

# Debug bundle, replace any running ring, and run attached so the log streams here.
run: kill
    scripts/bundle.sh --debug
    ./build/ring.app/Contents/MacOS/ring

kill:
    pkill -f "ring.app/Contents/MacOS/ring" || true

# Symlink the bundled CLI into ~/.local/bin so `ring <command>` works from any shell.
install: bundle
    mkdir -p ~/.local/bin
    ln -sf "$PWD/build/ring.app/Contents/MacOS/ring" ~/.local/bin/ring
    ln -sf "$PWD/build/ring.app/Contents/MacOS/ring-msg" ~/.local/bin/ring-msg
    ls -l ~/.local/bin/ring ~/.local/bin/ring-msg

# Serve the manual at http://localhost:4000 and rebuild it as docs/ changes.
docs:
    cd docs && jekyll serve --livereload --host 0.0.0.0

# Build, sign with Developer ID, notarize, staple and zip into dist/. See RELEASING.md.
package version:
    scripts/package-release.sh {{quote(version)}}
