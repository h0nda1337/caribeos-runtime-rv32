# Syllable DisplayDriver on RV32

The opt-in raster profile compiles 25 of the 27 original AppServer translation
units at Syllable revision `579e480a005321cc320e7e355e8dff398b689be8`.
The unchanged pristine-source audit still reports 24. Neither figure measures
desktop completion.

The patch selects the original scalar paths instead of x86 MMX and excludes
the x86 executable copy-row buffer. In-place blits traverse rows in overlap
order and use musl memmove; the 16-bit fill no longer issues 32-bit stores
at halfword-aligned offsets. Scalar stretch paths stop before the unnecessary
source read after the last output pixel. The original scalar stretch and
glyph implementations are compiled, not covered by this guest test.

## Run

From the prepared runtime checkout on Windows:

```powershell
.\testproject.ps1 -Mode raster
.\testproject.ps1 -Mode raster -Smp 2
.\scripts\test-syllable-raster.ps1 -Smp 2 -Bios ../../securesbi/build/platform/generic/firmware/fw_dynamic.bin
```

The runner recompiles the inventory, links an RV32-musl test executable with
the real server objects, and builds a separate initrd. Only a private HFS+
copy receives the kernel and initrd; the runner deletes that copy on exit.
It uses the existing XNU ELF, not a new kernel build. The strict CPU profile
disables F/D/H. Boot remains SBI firmware -> CaribeBootX ELF -> virtio-blk
HFS+ -> XNU -> interactive Bash. No Wayland or X11 is involved.

## Verified

On OpenSBI UP, OpenSBI SMP2 and SecureSBI SMP2, Bash executed the linked
probe. It compared all backing bytes in 7,168 overlap cases against an
immutable snapshot, checked an odd-width padded RGB565 fill, and called the
original DisplayDriver::ClipLine. A diagnostic tile went through the real
graphics device: one BLIT and one PRESENT. The runner compared every one of
its 3,072 pixels in a QMP screendump with an independent host reference.
The existing decorator/input regression then ran separately, returned to
Bash and exited zero. Both two-hart runs passed SMP Gate F.

[Evidence: object hashes, selected UART, full UART hashes and capture hashes](evidence/syllable-server-raster-20261128/verification.json).
Full serial logs remain in the respective local `build/graphics-tests/*-raster`
directories. To validate all three runs against current artifacts and refresh
the compact evidence, run `python tools/collect-syllable-raster.py`.

## Remaining Boundary

There is no running original AppServer yet. The probe calls the scalar row
and fill providers and submits the test tile directly; it does **not**
construct a DisplayDriver instance or use an AppServer client handshake.
The original VESA backend needs a native replacement. In particular,
`desktop.cpp` expects Open() to return an area ID and reads that area's
address and stride. Implement a native display driver that owns that
backing area and presents damage to the graphics device. The original
`server.cpp` also needs the filesystem/watch and typed message-code path
resolved before the server can service the original clients.

The subsequent [native display profile](SYLLABLE_NATIVE_DISPLAY.md) exercises
that area ownership and damage path using a real driver and SrvBitmap.
