# Original SrvWindow on RV32

Run `./testproject.ps1 -Mode window -Smp 2` in the runtime checkout.
The runner builds a private HFS+ image and uses the same authenticated IPC
kernel as the View/font gate. It captures the QEMU scanout automatically.

The RV32 client registers a genuine Application, creates an original View
and requests a decorated window using the Syllable wire protocol. The
original AppServer constructs SrvWindow, WndBorder and DefaultDecorator
and attaches them to the active desktop. The controller opens the window
on the registered public listener, where XNU can attest the client's event
port and mint a generation-tagged private command channel. The cookie sent
to the server is echoed in M_PAINT; it is never dereferenced by the server.

The controller polls one command per window per pass. This keeps all layer
mutations, FreeType and display file I/O on the controller while the app
registration workers stay alive. Only a bounded, single-buffered window on
the current desktop is exposed. Render packets must match the window's root
layer, the exact count/length and the authenticated reply route. The whole
batch is checked before applying its first command. Current operations are
set-font, show/hide, begin/end update and fill-rectangle. System-wide window
discovery and the legacy arbitrary command dispatcher are not enabled.

The guest receives an actual M_PAINT identifying its own View and a damage
rectangle. It paints a 240 by 128 client area and acknowledges the paint.
The host checks its 30,720 RGB pixels, title decoration, unchanged exterior,
and exact restoration of all 480,000 screen pixels on close. A second client
exits without closing; revocation must also remove the window and leave a
usable server. The older font, Application, input, graphics and Bash gates
still run. See the [receipts](evidence/syllable-server-window-20261129/verification.json).

This is a real server window, not yet the full client-side os::Window event
loop. The current client speaks the protocol explicitly. Child View creation,
normal widget callbacks, Desktop, Dock and FileBrowser are separate milestones.

The subsequent [Window/child View profile](SYLLABLE_WINDOW_CALLBACKS.md) keeps
this protocol gate as a regression and exercises the higher-level client API.
