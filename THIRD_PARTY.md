# Third-Party Components

| Component | Source/version | License | Role | Local modifications | Binary redistribution |
|---|---|---|---|---|---|
| XNU | [Apple xnu-2050.48.11](https://github.com/apple-oss-distributions/xnu/tree/xnu-2050.48.11) | APSL 2.0 and file notices | Companion kernel | RV32IMACSU CaribeOS port | Kernel may be packaged only with applicable source and notices |
| OpenSBI | QEMU default firmware, observed 1.7; [upstream](https://github.com/riscv-software-src/opensbi) | BSD-2-Clause | M-mode firmware/SBI | None | Not copied from the local QEMU install into Git or preview |
| QEMU | [11.0.0 reference environment](https://www.qemu.org/) | GPL-2.0 and component licenses | RV32 `virt` emulator | None | Not bundled in repository or preview ZIP |
| musl | [1.2.5](https://musl.libc.org/) | MIT-style terms in `COPYRIGHT` | RV32 libc and static userland | Build configuration/wrappers | License text included; corresponding source asset required for the public preview |
| GNU Bash | [5.3 plus official patches 1-5](https://www.gnu.org/software/bash/) | GPL-3.0-or-later | Interactive shell | RV32 static build configuration | License text included; same-place corresponding source required |
| GNU GCC/binutils/make | Local cross toolchain | GPL and exceptions | Build tools | None | Toolchain not redistributed |
| GNU libstdc++/libsupc++ | [GCC 15.1.0 source](https://gcc.gnu.org/pub/gcc/releases/gcc-15.1.0/) | GPL-3.0-or-later with GCC Runtime Library Exception 3.1 where stated by file | Optional real RV32-musl C++ runtime | No upstream source changes; generic locale and single-thread static configuration | Not published as a new binary asset; future packages need exact sources and applicable notices |
| SecureSBI | OpenSBI v1.9, `cbf9f6734dd85a982c63e3cb5db7ffe09da839ca` | OpenSBI file licenses, primarily BSD-2-Clause | Optional modified M-mode firmware | CaribeSSBI discovery, guest denial, Windows LLVM build fix | Separate source tree; not bundled in the Tranche 201 assets |
| Monocypher | [4.0.2](https://github.com/LoupVaillant/Monocypher/tree/4.0.2), `0d85f98c9d9b0227e42cf795cb527dff372b40a4` | BSD-2-Clause OR CC0-1.0; BSD option used | Standard Ed25519 verifier including optional Ed25519 module | None | Any new CBX binary must retain the upstream BSD notice |
| Mbed TLS | [3.6.5](https://github.com/Mbed-TLS/mbedtls/tree/v3.6.5), `e185d7fd85499c8ce5ca2a54f5cf8fe7dbe3f8df` | Apache-2.0 OR GPL-2.0-or-later; Apache option used | SHA-256 only, original CaribeOS zeroization adapter | None to upstream sources | Any new CBX binary must include Apache-2.0 and applicable upstream notices |
| Python cryptography | [43.0.3 reference host environment](https://cryptography.io/) | Apache-2.0 OR BSD-3-Clause and bundled dependency notices | Host-only developer Ed25519 signing | None | Not shipped in firmware, repository, or preview |
| LLVM/Clang/lld | Local LLVM 22.1.4 | Apache-2.0 with LLVM exceptions | SecureSBI RV32 PIE build on Windows | None | Toolchain not redistributed |
| Syllable AppServer | [SyllableOS source](https://github.com/SyllableOS/Syllable/tree/579e480a005321cc320e7e355e8dff398b689be8) | LGPL-2.0-only for the four selected decorator files | Real software-rendered window decorator | Bounded title and max helper; Layer adapter | Future binaries require exact sources, changes, full license, and application objects/relink instructions |
| font8x8 | [Pinned source](https://github.com/dhepper/font8x8/tree/8e279d2d864e79128e96188a6b9526cfa3fbfef9) | Public domain, upstream notices preserved | Temporary bitmap font, not Syllable's full font engine | None | Preserve upstream attribution |
| Pillow | Host Python library | HPND and upstream component notices | QEMU screenshot verification only | None | Not bundled |
| FreeType | [2.15.0 official mirror](https://github.com/freetype/freetype/tree/37515cf56ba3349656049edbed89ffc6f6466f2d) | FTL chosen; upstream per-file BDF/PCF, zlib and embedded HarfBuzz exceptions preserved | Static RV32-musl font rasterization dependency | None | Complete upstream notices and FreeType Team acknowledgment required; no new binary Release |
| Bitstream Vera | [1.10 GNOME distribution](https://download.gnome.org/sources/ttf-bitstream-vera/1.10/) | Bitstream Vera font terms, not BSD | Three unmodified TrueType font test inputs | None | Complete COPYRIGHT.TXT bundled; fonts not sold alone; modified fonts must be renamed |

Original CaribeOS build wrappers, configuration headers, and integration
scripts that mention or invoke Bash, musl, OpenSBI, QEMU, or the toolchain are
BSD-2-Clause only when they carry the CaribeOS SPDX header and appear in
`docs/RUNTIME_LICENSE_SCOPE.json`. They are not copies of those projects and do
not change any upstream license.

The source archives and extracted trees under `third_party/` are local build
inputs and are not committed. `scripts/build-musl-rv32.ps1` and
`scripts/build-bash-rv32.ps1` record upstream URLs and expected hashes.

The font preparer verifies the official FreeType tag/commit and every original
Git blob (allowing only checkout CRLF normalization). It does not claim GPG
verification. Vera's archive is pinned to the GNOME publisher's SHA-256
`3a84126ce11ef404d1453438e35450b9e0838220d262059e56cd8496ac6f5d15`.
Complete notices are retained in local sources and bundled with the optional
font initrd, including [the acknowledgment](ports/freetype/NOTICE.md).
The source trees and font binaries are not committed or relicensed BSD.
No proprietary host fonts are used. This dependency is not a replacement
implementation of Syllable Font or a claim of completed AppServer/Desktop.

The BSD-2-Clause license in this repository applies only to original CaribeOS
runtime code. It does not relicense XNU, GNU Bash, musl, OpenSBI, QEMU, the
toolchain, generated data, or any other external component.

Native Syllable IPC/areas use the unchanged LGPL-2.0-only `atheos/msgport.h`
and `atheos/areas.h` from
commit `579e480a005321cc320e7e355e8dff398b689be8`. The native dependency
preparer verifies SHA-256, preserves exact upstream copies and records audited
Message sources separately from compiled inputs. Its musl type and
XNU port/area adapters are independently written CaribeOS code, not copies of the
AtheOS kernel. The complete LGPL text remains in `ports/syllable/COPYING.LIB`.
Any later binary package must carry the exact new dependency sources, notices
and applicable relink material; the old Tranche 201 source asset is insufficient.

The C++ preparer pins GNU's published SHA-512, retains the full GCC source
archive locally and extracts only runtime/build inputs, preserving COPYING3,
COPYING.RUNTIME and per-file notices. Compiler headers, CRT and libgcc are
from the installed matching GCC 15.1.0 toolchain, not copied into Git. The
libstdc++ build does not use the installed newlib library or newlib FILE/errno
structures. The runtime is currently single-threaded; GCC's --disable-tls
configuration uses its emulated TLS support rather than an ELF PT_TLS segment.
This is not a claim of POSIX/native GUI thread support or full library syscall
coverage. No GNU/third-party input is added to the CaribeOS BSD allowlist.

The public-preview Release includes the same-place asset
`caribeos-tranche-201-corresponding-source.zip`. It contains the exact Bash 5.3
archive, official patches 1-5, musl 1.2.5 archive, maintained build-control
scripts, applicable license texts, runtime source snapshots, and a
cryptographic manifest. See `docs/PUBLIC_LICENSE_REVIEW.md` for the technical
review and exact upstream hashes.

The native Syllable String profile compiles the authentic libsyllable
implementation at the same pinned Syllable revision, retaining LGPL-2.0-only.
The public String header is unchanged after LF normalization. A versioned
LGPL source patch fixes reverse-trim underflow, ctype argument handling and
va_list formatting. The existing Font byte-length helper is isolated with
its original notices; no Font engine is implemented by that extraction.
Upstream/adapted hashes, full COPYING.LIB, application objects and a separate
String archive are retained for future corresponding-source/relink packages.
See [patch provenance](ports/syllable/patches/README.md). The original
preparer/test are BSD-2-Clause; neither relicenses these library inputs.
No new binary asset is released and the older source asset is not represented
as corresponding source for this new profile.

The genuine Message data-core profile compiles additional pinned libsyllable
Message, Flattenable/typecode and geometry interfaces under LGPL-2.0-only.
An auditable LGPL source/header patch adds bounded RV32 serialization and
explicitly omits unported Looper/Handler/Variant methods, without fake stubs.
The original exact-byte-count receive adapter and tests are BSD-2-Clause,
but do not relicense Message or its interfaces. Full notices and COPYING.LIB,
exact upstream/adapted source hashes, application objects and separate library
archives are retained for future corresponding-source/relink packaging.
See [Message core](docs/SYLLABLE_MESSAGE_CORE.md). No new binary Release is
published and the old source asset does not cover these new dependencies.

Native counting semaphores additionally consume unchanged
`atheos/semaphore.h` at the same Syllable revision. Its normalized SHA-256 is
`804102b669523edd9b18e1642f08199ee8e7ad42ad227420a3a41ea772d307f1`.
The preparer preserves the original LGPL-2.0-only notices and complete
COPYING.LIB. The independently written musl/RV32 API/type adapters and tests
are BSD-2-Clause, not copied Syllable semaphore kernel code. The backend is
native XNU/APSL 2.0. No third-party header enters the BSD source allowlist,
and no new binary package is published. See [counting profile](docs/SYLLABLE_NATIVE_SYNC.md).

The native raw-thread UAPI/probe and evidence tooling are original CaribeOS
BSD-2-Clause code. Their XNU backend retains APSL 2.0. The raw worker profile
does not modify or relicense musl, GNU emutls, Syllable or any other external
component, and is not a threaded libc/GNU compatibility claim. See
[thread boundary and gates](docs/SYLLABLE_NATIVE_THREADS.md).

The private-futex probe, runner integration and adversarial host log guards
are also original BSD-2-Clause runtime code; the independent native XNU
backend remains APSL-2.0. No upstream libc, Linux kernel futex implementation
or Syllable code is copied or relicensed by this dependency checkpoint.
See [private-only contract](docs/SYLLABLE_PRIVATE_FUTEX.md).

The musl TCB/TLS dependency probe uses the original musl 1.2.5 internal
headers and static library, including `__copy_tls`, `pthread_self` and
`__errno_location`. They remain unmodified under musl's MIT-style terms.
Its independently written probe/assembly/runner tooling is BSD-2-Clause;
it neither copies nor relicenses musl or implements pthread lifecycle.
See [TCB/TLS boundary](docs/SYLLABLE_MUSL_TCB.md).

The Locker profile additionally uses authentic `util/locker.h` and
`atheos/threads.h` at Syllable commit
`579e480a005321cc320e7e355e8dff398b689be8`, under their original
LGPL-2.0-only notices. Their normalized hashes and exact upstream/adapted
copies are retained by `scripts/prepare-syllable-locker.py`.
`locker-rv32.patch` is LGPL, not BSD; it preserves the original algorithm.
The independent RV32A atomic/identity/semaphore/TCB integration and probes
are BSD-2-Clause. Unmodified musl still retains MIT-style terms and XNU
retains APSL 2.0. Future binary distribution requires exact source, notices,
application objects and relink material; no new binary Release is published.
See [Locker scope](docs/SYLLABLE_NATIVE_LOCKER.md).

The Thread profile builds genuine `system/sys/appserver/libsyllable/util/thread.cpp`
and unmodified public Thread/exceptions/time headers from the same pinned
Syllable revision. Each normalized source is SHA-256 checked. The cpp has no
individual license banner: the matching Thread header credits Henrik Isaksson
(2002) and LGPL version 2, and the original component COPYING.LIB is retained.
That license basis is recorded explicitly, not treated as original BSD code.
The auditable `thread-rv32.patch` is LGPL-2.0-only and replaces process signals
with native cancellation/join, retirement after reaping, and error propagation.
Only independently written adapters/probes/tooling receive the runtime BSD license.
Original Syllable headers, musl TCB implementation and GNU C++ libraries keep
their own licenses. No new binary release is distributed by these gates.
See [Thread lifecycle and limits](docs/SYLLABLE_NATIVE_THREAD_API.md).

The Queue profile builds genuine `system/sys/appserver/libsyllable/util/messagequeue.cpp`
and unchanged `util/messagequeue.h` from the same Syllable revision, with
SHA-256 checked inputs and Kurt Skauen's complete LGPL-2.0-only notices.
The auditable `messagequeue-rv32.patch` retains LGPL and fixes ownership of
the intrusive tail after deletion; it is not original BSD code.
Independent native port integration/probes/tooling retain BSD-2-Clause.
XNU remains APSL, musl MIT-style, and GNU C++ keeps its own terms.
Future binary distribution needs exact source/notices/relink material;
this checkpoint does not create a new binary Release or complete AppServer.
See [MessageQueue and worker IPC limits](docs/SYLLABLE_NATIVE_QUEUE.md).

The native heap profile prepares a separate musl 1.2.5 source/sysroot from
the same verified official archive. All 2697 original regular-file inputs
are checked; mallocng, locks and public headers are unmodified. Only a
narrow RV32 syscall-header routing patch is applied under original MIT
terms, retaining byte-identical [musl COPYRIGHT](ports/musl/COPYRIGHT) and
its complete author/component notices. It is not relicensed runtime BSD.
Independent scope integration/probes/build/evidence tooling are BSD code;
XNU VM/cancellation changes remain APSL. Original Syllable/GNU licenses
remain unchanged. Exact prepared sources/static archive/relink material
stay local; no new binary Release or complete pthread runtime is published.
See [genuine allocator and worker Message scope](docs/SYLLABLE_NATIVE_HEAP.md).

Security sources are pinned by [security/dependencies.json](security/dependencies.json)
and obtained by `scripts/prepare-security-deps.py`. They remain unmodified,
ignored build inputs under `third_party/`. Monocypher and Mbed TLS upstream
trees include their complete license texts. This change publishes source and
wrappers only, not a new binary Release. The preserved Tranche 201 source
asset does not cover these new dependencies; future binary packaging must
include the exact new sources and notices rather than reusing that old asset.

The complete original Handler, MessageFilter and Looper sources and seven
public/platform headers are separately pinned at Syllable revision
`579e480a005321cc320e7e355e8dff398b689be8`. Their notices and unchanged public
class headers are preserved. `handler-rv32.patch` and
`looper-platform-rv32.patch` retain LGPL-2.0-only, not runtime BSD; the latter
adapts header includes, not filesystem/node-monitor backends. The historical
messages-header alias copies the exact original header and notices.
Source preparation and compiler/input guards alone are original BSD tools.
See [event-dispatch compilation boundaries](docs/SYLLABLE_LOOPER_BRINGUP.md).

The optional native Looper runtime uses a separate LGPL-2.0-only adaptation
of those complete original units. It preserves the real event loop rather
than replacing it. Its original BSD context/wake/diagnostic adapters do not
relicense Syllable or the genuine GNU exception runtime. Two unmodified GNU
15.1.0 libsupc++ units are compiled separately with native ELF TLS and a
supported zero-emergency-pool configuration; COPYING3 and COPYING.RUNTIME
remain with those prepared sources. The default single-thread GNU archive
is not replaced. Complete pthread/GNU threading, shared stdio, filesystem
node monitoring and the full AppServer/Desktop remain separate unfinished
contracts. No new binary asset is published; any future distribution needs
the exact corresponding sources, notices and relink materials.

The additional complete original Messenger unit/public header are pinned to
the same Syllable revision. A separate LGPL-2.0-only patch enables the original
Message reply/return-address methods, preserves their wire validation and
public class layouts, and adapts deadlines/diagnostics/temporary-port cleanup.
Variant remains excluded. These sources and patch retain all original LGPL
notices and COPYING.LIB; they are not relicensed runtime BSD. The independent
source preparer and test/host tools alone retain BSD-2-Clause. This is toolkit
transport integration, not a complete AppServer or a new binary distribution.

The separate Variant profile pins the original implementation and public
header from that same revision, preserves their LGPL-2.0-only notices and
COPYING.LIB, and enables original Message typed-value methods through a
separate provider. `variant-runtime-rv32.patch` remains LGPL, not runtime BSD;
only independent integration/probe/verification tools are original BSD code.
This is a real Control dependency, not a replacement Control/GUI or complete
AppServer. All GNU, musl and XNU licensing boundaries remain unchanged.
See [original GUI typed values](docs/SYLLABLE_NATIVE_VARIANT.md).

The complete original GUI client and 27-unit AppServer compilation audits
use that same pinned revision and retain original notices. Only the two
Application/Font include patches alter upstream sources, under their original
LGPL-2.0-only terms. The scoped server include umbrella and independent
auditors alone are original BSD integration code. Mixed server license text
is retained for review; compiling it does not authorize relicensing or a new
binary Release. See [the authentic client/server frontier](docs/SYLLABLE_CLIENT_SERVER_FRONTIER.md).

The RV32 scalar raster profile applies a separate server patch to the same
pinned DisplayDriver; the pristine compilation audit remains available.
Its historical GNU Library v2 grant, GPL wording and SDL attribution are
unchanged. This is not a BSD relicense or a reviewed binary distribution.

The [native display profile](docs/SYLLABLE_NATIVE_DISPLAY.md) uses the same
pinned server bitmap, sprite, line and raster sources and original client
bitmap color tables. The patch to desktop.cpp remains under that file's
existing terms; its notices and upstream attribution are retained. The
independently authored native driver and probe do not change those grants.

The experimental executable link also compiles the complete original GUI
region.cpp and utility shortcutkey.cpp from the verified revision. Upstream
files and attribution are unchanged; where per-file notices are absent no
CaribeOS license is inferred. The derived server-entry patch retains the
original server.cpp grant and historical notices. No executable is published.

The native session builds the original Syllable server with derived input,
keyboard, lifecycle, font and policy patches and includes only the two key
tables from the pinned system/sys/kernel/drivers/keyboard/kbd.c, with its
original copyright and license notice. It does not port the PC keyboard
driver's hardware code. The local test image embeds unmodified Vera, Vera
Bold and Vera Sans Mono plus the Bitstream copyright/license file. No
generated binary or font asset is included in the source commit.

The [peer registration profile](docs/SYLLABLE_PEER_REGISTRATION.md) uses the
same pinned AppServer and libsyllable sources. Derived patches retain all
upstream notices. The XNU IPC changes remain in the separately licensed XNU
repository; adding a runtime adapter does not relicense either project.

The Application profile uses the pinned libsyllable Application, View,
Locale, Resources and ShortcutKey sources. The derived Application and
Locale patches retain their upstream notices and terms. No font, linked
client executable, upstream source archive or binary Release is published.

The Window link-only gate additionally compiles pinned upstream Menu,
ScrollBar, standard bitmap data/header and the client GUI Desktop class.
All existing notices are retained; no BSD licensing is inferred for these files.

The View/Font profile adapts the original libsyllable Font protocol and
server dispatch. Glyph advances are computed by the pinned server font
implementation using FreeType and unmodified Vera faces; their existing
licenses and font notices continue to apply.

The visible window profile executes the pinned Syllable server's window,
layer, decorator and render implementations. The new native controller
route and test client do not relicense that code. The QMP frames are
generated guest evidence, not a redistribution of fonts or linked binaries.

The optional FileBrowser PNG profile builds libpng 1.6.59 (PNG Reference
Library License version 2; upstream LICENSE) and zlib 1.4 (zlib license;
upstream LICENSE) from pinned upstream Git revisions. See scripts/syllable_png.py.
Their source trees, archives, and the FileBrowser artwork are not vendored
here. The Syllable translator and image library retain their original notices;
the runtime BSD-2-Clause license does not apply to these dependencies or images.

### Native desktop and terminal profiles

The desktop build reads Syllable commit
`579e480a005321cc320e7e355e8dff398b689be8` from a local checkout, verifies
Git blob IDs and records the source and patch digests. The Desktop, Dock,
FileBrowser, keymap, menu, AppServer and library units retain the terms
and attribution of the respective files. Resources extracted during the
build (including icons, catalogues and keymaps) are not original BSD code.
The FileBrowser watch patch adapts the Application (Arno Klenke, 2003)
and libsyllable IconDirectoryView (Kurt Skauen, 1999-2001, and The Syllable
Team, 2003). Both retain their GNU Library GPL version 2 terms. The
separate native XNU event adapter is original CaribeOS code.
The Writer-only browser links the adapted FileBrowser and IconDirectoryView
with the same Syllable TextView, Button, Window, menu and clipboard
providers used by AEdit. The file command and AppServer damage-delivery
patches are derived changes, not part of the BSD grant. See the original
source headers for the applicable terms.

The terminal profile additionally compiles the upstream
`system/apps/utils/aterm/tview.cpp` (Kurt Skauen, GPL-2.0-or-later) and
`settings.cpp` with their headers. The settings sources and the terminal
icon are upstream material, not covered by the runtime grant; do not infer
separate redistribution rights from absent file headers. The original
CaribeOS PTY controller is a separate source file. Its BSD notice does not
apply to the linked Terminal executable. GNU Bash remains GPL-3.0-or-later
and runs as a distinct process. Musl, Vera and the remaining dependencies
retain their respective terms. The evidence inventory contains hashes, not
the built ELFs, original assets or disk images. Review all per-file terms,
artwork rights, corresponding source and relinking obligations before
any binary distribution.

### Studio and AEdit

The same revision supplies the AEdit 2.3 sources in
`system/apps/utils/aedit` (Kristian Van Der Vliet, 2000-2002; Jonas
Jarvoll, 2004-2006; GPL-2.0-or-later). This profile builds the actual
window, edit view, buffer and icon loader with a CaribeOS process adapter.
The local patch also adapts the original libsyllable TextView, ScrollBar,
standard bitmap and Clipboard units (Kurt Skauen, the Syllable Team and
Rick Caudill; GNU Library GPL version 2). StatusBar's header carries the
Syllable Team's 2005 Library GPL version 2 notice; statusbar.cpp has no
separate file header. Do not infer independent license grants for the
catalogs, icons or unmarked files. The Dock uses the upstream AEdit icon.

The Work profile also uses the original libsyllable Button (Kurt Skauen,
1999-2001; The Syllable Team, 2003-2004) and Window (Kurt Skauen,
1999-2001; The Syllable Team, 2003), both GNU Library GPL version 2.
The changes to the AppServer input loop in `desktop-flow.patch` retain
its Library GPL version 2 notice (Kurt Skauen, 1999-2001).

The original runtime adapter, document checks, supervisor and test code
are separate from the derived changes in `desktop-editor.patch`,
`desktop-work.patch`, `desktop-logout.patch` (AEdit window review,
GPL-2.0-or-later) and `desktop-flow.patch`. The
BSD-2-Clause grant does not relicense those changes. The build records
source and patch digests locally; no editor binary or extracted art is
included here. As above, check all notices, source and relinking duties
and artwork permissions before distributing binaries or disk images.

### DockClock

The same pinned Syllable tree supplies
`system/apps/desktop/dock_plugins/clock/Clock.cpp` (Andrew Kennan,
2002; GPL-2.0-or-later). The local `desktop-clock.patch` retains that
license and its notice. It statically attaches the original DockClock
view to Dock, uses the native window looper timer, reads UTC via
`get_real_time()` and omits dynamic plugin loading, fork and writable
preferences. This does not relicense Dock or the linked executable.
Neither the upstream binary nor a firmware or QEMU image is shipped here.

### Workspace Switcher

`scripts/syllable_desktop.py` obtains `system/apps/desktop/dock_plugins/Switcher/`
from the same pinned tree. It verifies the SHA-256 of `Switcher.cpp`,
`images/back.png` and `images/forward.png` before applying a local,
insertions-only adaptation (`desktop-switcher-local.patch`). The plugin
credits The Knights of Syllable. Its source has no explicit per-file
license header. Do not infer a grant from the surrounding Dock. None of
these three inputs is included here. Review source and artwork rights
before redistributing the plugin, a linked Dock or an image.

`desktop-switcher.patch` (Dock.cpp and Dock.h) and `desktop-spaces.patch`
(server.cpp, swindow.cpp and sapplication.cpp) retain the upstream GNU
Library GPL version 2 terms. The original session protocol and tests are
separate; the runtime BSD license does not relicense the patches, plugin,
artwork, linked programs or other Syllable files.

### Terminal selection

`desktop-selection.patch` adapts the existing selection, word expansion,
highlighting, Copy and Paste paths of the pinned Syllable aterm TermView.
The tview.cpp and tview.h notices remain in force (Kurt Skauen,
GPL-2.0-or-later). Terminal links the same modified upstream libsyllable
Clipboard object as AEdit, not a replacement host clipboard. Its GNU
Library GPL v2 terms still apply. The original PTY queue and the test
driver are separate from both upstream components.

`desktop-geometry.patch` adapts the pinned aterm TermView resize and
scrollback paths (Kurt Skauen, GPL-2.0-or-later). `desktop-grip.patch`
adapts the AtheOS/Syllable AppServer input and window sources;
`desktop-layout.patch` adapts libsyllable Window (Kurt Skauen and the
Syllable Team); `desktop-browser-limits.patch` adapts FileBrowser's
MainWindow (Arno Klenke). Those three patches retain the source files'
GNU Library GPL version 2 notices. No upstream component is relicensed.

`desktop-backbuffer.patch` and `desktop-winselect.patch` adapt the pinned
AtheOS/Syllable application server's toplayer.cpp, winselect.cpp,
swindow.cpp and server.cpp (Kurt Skauen and the Syllable Team, GNU
Library GPL version 2). They use the existing WinSelect painter and
TopLayer damage tracking. The separate CaribeOS private-area bridge
and guest verifier do not change those licenses.

### Desktop Preferences and Local Artwork

The preferences profile builds `system/apps/utils/Preferences/Desktop`
(Arno Klenke, 2003; font work by Andreas Benzler, 2006) at Syllable
revision `579e480a005321cc320e7e355e8dff398b689be8`. On 2026-12-27
CaribeOS adapted its event exchange, window, lists and controls, the
Desktop background path and AppServer's bitmap admission checks. See
`desktop-preferences.patch`, `desktop-wallpaper.patch` and
`desktop-stripes.patch`. The Desktop, AppServer and library notices
(Arno Klenke, Kurt Skauen and the Syllable Team) remain GNU Library GPL
version 2. The panel's catalogs and original icon stay with that component.

Only a local build requests two wallpapers from that revision under
`system/apps/utils/Builder/resources/wallpapers/`: `Adrian/Syllable Curve.png`
and `Dmitry/Syllable-dark-RGB.png`. Directory names are provenance, not
license grants. Their redistribution rights have not been established.
The README documents one guest session with an unedited
[QEMU screenshot](docs/screenshots/syllable-desktop-rv32.png). It shows
Syllable's icons and part of Syllable Curve behind the application windows.
The frame is `opensbi-smp2/work/saved.png` from `graphical-check`; see the
[RGB reference](docs/evidence/syllable-work-20261227/graphical-work.json).
This illustration is not a standalone wallpaper or a grant to reuse the
artwork under the runtime license. No source wallpapers are included.
Do not publish the initrd, disk or captures as release assets. The decoder
uses the existing libpng and zlib providers under their original terms.

### Work File Drag and Drop

CaribeOS adapted the following sources on 2026-12-27 at the same pinned
Syllable revision. Original notices and licenses remain in force.

* `desktop-drag-source.patch`: IconDirectoryView, and
  `desktop-drag-server.patch`: server.cpp and swindow.cpp (Kurt Skauen,
  1999-2001; Syllable Team, 2003-2004), GNU Library GPL version 2.
* `desktop-drag-editor.patch`: AEdit appwindow and editview (Kristian
  Van Der Vliet, 2000-2002; Jonas Jarvoll, 2004-2006), GNU GPL version 2
  or later. The port uses its original EditView mouse-up path and the
  Syllable file/path convention, with guest-side version checks.
