# Syllable About window on XNU RV32

From the runtime checkout, run `.\testproject.ps1 -Mode about -Smp 2`.
QEMU opens a display for a native guest application. Click the bottom line
to switch between the running kernel's version and CPU architecture. Click
the leftmost title-bar control to close. The guest server exits normally
after the window closes. The default HFS+ image is not modified.

CaribeOS supplies the application. The window, its three StringView controls,
the event loop, glyph rendering and decoration use upstream Syllable code.
The version and CPU come from the guest's uname ABI, not a build-host probe.
QEMU SDL only presents the emulated display. Neither X11 nor Wayland is used
in the guest. This window is not the upstream Syllable Desktop.

## Regression gate

Run `.\testproject.ps1 -Mode label -Smp 2` for the automated guest test.
The [three boot records](evidence/syllable-server-label-20261129/verification.json)
cover OpenSBI UP, OpenSBI SMP2 and SecureSBI SMP2 on RV32IMACSU. They retain
12 QMP scanouts per boot and selected UART lines. Bash starts the AppServer
and application as separate processes. The Window worker must receive three
server paint events: version, CPU, then version again. The collector checks
specific pixel hashes for both client images, confirms the other two views
did not change and compares every pixel of the closed screen to the baseline.
The title-bar close must detach the detail view, join the worker and revoke
its event port. Closing QEMU on the host does not count as a passed gate.

The plain-text render protocol currently accepts bounded, validated UTF-8 on
a single line. Rich text and arbitrary widget trees are not implied. The
port aligns variable-sized render commands for RV32 and protects screen
damage from a stale software cursor backing when the window closes.

## FileBrowser

Run `python scripts/audit-syllable-server-compile.py --filebrowser-frontier`
after preparing the native build inputs. This checks the pinned upstream
Makefile and compiles its four original units: main, application, mainwindow
and toolbar. It derives catalog IDs from the original English catalog source.
The [image resource gate](SYLLABLE_IMAGE_RESOURCES.md) now packages and
verifies the catalogs and icons in a separate executable. First the
FileBrowser build attempts a static link
against the GUI archive alone; then it adds the upstream layout, path, I/O
and catalog providers and retries. About must link against the resulting
archive with no undefined symbols as a positive control.

The command intentionally returns nonzero while the FileBrowser link fails.
Inspect `build/syllable-filebrowser-frontier/filebrowser/frontier.json` for
source and object hashes, the exact unresolved names and the difference
between the two links. FileBrowser is not installed or boot-tested by this
command. The [retained link report](evidence/syllable-filebrowser-20261129/frontier.json)
shows 79 missing symbols before the provider pass and 37 after it. The
five source units resolved 42 symbols without introducing new missing
symbols. That is the historical baseline. The image resource gate reduced
the current link to 20 missing GUI symbols. Desktop, Dock and FileBrowser
are not yet running.
