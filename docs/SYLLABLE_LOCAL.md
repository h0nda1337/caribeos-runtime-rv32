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
null, pipes, eventfds and memfds are transferable here. No sockets (no descriptor
cycles), native endpoints, devices or process pseudo-files. This is a
bounded subset, not general Linux socket compatibility.

## Shared graphics buffers

Run `.\testproject.ps1 -Mode shared-check` for the same four profiles.
The producer creates a 1,920,000-byte [memfd](https://man7.org/linux/man-pages/man2/memfd_create.2.html)
**after** fork and passes it through a socket to a new ELF. The processes
alternate 128 writes in the same pages. Only after the producer confirms
the last reply does the peer overwrite the data with its 800x600 XRGB
pattern. The peer execs again. That drops its view and CLOEXEC descriptor;
the producer can still present the buffer on virtio-gpu. Two successive
full-screen RGB hashes must agree with a host calculation using the peer PID.
See `build/syllable-shared-gates/verification.json`, per-case UART logs and PNGs.

- The original native-area gates A-E and their independent scanout also run
  on the base profile. Their intentional failed fork at table exhaustion is
  required exactly once. The public Syllable area ABI is unchanged.
- Checks include file I/O, sparse growth, shrink and re-expansion, seals,
  offset maps, partial unmap, inherited views, collision-free reuse and
  pool exhaustion. `/proc/caribe/resources` counts memfd objects, mappings
  and pages. All three must return to zero.
- The shared area pool is 1024 pages; one file is limited to 512 pages.
  Only non-fixed MAP_SHARED read or read/write mappings are accepted.
  RV32 [mmap2](https://man7.org/linux/man-pages/man2/mmap2.2.html) file
  offsets are page indices. No executable mappings, remap or protection
  changes. Unmapping may split one view, not span unrelated views.
- These files support CLOEXEC and the [seals](https://man7.org/linux/man-pages/man2/F_ADD_SEALS.2const.html)
  SEAL, SHRINK, GROW, WRITE and FUTURE_WRITE. Shrinking a mapped file
  returns EBUSY instead of invalidating mappings with SIGBUS. Proc links
  identify the file, not an alternative access path. No disk writes.

This supplies a Linux ABI on XNU. It does not replace the native Syllable
AppServer ports, install a Linux kernel or run a Wayland or X11 server.
There are no named listeners, network sockets or datagrams in this gate.
