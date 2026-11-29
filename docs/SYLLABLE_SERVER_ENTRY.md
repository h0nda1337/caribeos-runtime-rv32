# Original AppServer executable link

The native entry profile compiles the original server main and AppServer::Run,
the other 25 non-VESA server units, the native framebuffer, and the original
GUI Region and ShortcutKey implementations. It invokes the final executable
linker with the checked six-unit client foundation, native Syllable archives,
FreeType, musl and the RV32 C++ runtime. No test main, ignored unresolved
symbols or synthetic platform providers are used for this link.

In the prepared checkout run:

```powershell
python scripts/audit-syllable-server-compile.py --link-server
```

This command currently **exits nonzero**. The [link receipt](evidence/syllable-server-entry-20261128/entry-summary.json)
records the 26 compiled original units, source/patch/object hashes and four
outstanding symbols: load_library, get_symbol_address, unload_library and
apm_poweroff. The generated full linker transcript is under
`build/syllable-server-entry/appserver-link.txt`. The x86 VESA BIOS unit is
audited but is not an input to the RV32 executable. The first attempt without
Region and ShortcutKey lacked 29 distinct symbols. The remaining four are
link dependencies, not a count of remaining runtime requirements.

## Entry contracts

The native request loop receives the actual byte count from the XNU port,
checks it when decoding both typed dispatch paths and verifies that envelope
and message codes agree. It checks publication errors and rejects incomplete
app registration fields. Raw clipboard writes are limited to one complete
native message until fragmented transactions can be staged. User messages
cannot stand in for a kernel death notification or font directory watcher.
The original FontServer startup scan is retained; the boot tree is read-only.

These are compiled paths, not guest runtime evidence. Before exposing client
registration, verify sender/port ownership and reply failure handling. The
static image still needs native input delivery into InputNode and an explicit
decorator selection policy. Privileged shutdown must not use the Syllable
power API or bind a no-argument reboot call to a different libc ABI. There
is no AppServer ELF installed or running by this test. The [separate display
gate](SYLLABLE_NATIVE_DISPLAY.md) remains the last verified guest path.

The subsequent [native session](SYLLABLE_NATIVE_SESSION.md) closes this link
frontier in a separate profile and tests the resulting executable in QEMU.
