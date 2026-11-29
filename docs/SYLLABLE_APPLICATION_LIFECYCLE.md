# Original Application and native Looper

The `app` profile links and runs the original Syllable client
`os::Application`, not merely a program speaking its registration protocol.
It uses the [authenticated server](SYLLABLE_PEER_REGISTRATION.md) on XNU,
the original Looper, Messenger, Message, Locale, and the original View
palette setter. No window, Desktop, Dock, FileBrowser, X11, or Wayland is
in this path. A subclass supplies three test callbacks, not a replacement
for the Application main loop.

```powershell
.\testproject.ps1 -Mode app
.\testproject.ps1 -Mode app -Smp 2
.\scripts\test-syllable-raster.ps1 -Profile app -Smp 2 -Bios ../../securesbi/build/platform/generic/firmware/fw_dynamic.bin
python tools/collect-syllable-raster.py --profile app
```

1. Before AppServer starts, constructing an Application must throw for the
   absent service and leave the singleton unset. No assertion or invented
   command port is used. Constructor-owned state and the reply port are
   released on failure; the base Looper owns its event port.
2. The host starts the actual server from Bash and runs the two independent
   registration/teardown cases from the peer gate. QMP presses left Shift.
3. A third process registers its genuine Looper event port. Its constructor
   checks the returned command channel and every palette entry before
   publishing the singleton. It reads Spanish and English preferences from
   a read-only Settings-v1 fixture via the native fd backend and decodes
   them with the original bounded Message implementation. Original Locale
   normalizes `LANG=es_MX` to `es`. This does not implement writable
   Settings, full catalog lookup, or a general FSNode port.
4. `Application::Run()` runs on the calling thread. `Started()` posts a
   typed message to the application. Its handler validates the payload
   and obtains a **nonzero** left-Shift value through the authentic
   Application method and SrvApplication worker, over a bounded per-call
   reply port. A zero-on-error fallback cannot satisfy this test.
5. `M_QUIT` invokes `OkToQuit()`. The original loop unwinds and deletes
   the application. The probe checks the thread ID, three callback counts
   and cleared singleton; the host checks that AppServer joins the worker
   belonging to that PID and releases Shift before the keyboard regression.

The [three-boot evidence](evidence/syllable-server-app-20261129/verification.json)
includes linker inputs, guest PIDs, input receipts, Bash reaping and six
QMP frames. The visible cursor belongs to the original AppServer. It is
not a screenshot of a client window. The next visible milestone is a
reviewed Window/View creation and paint path with per-application object
handles, event delivery and damage presentation.

## Separate Window link gate

`python scripts/audit-syllable-server-compile.py --window-client` links
an RV32 executable that constructs an original Window, adds an original
View and calls Show. Original Menu, ScrollBar, standard bitmaps and the
client-side Desktop screen-information class close the linker dependencies.
That utility class is **not** the Syllable Desktop shell. The [link
receipt](evidence/syllable-window-link-20261129/link-receipt.json) has
the upstream source IDs, object hashes, required symbols and ELF digest.
The build writes into a separate frontier directory. The executable is
deliberately absent from every initrd and is not counted as a visible window.

The next [View and font metrics gate](SYLLABLE_NATIVE_VIEW_FONT.md)
now runs the original unattached View against AppServer in a separate process.
