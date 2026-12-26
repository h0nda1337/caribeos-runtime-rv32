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

## Descriptor waits

Run `./testproject.ps1 -Mode events-check` with the matching XNU branch.
The four private-disk profiles each run four rounds of `/tests/events`.
Look in `build/syllable-events-gates` for per-boot serial output, hashes,
child PIDs and resource deltas. The probe uses the target musl headers.
It checks 128 counter exchanges per round, EOF, descriptor reuse, timed
waits, and actual SIGUSR1 frames and returns during masked waits.

- [eventfd](https://man7.org/linux/man-pages/man2/eventfd.2.html):
  64-bit counters, semaphore reads, blocking, nonblocking, and overflow.
- [timerfd](https://man7.org/linux/man-pages/man2/timerfd_create.2.html):
  relative and absolute one-shot and periodic deadlines. MONOTONIC and
  BOOTTIME share the RV32 uptime clock; REALTIME uses the guest epoch.
  No suspend, alarm clocks, clock adjustment or CANCEL_ON_SET.
- [epoll](https://man7.org/linux/man-pages/man7/epoll.7.html): 16 sets of
  32 registrations each, level triggered with optional ONESHOT and MOD
  rearming. Keys combine descriptor number and open file description.
  Target layout: 16 bytes per event, 64-bit payload at offset 8, not the
  packed x86-64 layout. Polling a set does not consume its events.
  Supported sources are counters, timers, local streams, PTYs and pipes.
  No nested sets, edge-triggered, exclusive or wake-lock registrations.
- The poll family, including epoll_pwait2, sleeps on XNU wait channels.
  Timer deadlines and the caller's own timeout are evaluated separately.
  Mixed waits involving unrelated channels may need a 10 ms rescan.
  The test covers the temporary signal mask, not nested signal delivery.

These APIs support independent RV32 event loops. They are not a dependency
on libwayland or an X server, nor evidence of a complete protocol port.
