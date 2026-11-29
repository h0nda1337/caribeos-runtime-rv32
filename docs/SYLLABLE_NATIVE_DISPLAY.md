# Original Syllable DisplayDriver on native XNU scanout

The original server's `desktop.cpp` now selects the CaribeOS framebuffer on
RV32. The new backend implements the original DisplayDriver interface. It
opens `/dev/caribe-graphics`, validates the reported XRGB8888 mode and stride,
and creates an XNU shared area. The original SrvBitmap holds a separate view
of that object, registered in the original bitmap registry. Unsupported modes
are rejected; there is no VESA BIOS, X11 or Wayland path on this target.

## What ran

From interactive Bash, a test process constructs the same driver and screen
bitmap that the patched desktop initialization calls. It invokes the original
FillRect, DrawLine and overlapping BltBitmap. Each operation submits its
damaged rectangle to the device; offscreen drawing submits none. The guest
checks operation counts, shared pixels and independent view lifetimes. It
also deliberately leaves only one area slot free: the driver can create the
backing but cannot clone it. Open fails with ENOSPC, no bitmap is published,
and page and view counts return to baseline.

The host compares all 3,072 pixels of a tile against a separate reference in
the QMP screendump. A sentinel written outside the final damage rectangle
must stay invisible. The three captures match on OpenSBI UP, OpenSBI SMP2
and SecureSBI SMP2. Each boot also exercised the separate decorator/input
regression and ended with Bash exit 0; the two SMP boots passed kernel Gate F.

## Reproduce

```powershell
.\testproject.ps1 -Mode display
.\testproject.ps1 -Mode display -Smp 2
.\scripts\test-syllable-raster.ps1 -Profile display -Smp 2 -Bios ../../securesbi/build/platform/generic/firmware/fw_dynamic.bin
python tools/collect-syllable-raster.py --profile display
```

The prepared runner builds a profile-specific initrd and modifies a private
HFS+ copy only. It enables native threads, futexes and heap in this profile.
An earlier UP run with only native threads aborted (status 134). The same
probe ELF passed after enabling the other two options; no abort-site
backtrace was collected. The final ELF also covers ENOSPC cleanup.
See the [verified object, boot, UART and capture hashes](evidence/syllable-server-display-20261128/verification.json).

## What did not run

This is one controller process, not an AppServer session. The compiled
desktop unit references the verified open path, but its full init_desktops,
TopLayer, cursor and client dispatch have not executed in this profile. The
probe does not test worker file-descriptor sharing or automatically present
arbitrary direct writes to the area. Of the 27 original server units, 25
compile here; the original VESA unit is bypassed and server.cpp remains to
be ported. Desktop, Dock and FileBrowser are not running in these captures.

For the subsequent compile and executable link attempt, see
[the native AppServer entry](SYLLABLE_SERVER_ENTRY.md).
