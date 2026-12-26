# Native RV32 pseudoterminal

On the matching XNU self-image build, run `.\testproject.ps1 -Mode pty-check`.
It builds the musl probe, uses a private HFS+ copy and boots the CBX ELF via
OpenSBI UP, OpenSBI SMP2 and SecureSBI SMP2. Another SMP2 boot omits
`native-pty`: both paths must be absent for reads and retain the read-only
image's ordinary write denial. The probe also checks the opt-in `/dev/pts`
directory, the type and inode of each device and relative lookup via
`../pts/./0`. No host PTY supplies the shell.

Eight cycles per enabled boot open and close a fresh locked pair, exercise
canonical editing/EOF, raw mode, echo, 8192-byte backpressure, dup, vector
I/O, hangup, and finite poll and VMIN/VTIME reads. Separate child sessions
check that changing between canonical and noncanonical mode preserves
pending input, including a 2048-byte ring boundary. Only explicit flush
discards pending bytes. Foreground process groups
exercise SIGWINCH, foreground interrupt and SIGHUP while blocked. A real
interactive `/bin/bash` must have its own SID/PGID, return its version and
the result of an arithmetic expansion over the slave, and exit with 7.
The original UART Bash must still exit normally and be reaped by PID 1.
The runner rejects repeated shell PIDs or PTY prompt/output on serial.

See [verification](evidence/syllable-dock-20261226/pty-verification.json).
Full UART logs are local in `build/syllable-pty-gates/<case>/serial.txt`.
This is one opt-in XNU pair, not a full devpts filesystem. The controller
owns the descriptors. Raw Window workers have no new Linux FD permissions.
Only the slave line discipline is shared with UART code, not its state.
This gate checks the transport, not graphical terminal rendering.
