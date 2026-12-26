# Syllable PNG and native shared bitmaps

Run `powershell -NoProfile -File .\testproject.ps1 -Mode png` in the runtime checkout.
Use the RV32 cross-toolchain and prepared Syllable/graphics prerequisites from
the resource and label profiles. The runner also needs Python with Pillow,
the sibling XNU repository (surface ABI introduced in 4bf0119) and the
SecureSBI generic RV32 firmware. The first build checks out the exact zlib
and libpng revisions in `scripts/syllable_png.py` into ignored local trees.
This is a test session, not the complete FileBrowser or desktop.

The runner refreshes the affected kernel objects and the real AppServer,
creates a private HFS+ image, boots the CaribeBootX ELF and verifies:

* OpenSBI UP and SMP, then SecureSBI SMP, RV32IMAC, 256 MiB.
* The original Syllable Resources reader, eight PNG resources decoded by
  the progressive translator, per-image BGRA CRCs and truncated input rejection.
* Independent AppServer and gallery processes. One AppServer channel grants
  one client clone per bitmap. Client-side creation, overlarge dimensions,
  generic area access, the wrong page count, a repeated clone and double
  releases must fail. A 1x1 control accounts for one page and two views.
* Eight decoded images share ten pages in sixteen views. Their original
  BitmapImage / View calls reach the Syllable software renderer. A QMP
  scanout must match the independent host decode and blend calculation
  at every pixel of the 352 x 144 client rectangle.
* Closing the window using the virtual tablet restores the initial scanout.
  The area counts return to baseline, both workers exit and Bash returns zero.
* A separate About regression compares twelve frames on the same kernel.

See [the measured run](evidence/syllable-png-20261226/verification.json).
The [per-process checks](evidence/syllable-png-20261226/local-views.json)
need XNU `fcca999` or newer. They distinguish the client view from the
server's retained bitmap before the clone and after client release, and
count exactly eight local views across ten pages in the running gallery.
Full serial logs and QMP screenshots are generated locally under
`build/syllable-png-gates/<firmware>-smp<n>/`. Original artwork and codec
archives are not distributed here. The `unresolvedFileBrowser` field measures
the original, unadapted application against this library profile only.

The opt-in `native-surfaces` ABI reserves [0x6e000000, 0x70000000) for
bounded, CPU-0, read/write pixel mappings. They are not inherited or valid
as native stacks, TLS or futex keys. This profile supports one complete
RGB32 raster up to 256 x 256, equal-size blits and a restricted render
protocol. It is not a general image loader or an X11/Wayland client.
