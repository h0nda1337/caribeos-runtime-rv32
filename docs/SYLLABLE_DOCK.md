# Syllable Dock on XNU RV32

Use the development branch of both repositories, XNU at 2b5114b or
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
the installed browser directly, without a Registrar, plugin loader,
task switcher or preferences. Paths refer to the guest initrd. There is
one instance per application. No writable filesystem, arbitrary executable
launcher, persistent desktop configuration or userspace migration to
another hart is enabled. The original single-browser Desktop profile
remains a separate control.
