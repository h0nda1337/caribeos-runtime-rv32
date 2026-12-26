# Syllable Studio on XNU RV32

Use the matching `develop/syllable-native-v0.2` trees and the build inputs
from [Dock](SYLLABLE_DOCK.md) and [Terminal](SYLLABLE_TERMINAL.md). From
the runtime directory, build and check once, then start the interactive VM:

~~~powershell
.\testproject.ps1 -Mode studio-check
.\testproject.ps1 -Mode studio -Smp 2
~~~

The session uses a private HFS+ copy and the CaribeBootX ELF. OpenSBI or
SecureSBI enters the same RV32 XNU kernel. Syllable AppServer owns the
virtio-gpu display and receives virtio keyboard and tablet events. No X11
or Wayland server is involved. The actual guest Bash runs on a PTY in
Terminal; the serial shell remains independent.

## Try it

1. Type `echo $BASH_VERSION`, `uname -m` and `tty` in Terminal.
2. Click the Syllable logo, choose FileBrowser, then double-click `lib`
   and `caribe.note`. The supervisor starts the fixed `/bin/AEdit` image,
   not a program named by the file or its extension.
3. Select all with Ctrl+A, copy with Ctrl+C, then close AEdit with the
   left title-bar button. Open AEdit again from the Dock and paste with
   Ctrl+V. The clipboard survives the first editor process. Try Ctrl+Z,
   Ctrl+Y, Ctrl+X and the Edit menu.
4. Minimize using the first button on the right. Click the pencil icon
   in the Dock to restore the window. Close the editor and browser.
5. Double-click Documents, then LICENSE. The original ScrollBar controls
   and Home, End, PageUp, PageDown, Ctrl+Home and Ctrl+End navigate text.
6. Use Quit in the Dock to close the desktop, reap the clients and return
   the display and shared resources.

**RAM only:** closing a document or logging out discards edits without
saving. One editor, one FileBrowser, one Terminal; close an instance to
open another. No file creation, file requester, writes to the initrd or
persistent clipboard. The launcher admits regular, bounded UTF-8 text
(up to 4096 bytes, tabs and line breaks including CRLF); unsupported
files are declined by the supervisor. Text availability is limited by
the included fonts and keyboard layout. Do not put sensitive information
on the shared, session-wide plain text clipboard.

## Evidence

The checker exercises OpenSBI UP, OpenSBI SMP2 and SecureSBI SMP2. In
each case it compares two consecutive full 800x600 RGB scanouts at each
checkpoint with [the reference hashes](evidence/syllable-dock-20261226/studio-scanouts.json).
It also checks distinct CPU0 processes, window worker lifetimes, Dock
selection, clipboard ownership and byte counts, PTY hangup and the
post-session resource baseline. An additional private image tests empty
cuts, a full selection, a UTF-8 boundary, tabs and long lines; oversized,
binary and invalid UTF-8 inputs must fail before creating an Application.

Results and screenshots are local under `build/syllable-studio-gates`.
`verification.json` is authoritative only when its result is `PASS`.
The upstream sources, GUI resources, builds and captures are not part of
the original BSD-licensed runtime. See [third-party terms](../THIRD_PARTY.md).
