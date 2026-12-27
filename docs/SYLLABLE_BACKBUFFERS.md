# Private AppServer rasters on XNU RV32

Use the matching XNU and runtime development branches. Run
`./testproject.ps1 -Mode buffer-check` before testing the graphical path.
The headless check runs four rounds each on OpenSBI UP, OpenSBI SMP2 and
SecureSBI SMP2, plus OpenSBI SMP2 with the desktop profile disabled. It
does not need a window system on the host.

## Contract

* The native desktop and surface gates must both be enabled. The server
  supplies a live application request channel, not a PID provided by a
  client. XNU verifies the channel and its endpoints before allocating.
* Each allocation is a private read/write mapping, not a shared bitmap.
  Even the peer at the other end of the channel cannot clone or delete it.
  Public bitmap capacity and statistics are independent.
* There are eight slots of up to 512 4-KiB pages each. The limit is not
  a permanent 16-MiB reservation. XNU obtains backing pages on demand
  from the Mach VM page pool and removes mappings before recycling pages.
  Closing a view or exiting the owning process releases its backing.
* The existing area request size is unchanged. For the new stats operation,
  `id` and `source` report the slot and per-slot page limits. Allocation
  and free counters count pages, not views, and are cumulative per boot.

## What the check proves

The guest starts a server process and uses real native message ports.
It checks a shared surface round trip alongside private access denials,
invalid requests, slot exhaustion, a full-size mapping, stale handles and
zero-filled reuse. The server deliberately exits with status 23 while
still owning a full-size raster. The parent waits, checks the public
pool against its baseline and requires 1,032 private pages allocated,
1,032 released and zero still live for each enabled round. The host
also verifies process, pipe, descriptor and page accounting around the
guest command. The negative control must report the operation unavailable.

This test is about VM ownership, not frame presentation, accelerated
rendering, or the completeness of Syllable Desktop.
