# First original AppServer process on CaribeOS

This opt-in profile runs the original Syllable main, AppServer::Run,
FontServer, TopLayer, InputNode and software cursor on the native XNU display
and command port. A separately executed RV32 client sends a typed request
with the original Messenger and receives a reply from AppServer::DispatchMessage.
The black screen with the initial cursor is expected: there is no Desktop,
Dock, FileBrowser or client Window on it yet. This is independent of the
legacy two-window decorator regression that runs *after* the server exits.

```powershell
.\testproject.ps1 -Mode session
.\testproject.ps1 -Mode session -Smp 2
.\scripts\test-syllable-raster.ps1 -Profile session -Smp 2 -Bios ../../securesbi/build/platform/generic/firmware/fw_dynamic.bin
python tools/collect-syllable-raster.py --profile session
```

On a prepared checkout the compiler verifies the pinned sources, links the
real executable, and separately links a client which has no server objects.
The runner creates a distinct initrd and updates only a temporary copy of the
HFS+ disk. Firmware, bootloader, XNU, default initrd and historical profiles
are unchanged. The server and client run on CPU 0 under GNU Bash.

## Tested paths

- Server startup opens the native framebuffer, creates the original screen and
  cursor, scans three Vera faces with FreeType and obtains two title glyphs
  with raster data and positive advances. The config selects the installed
  families. The built-in DefaultDecorator is selected; external plug-ins are
  unsupported and no actual decorated client window is claimed.
- The controller reads native QEMU input and feeds the original input queue in
  bounded batches while servicing its public port. The original key tables
  translate keyboard events to Syllable raw codes. The original keyboard
  handler processes Ctrl+Alt+Backspace, reloading the config once. A second
  Backspace after release does not reload. No keystroke tracer is installed.
- The host compares all 480,000 pixels between two actual QMP captures. The
  same cursor must move to (359,269) and the old pixels must be restored.
- An independent client discovers the port and verifies all four typed mouse
  settings. A registration request carrying an event port and PID is rejected
  with ENOTSUP: the existing wire format cannot authenticate the sender.
  SIGTERM closes the command port and Bash reaps the server with status zero.

The [three-boot record](evidence/syllable-server-session-20261128/verification.json)
includes linker inputs, UART excerpts, firmware cases and two captures per
case. Full logs remain in `build/graphics-tests/*-imacsu-session/`.

## Boundaries

This is a development image for a controlled QEMU guest, not a hardened
multi-user display service. The kernel does not yet deliver authoritative
per-message sender credentials; do not enable application workers on the
strength of an ID supplied by the client. The next gate is a genuine
Application registration with ownership checks, bounded worker dispatch,
rollback/reaping and a real client Window. Worker-side device descriptors
and presentation need separate validation. The physical keyboard path uses
the upstream built-in fallback layout when a separate keymap is unavailable.
Settings are volatile; power requests are not forwarded to firmware.

The separate [authenticated registration profile](SYLLABLE_PEER_REGISTRATION.md)
tests positive registration with a newer kernel. This historical session
profile continues to check the rejection on its original kernel.
