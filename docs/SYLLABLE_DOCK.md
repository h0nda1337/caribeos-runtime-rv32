# Syllable Dock on XNU RV32

Use the development branch of both repositories, XNU at f068fed or
newer, with its self-image kernel built. The [minimal Desktop](SYLLABLE_DESKTOP.md)
and [FileBrowser](SYLLABLE_BROWSER.md) prerequisites apply. A host C++17
compiler (g++) is also needed to build Syllable's keymap converter.

~~~powershell
.\testproject.ps1 -Mode dock-check
.\testproject.ps1 -Mode dock -Smp 2
~~~

The first command rebuilds the userland providers and checks OpenSBI UP,
OpenSBI SMP2 and SecureSBI SMP2. The second opens QEMU with a display.
Click the Syllable icon at the top left. Select FileBrowser to open /usr,
or double-click a desktop directory. Close windows with their top-left
button. About opens the CaribeOS About client. Quit ends the guest session.
The test uses a private copy of the boot disk. No guest settings persist.

## Window switching

The interactive Dock shows an icon for each ordinary window. Click an icon
to raise the window. The leftmost of the three buttons on the right of a
title bar minimizes it. The Dock grays its icon; click to restore it.

Run `.\testproject.ps1 -Mode tasks-check` for the
[three-boot task test](evidence/syllable-dock-20261226/tasks-verification.json).
It exercises the original DockWin::UpdateWindows, DockView hit testing,
BitmapImage grayscale filter and SrvWindow::DispatchMessage(WR_ACTIVATE).
It compares [16 full frames](evidence/syllable-dock-20261226/tasks-scanouts.json)
per session and checks the window targets, both process owners and the
events actually handled by the Dock worker. Logs and captures are under
`build/syllable-tasks-gates/`. The earlier dock-check and workspace-check
run with `CARIBE_DOCK_TASKS=0` to preserve their original controls.

The event source is a bounded AppServer adapter, not the full Syllable
event registry. The session owner attests its own listener when naming
the Dock. AppServer sends changes to the Dock window event port. Activation
requires the registered Dock PID and a live published target. No client
is granted another client's command channel. Window pointers stay local
to AppServer. System menus and desktop backgrounds are excluded.

## Overlapping windows

Run `.\testproject.ps1 -Mode workspace-check` for the two-application
matrix. FileBrowser and About run as separate processes at the same time.
Clicking a window raises it. Dragging either title bar goes through the
Syllable decorator and WR_WND_MOVE_REPLY; AppServer verifies the owner,
pending state and final frame. The gate clicks the moved About label,
opens /usr/lib in the moved browser, checks the guest directory listing,
then selects Quit without closing either window. The supervisor sends
M_QUIT to registered application ports and waits for each child.

Each [reference image](evidence/syllable-dock-20261226/workspace-scanouts.json)
is a full 800x600 RGB digest checked twice in succession. The
[run record](evidence/syllable-dock-20261226/workspace-verification.json)
also captures process IDs, resource samples and UART hashes. See
`build/syllable-workspace-gates/` for local logs and PNGs. Resource peaks
are sampled; final counts must equal the baseline. See the focused
[allocator check](SYLLABLE_NATIVE_HEAP.md) for worker synchronization.

## Disk Tracing

The graphical runners request `cbx-blk-summary` from CaribeBootX. Mount,
Boot.plist, error, measurement and handoff diagnostics still go to the UART.
Only successful bulk kernel, initrd and manifest reads are summarized.
Without this exact token the full trace remains enabled. Rebuild the
S-mode loader with `make build/caribe_rv32.elf SBI=1` to use the option.
After building the Dock image, run `python scripts/test-cbx-block-summary.py`
to [compare the two modes](evidence/syllable-dock-20261226/cbx-block-summary.json)
using the same signedness policy, loader, kernel and private HFS+ snapshot.
The check compares I/O totals, not machine-dependent elapsed times.

## What Runs

CaribeBootX loads XNU and the read-only initrd over virtio-blk from HFS+.
The guest selector reads /etc/caribe/session.conf and execs SyllableSession.
The supervisor verifies AppServer's port owner, waits for Dock registration
and starts Desktop. The Dock menu is the upstream DockMenu and libsyllable
Menu, with original images, catalogs, text metrics and keyboard handling.
Menu windows use real render requests, a server layer and a native worker.
The application controller starts and joins that worker; a local atomic
handoff does not pass pointers across IPC. The supervisor only accepts
bounded launch requests from registered peers and runs executables itself.
No X11 or Wayland client, server, host desktop or guest network is needed.

The adapted build uses the same pinned source revision as Desktop. Its
patches retain upstream notices and per-file terms. The upstream keymap
converter is built for the host with fixed-width fields and binary output.
AppServer reads the original American map. The matrix injects virtio tablet
events to launch FileBrowser, then Down and Enter to launch About, closes
both and chooses Quit. It checks guest exec generations, CPU affinity,
directory entries, menu and server worker joins, zero child exit status,
resource counts and Bash reaping. See [build and guest receipts](evidence/syllable-dock-20261226/verification.json)
and [full-frame RGB references](evidence/syllable-dock-20261226/scanouts.json).
Local screenshots and UART logs are in build/syllable-dock-gates per boot.
The reference frames are hashes, not upstream artwork.

This is a limited native session, not all of Syllable. The Dock menu lists
the installed browser directly, without a Registrar, plugin loader or
preferences. Paths refer to the guest initrd. There is
one instance per application. No writable filesystem, arbitrary executable
launcher, persistent desktop configuration or userspace migration to
another hart is enabled. The original single-browser Desktop profile
remains a separate control.
