# Interactive Syllable Terminal on XNU RV32

Build the XNU self-image with support for `native-desktop` on
`develop/syllable-native-v0.2`. Use the matching runtime and the pinned source and
toolchain prerequisites of the [Dock](SYLLABLE_DOCK.md). Run these from
the runtime directory. The first command rebuilds the graphical providers;
the second reuses those local builds and opens a QEMU display.

~~~powershell
.\testproject.ps1 -Mode terminal-check
.\testproject.ps1 -Mode terminal -Smp 2
~~~

A private HFS+ copy boots through the firmware and CaribeBootX ELF. The
session manager selects Syllable from the read-only initrd. Type in the
focused Terminal. Try `echo $BASH_VERSION`, `tty`, `ls -F /usr`,
`cd /usr/lib`, `cat caribe.note | wc -l` or `caribectl`. Up recalls the
last command; Ctrl+C cancels a line or interrupts `sleep 15`. The
leftmost titlebar button closes the terminal. The first button on the
right minimizes it; click its task icon to restore. Use the top-left
Syllable menu to reopen Terminal, start FileBrowser or About, or Quit the
desktop. The shell runs inside the guest, not in the host console.

## Data path

* The session supervisor launches a separate RV32 Terminal. Its controller
  opens and unlocks the [native XNU PTY](SYLLABLE_PTY.md) and forks before
  creating GUI workers. The child creates a session and foreground process
  group, acquires the slave and execs real GNU Bash with standard descriptors
  attached to the slave. The UART shell is separate.
* Syllable's original aterm TermView and TermSettings are built from the
  pinned upstream tree. A CaribeOS Application/Window bridge replaces the
  host-specific program launcher and preferences. The Window worker processes
  AppServer key events and paints the glyph grid. A bounded queue and a
  nonblocking Application timer carry input and output through the master.
  Only the controller uses Linux descriptors. No X11 or Wayland is involved.
* `native-exec-pool` selects 12 image slots and 3,968 frames. Together
  with `native-desktop` it selects 16 slots and 3,840 frames: four
  additional 128 KiB user stacks in the same 17 MiB image reservation.
  Without pooling the original eight fixed slots remain. Interpreter
  images and transactional replacements still require a free slot.
  Run `.\testproject.ps1 -Mode pool-check` for saturation, rollback and
  refill. Desktop pressure includes 13 concurrent children each checking
  160 private pages, plus two rounds of mixed large/small executables.
  Inspect `build/syllable-pool-gates/verification.json` for each layout.
* `native-desktop` selects the [larger metadata tables](SYLLABLE_NATIVE.md#desktop-pressure)
  for the three-client session. The supervisor samples the kernel-reported
  limits, not a hardcoded desktop budget. Other Dock profiles keep their
  original limits. Use `-Mode limits-check` for both configurations.

## Command tools

The terminal image includes ten small CaribeOS applets built from
[`caribe_tools.c`](../userland/caribe_tools.c) against RV32 musl:
`ls -alF1`, `uname -asnrvm`, `cat`, `head -n`, `wc -lwc`, `tty`, `id`,
`sleep` (integer seconds), `printenv` and `clear`. Each name starts the
same static executable as a separate guest process. These are not GNU
coreutils. Bash supplies editing, expansion, pipes, jobs and builtins.
The Linux ABI presents `Linux caribeos riscv32` to `uname -snm`; the actual
kernel is XNU-CaribeOS. The terminal does not proxy host commands.

`-Mode tools-check` runs [30 cases twice per boot](evidence/syllable-dock-20261226/tools-verification.json)
under serial Bash across three enabled boots and an ordinary SMP2 boot.
It also checks directory-relative access, invalid descriptors, the console
identity, and page and process accounting directly from an RV32 program.
The XNU free list and private process backing are separate counters.

## Verification

The [matrix](evidence/syllable-dock-20261226/terminal-verification.json)
covers OpenSBI UP, OpenSBI SMP2 and SecureSBI SMP2. Each boot uses QMP
virtio input and compares [29 full RGB scanouts](evidence/syllable-dock-20261226/terminal-scanouts.json),
including editing, history, ANSI attributes, minimize/restore, the PTY name,
directory traversal, a two-process pipe, a Ctrl+C status of 130, return to
a clean prompt, and concurrent FileBrowser, About and Terminal. Three different Bash children must exit
normally, hang up on a window close and hang up on logout, respectively.
The runner checks owner PIDs, CPU affinity, all 11 external execs, Dock task
transitions, menu joins, lost messages, resource return and final PID 1
reaping. See `build/syllable-terminal-gates/<case>/` for local logs and PNGs.
A local one-boot check is `python scripts/test-syllable-desktop.py --terminal --smp 2`.

This is one PTY pair, a US keymap, an initial 64x20 grid and a bounded
scrollback, not a full modern terminal emulator or a general devpts mount.
No persistent preferences, host clipboard integration, writable home or
complete Unix tool suite are implied. Source patches keep their upstream
terms; see [third-party licensing](../THIRD_PARTY.md). No upstream binary
distribution is part of the source checkout.

## Window geometry

Run `.\testproject.ps1 -Mode geometry-check` and then
`.\testproject.ps1 -Mode spaces -Smp 2`. In Terminal, try
`echo $COLUMNS $LINES` before and after clicking the zoom button and
after dragging the lower right corner. At the fixed 800x600 resolution
the tested zoom sequence is 64x20, 99x31, 64x20. A 160x108 shrink then
gives 44x14. This is Bash reading a real XNU PTY, not a local echo.

- The TermView looper publishes a coherent four-field size. The PTY
  controller applies TIOCSWINSZ and checks TIOCGWINSZ, including pixels.
  Shrinking drops blank bottom rows before moving text into scrollback.
  It bounds the active and saved cursor but does not reflow old lines.
- AppServer validates WR_SET_SIZE_LIMITS from the window owner. During
  a border drag it yields to rendering while a size or paint is pending,
  with a 250 ms bound per deferred step. AEdit and Work FileBrowser
  flush child frames before acknowledging the parent. Intermediate
  motion may coalesce, but each final rectangle must be acknowledged.
- The test shrinks windows past their minimum, resizes Save As and
  Rename while open, and reads back `Desktop/Work/tiny` in Terminal
  and from the outer Bash after logout. Work remains RAM-only. Each
  of the three boot profiles checks [31 RGB states](evidence/syllable-work-20261227/geometry.json),
  frame owners, PTY readbacks, file operations and resource balance.
  The local UART, PNGs and report are under `build/syllable-geometry-gates`.

## Terminal and AEdit

Run `.\testproject.ps1 -Mode clipboard-check`, then
`.\testproject.ps1 -Mode spaces -Smp 2`. In Terminal, drag across cells
or double-click a word. Use Ctrl+Shift+C or Ctrl+Insert to copy and
Ctrl+Shift+V or Shift+Insert to paste. In AEdit use Ctrl+C and Ctrl+V.
The clipboard belongs to the guest AppServer and ends with the session.

TermView selects the visible cells, not the unused columns of a TextLine.
Resizing, changing scrollback and incoming output clear a stale selection.
Copy goes through the same libsyllable Clipboard as AEdit and only clears
the highlighted text on an acknowledged copy. Terminal accepts a single
printable ASCII line of at most 512 bytes. Control bytes, line breaks,
non-ASCII text, overlong values or insufficient queue space prevent the
whole paste. The title reports the refusal. No Return is appended: review
the input before submitting it. Ordinary Ctrl+C is still a PTY interrupt.
Bare modifiers no longer emit NUL: the three sessions in `terminal-check`
now require 90, 54 and 143 PTY input bytes, respectively.

`clipboard-check` runs two sessions on each boot profile. See
`build/syllable-clipboard-gates/<case>/` and its `boundaries/` directory.
The [transfer](evidence/syllable-work-20261227/clipboard-transfer.json)
round trip and [boundary](evidence/syllable-work-20261227/clipboard-boundaries.json)
cases compare 24 and 28 full scanouts. They check the AppServer sender
PIDs, selection cleanup, pasted byte counts, reverse two-row selection,
512 versus 513 bytes, a refused multiline paste and independent serial
Bash readback of the resulting 18- and 513-byte files in volatile Work.
