# Native Syllable application registration

The opt-in `peer` image runs the original Syllable AppServer and one real
`SrvApplication` per registered client. Its command loop runs on a native
XNU thread in the server process, distinct from both the controller and the
client. This gate exercises the original client Messenger/Message and server
registration protocol; the client does **not** instantiate `os::Application`
or open a window. No Wayland, X11 or host GUI service participates.

## Run on a prepared development checkout

```powershell
.\testproject.ps1 -Mode peer
.\testproject.ps1 -Mode peer -Smp 2
.\scripts\test-syllable-raster.ps1 -Profile peer -Smp 2 -Bios ../../securesbi/build/platform/generic/firmware/fw_dynamic.bin
python tools/collect-syllable-raster.py --profile peer
```

The runner rebuilds native_ipc.o and links a separate ipc-peer kernel ELF.
It builds a private initrd and verifies both files inside a temporary HFS+
disk before booting. The canonical disk, existing stage0 ELF and earlier
[session profile](SYLLABLE_NATIVE_SESSION.md) are not overwritten. Firmware
hands control to CaribeBootX, not directly to XNU. Userspace stays on CPU 0.

## What the gate requires

1. A separate process locates the published server and reads typed settings.
   XNU stamps the sender PID and validates the generation and ownership of
   the attached event/reply ports. The client also tests a deleted and
   re-created endpoint, short receive followed by retry, and old-style send.
2. The server rejects an inconsistent process ID and a duplicate registration.
   A valid request gets the real command port, all original palette entries
   and both tint factors. Only a successfully dequeued event attachment can
   authorize a channel. Only its owner or bound peer can send to it.
3. The worker handles a fixed-size keyboard qualifier query, validating the
   reply endpoint before dispatch. The client verifies the returned value,
   message length and server PID on its restricted reply port.
4. One client sends M_QUIT and waits for channel removal. A second exits
   without unregistering. XNU revokes the channel when its lifetime port
   disappears; the controller joins the original worker before destroying
   its SrvApplication. Both exits and both joins are independently required.
5. The ensuing keyboard, pixel-by-pixel pointer movement, server shutdown,
   graphics regressions and final Bash exit must still pass.

The [three-boot record](evidence/syllable-server-peer-20261129/verification.json)
binds the firmware cases to kernel, server, client and initrd digests, UART
excerpts and two QMP captures per case. Full UART logs are under
`build/graphics-tests/*-imacsu-peer/serial.txt`.

## Remaining boundary

Unreviewed legacy requests, particularly pointer-bearing window operations,
are not enabled. The screen still shows the original server cursor, not a
Desktop. The next client gate needs original Application lifetime and error
handling, followed by authenticated Font and Window/View transactions.
The old private-port ABI is not retroactively a capability system; these
sender restrictions apply to the new bound command and reply ports.

The later [Application lifecycle gate](SYLLABLE_APPLICATION_LIFECYCLE.md)
exercises the original client class on those same channels.
