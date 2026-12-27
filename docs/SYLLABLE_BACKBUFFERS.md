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

## Window composition

`./testproject.ps1 -Mode compose-check` rebuilds from the pinned sources
and checks two sessions per firmware profile. Use
`./testproject.ps1 -Mode compose -Smp 2` for a visible interactive session.
Use the Dock menu to quit. Work is still volatile. The normal `spaces`
profile keeps drawing directly. An older kernel can run that profile;
Compose requires private area support and checks for an idle pool before
launching any clients.

* The supervisor sets up the same Desktop, Dock, Terminal and Work
  applications. With `CARIBE_COMPOSE=1`, AppServer's actual TopLayer
  keeps RGB32 rasters for ordinary decorated windows, not the Dock,
  background or popups. Syllable's WinSelect draws the selected contents
  from those rasters, including covered and minimized windows.
* Hold left Alt and tap Tab to select, Shift+Tab to reverse. Release Alt
  to commit. Escape or a mouse click cancels without selecting or
  restoring anything. Alt+F1 and Alt+F2 switch desktops. A captured
  pointer or modal popup takes precedence over window switching.
* The first session compares 28 RGB scanouts, verifies the complete focus
  sequence, task updates, PTY byte count and shell lifetime, and requires
  629 private pages returned. The second replays the 31 direct-mode
  geometry references including redraw, maximum size, bounded resize,
  PTY sizes, save, rename and readback. The verifier pairs each actual
  frame acknowledgment with the corresponding replacement raster; input
  motion coalescing may change the number of intermediate allocations.
* AppServer can fall back to direct painting under allocation pressure.
  The gate rejects a fallback, a rejected render request or a nonzero
  pool balance. This is software compositing, not a GPU driver. It adds
  neither a Wayland compositor nor an X11 server. The session remains
  limited to the fixed 800x600 virtual display and the existing apps.
