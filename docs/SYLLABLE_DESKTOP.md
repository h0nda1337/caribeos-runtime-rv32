# Syllable Desktop on XNU RV32

Use the development branch and XNU commit `cec3652` or newer, with its
`self-image` kernel already built. The [FileBrowser](SYLLABLE_BROWSER.md)
and [PNG](SYLLABLE_PNG.md) toolchain and pinned-source prerequisites apply.

* `.\testproject.ps1 -Mode desktop-check` rebuilds the userland providers
  and tests OpenSBI UP, OpenSBI SMP2 and SecureSBI SMP2.
* `.\testproject.ps1 -Mode desktop -Smp 2` opens the native QEMU session.
  Double-click CaribeOS or Documents, then close FileBrowser using its
  top-left close button. The minimal profile ends after one browser exit.
* `python scripts/test-syllable-desktop.py` runs a single headless boot.
  Each run updates a temporary HFS+ copy. The boot disk is not modified.

Inside the guest, `/bin/caribe-session` reads `/etc/caribe/session.conf`
and selects the installed Syllable provider. It replaces its image with
the single-threaded supervisor. The supervisor starts AppServer, checks
the kernel-reported owner of its request port and starts upstream Desktop.
The Desktop window occupies the whole display behind ordinary windows;
it obtains dimensions over IPC, not a mapping of the physical display.
A double-click sends a directory request, not a command, to the supervisor
over a private endpoint. Only the registered process can request that
launch. The supervisor validates the directory, forks and execs the real
FileBrowser. Neither the GUI worker nor the AppServer forks. The standard
small initrd retains the previous component profile.

The [guest receipts](evidence/syllable-desktop-20261226/verification.json)
record firmware, PIDs and image hashes. The gate checks 800x600 RGB frames
against [independent saved digests](evidence/syllable-desktop-20261226/scanouts.json)
from the first successful manual-server sequence, directory contents,
worker joins, area counts, child exits and Bash reaping. The gate first
saturates the eight ELF banks, tests PT_INTERP rollback and runs the real
loader four times. Raw QMP captures and UART logs are local under
`build/syllable-desktop-gates/<case>/`; there are no screenshots in the
guest and no X11 or Wayland providers on this path.

This is an early read-only session. The two directories are part of the
guest initrd, populated with actual release and licensing files. There
is no host directory passthrough, persistent settings store, writable HFS+
driver, registrar or generic launch service. GUI tasks run on CPU 0. The
separate scheduler gate on SMP runs kernel workers on both harts. Changes
to pinned Syllable units live in patches with their original license
boundaries. The adapted profile is not a build of the full upstream OS.
