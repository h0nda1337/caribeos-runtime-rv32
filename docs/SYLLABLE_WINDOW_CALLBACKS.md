# Syllable Window and child View on RV32

Run `./testproject.ps1 -Mode widget -Smp 2` in the runtime checkout. The
runner boots CBX with OpenSBI, installs the kernel and test initrd in a private
HFS+ disk, and executes the original Application, Window, Looper and View
code in a process separate from the original AppServer. No host windowing
protocol participates in drawing or input.

The test attaches a child with `AddChild` and calls `Show`. The Window's
native XNU worker receives the server's damage message, calls the child's
virtual `Paint` method, and submits drawing commands. QMP then clicks inside
the gold rectangle. Virtio input is routed through the server, Window hit
testing and the child's virtual `MouseDown`. The callback changes the
rectangle to green. The test client does not construct a render packet or
post either callback to itself. The old direct-protocol test still runs.

Checks distinguish the client PID, server PID and worker ID. Both callbacks
must run on the worker. The host compares all 30,720 client pixels for both
states, the decoration and unchanged exterior; close must restore the full
800x600 baseline. Out-of-bounds windows and child views must be rejected
before a valid window opens or repaints. Close must detach the child once,
join the worker, revoke its event port and release the thread pool.

The [three boot receipts](evidence/syllable-server-widget-20261129/verification.json)
retain UART excerpts, build hashes and 24 QMP captures (OpenSBI UP, OpenSBI
SMP2 and SecureSBI SMP2). Each run also returned to Bash and reaped it with
status zero. The images are guest scanouts, not renderings produced by a
host GUI toolkit.

Only single-buffered windows on the current desktop and at most 16 direct
children per window are exposed. The adapter validates layer ownership
before dispatch, uses server-bound event and reply ports, and accepts a
small set of raster commands. XNU uses normal worker priority; this does not
implement Syllable's display-priority scheduling. Bitmap windows, arbitrary
nested widgets, client text drawing, Desktop, Dock and FileBrowser are not
provided by this profile. The upstream patches retain their original terms.

The next stock control to test is `os::StringView`: its original `Paint`
uses `DrawText`, not `DrawString`, and `SetString` requests invalidation.
That gate must compare the glyphs before and after a label change and prove
that the server originated the second paint. The title drawn by the window
decorator is not evidence of working client text.
