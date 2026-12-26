# Local IPC on XNU-CaribeOS RV32

Use the matching development branches, the usual RV32-musl build and the
self-image kernel. Run `.\testproject.ps1 -Mode local-check` in the runtime.
The test creates a private HFS+ disk and boots Bash through CaribeBootX.
It doesn't replace the installed disk or need a graphical session. Inspect
`build/syllable-local-gates/verification.json` and the per-case `serial.txt`.

- OpenSBI with two harts and no desktop options, then OpenSBI UP and SMP
  and SecureSBI SMP with the desktop options. Userspace stays on CPU 0.
- A musl program uses [socketpair](https://man7.org/linux/man-pages/man2/socketpair.2.html)
  to create connected, unnamed [AF_UNIX streams](https://man7.org/linux/man-pages/man7/unix.7.html).
  Eight pairs, two 8192-byte queues per pair and 16 iovecs per operation.
  Only the last reference to an open file description closes its side.
- Test partial writes, wrapping vectors, failed copies, nonblocking mode,
  select/poll, credentials at creation, SIGPIPE, half-close, and rollback
  with only one free descriptor. A forked task answers 64 round trips.
  A second task redirects stdout to the socket and execs a new ELF.
  Both original descriptors must close on exec.
- Check exact task IDs, CPU, exit codes, returned backing pages, descriptors,
  pipes, reference counts and reaping before accepting the guest output.
  The program compares pages while the shell waits, not between interactive
  prompts where Bash can resize its own heap.

## Descriptor transfer

A second ELF tests [sendmsg](https://man7.org/linux/man-pages/man2/sendmsg.2.html)
and [recvmsg](https://man7.org/linux/man-pages/man2/recvmsg.2.html) with SCM_RIGHTS.
A child opens a file after fork, sends two references, advances the shared
offset, closes it and exits before the receiver reads. Check renumbering,
MSG_CMSG_CLOEXEC, peeking, stream barriers, partial receives, MSG_CTRUNC,
control copy faults, and EOF on pipes held by discarded or unread messages.

Up to eight rights per record and eight records per receive queue. One or
more payload bytes are required for delivery. Only ordinary initrd files,
null, pipes and eventfds are transferable here. No sockets (no descriptor
cycles), native endpoints, devices or process pseudo-files. This is a
bounded subset, not general Linux socket compatibility.

This supplies a Linux ABI on XNU. It does not replace the native Syllable
AppServer ports, install a Linux kernel or run a Wayland or X11 server.
There are no named listeners, network sockets or datagrams in this gate.
