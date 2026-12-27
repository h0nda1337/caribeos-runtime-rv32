# FileBrowser on the RV32 Syllable AppServer

From the runtime checkout in PowerShell, with the [PNG prerequisites](SYLLABLE_PNG.md)
and a matching XNU self-image built:

* `.\testproject.ps1 -Mode browser-check` rebuilds the PNG providers and
  application profile, then runs the headless three-boot matrix.
* `.\testproject.ps1 -Mode browser -Smp 2` opens the built image in QEMU
  with OpenSBI. Close the FileBrowser window at the top left to end it.
* `python scripts/test-syllable-browser.py` runs a fast one-hart check on
  existing local binaries. The interactive, development and matrix runs
  use distinct result folders. No mode changes the source HFS+ disk.

[Verification](evidence/syllable-browser-20261226/verification.json) records
the independent app/server process IDs, source and patch receipts, firmware,
kernel, boot and initrd hashes and six navigations per guest. A real tablet
opens lib, reloads, goes back, opens bin, goes up and closes the window.
The gate checks directory names, generation numbers, RGB hashes of the
entire client rectangle, restoration of the prior scanout, worker joins,
shared area balance, AppServer shutdown and Bash exit. Full QMP images and
serial logs stay under `build/syllable-browser-gates/`; the checked-in
[references](evidence/syllable-browser-20261226/scanouts.json) contain
digests only. They are never sent to the guest.

The build adapts all four upstream FileBrowser units (main, application,
mainwindow and toolbar), Button, ImageButton, PopupMenu, IconView,
IconDirectoryView, MemFile and the font RPC. It uses the Syllable catalog,
artwork, C++ layout, hit-testing, messages and software drawing. Listing
uses opendir/readdir/lstat in the application looper, not the native window
worker. A new request supersedes old batches. One shared icon is cached per
file type. There is no Wayland, X11 or host file browser.

This is a bounded, read-only profile, not a completed shell. The root is
the guest's newc file tree loaded from HFS+, not a live writable HFS+ mount.
Directory snapshots are limited to 128 entries. The View popup now uses
the original Menu worker to switch between List, Details and Icons.
The extended gate navigates into lib in Details and back, then restores
Icons. Use `python scripts/test-syllable-browser.py --matrix --repeat-views 4`
for repeated pointer and keyboard selections. The [extended run](evidence/syllable-browser-20261226/view-menu-verification.json)
checks 20 views and 12 menus per boot. The initial six captures
remain controls. Writing settings, launching files, symlinks, monitoring
and clipboard operations are outside this profile. The unadapted FileBrowser dependency report
printed during the PNG build is distinct from the subsequent read-only
application link. Original Syllable sources and patches retain upstream
notices and licenses.

The separate [Writer profile](SYLLABLE_WORK.md#directory-notifications)
enables the same FileBrowser to follow name changes on a volatile XNU
directory. It uses inotify and the native Application and Window loopers;
it does not change this read-only boot profile.
