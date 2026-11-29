# Native Syllable View and font metrics

Run `./testproject.ps1 -Mode type -Smp 2` from the runtime checkout.
This profile builds the authenticated IPC kernel variant and an isolated
initrd. The runner installs them in a temporary HFS+ copy, not the base
disk. The original Window link-only executable is not installed.

The guest launches the pinned Syllable AppServer and a separate RV32-musl
client from Bash. The client constructs an original unattached `os::View`.
Its constructor requests the configured regular font; the probe obtains
that font from the View, not from a separate test implementation.

* XNU identifies the sender and reply port on the per-app command channel.
  Each SrvApplication owns its font tokens and never recycles them. Tokens
  are not server addresses. The current ceiling is 32 live nodes per app.
* The application worker hands a validated route and its live receive
  buffer to the controller. It cannot receive again until the controller
  completes or cancels that request. The controller runs FreeType where
  the packaged font files are accessible; shutdown cancels before joining.
* Syllable FontNode and SFontInstance select the Vera faces and measure
  glyphs. Width batches accept up to 32 counted UTF-8 strings in 4096
  bytes. Packed lengths are copied rather than dereferenced unaligned.
* The test compares proportional and monospaced widths, empty text, UTF-8,
  doubled strings, point-size changes and ascender changes. A short batch
  must fail without disabling later queries. Tokens for a failed font
  constructor, a released fixed font and the View's destroyed font must
  all be gone before the application quits.

The [boot receipts](evidence/syllable-server-type-20261129/verification.json)
include the real client/server PIDs, numeric widths, app worker joins,
firmware, kernel and initrd hashes, graphics checks and Bash exit.
The cursor captures are **not** text or window captures.

## Window boundary

`Application::CreateWindow` and `Window::_Cleanup` still need a bounded,
validated open/close protocol. The upstream constructor expects a real
command port and a top-layer handle; its event port is distinct from the
application's registration port. The original server also starts a window
thread and accepts render packets containing handles. Before exposing that
path, authenticate the window's event route, validate command lengths and
object ownership, and make failed opens release resources without sending
close to an invalid port. Require guest paint and a changed QMP scanout
before calling a window visible. No Desktop shell, Dock or FileBrowser is
claimed here.

The [native server window profile](SYLLABLE_VISIBLE_WINDOW.md) exercises
the server-side opening, painting and closure boundary with a protocol client.
