# CaribeOS Runtime for RV32IMACSU

[![Static checks](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/static-checks.yml/badge.svg?branch=main)](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/static-checks.yml?query=branch%3Amain)
[![Documentation checks](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/documentation-checks.yml/badge.svg?branch=main)](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/documentation-checks.yml?query=branch%3Amain)

Experimental XNU-based RV32IMACSU operating system with Sv32, SMP, a Linux
personality, real processes, and interactive GNU Bash.

CaribeOS is an independent experimental project. It is not affiliated with,
endorsed by, or supported by Apple Inc. It is not macOS, is not a complete
Darwin distribution, and is not production ready.

This repository owns the runtime side of the port: CaribeBootX, HFS+ boot
integration, the RV32 userland/initrd, musl and Bash build recipes, QEMU launch
targets, serial assertions, and process/SMP gates. The companion XNU repository
owns the kernel implementation.

The badges above report the public static and documentation checks. They do not
represent a full image rebuild or the preserved long-form boot suites.

The separate `develop/graphics-v0.1` branch adds native virtio GPU/input and
an authentic Syllable AppServer decorator running in userspace. See
[graphics commands and boundaries](docs/GRAPHICS_V0_1.md). This is not yet a
complete Syllable Desktop; Wayland and X11 remain unavailable.

On matching `develop/syllable-native-v0.2` checkouts, [boot straight to
Syllable from HFS+](docs/SYLLABLE_GRAPHICAL.md) with
`.\testproject.ps1 -Mode graphical-check`, then
`.\testproject.ps1 -Mode graphical -Smp 2`. PID 1 starts the session;
Terminal owns the first Bash. No host shell command starts the desktop.

For a standalone [workstation with console handback](docs/SYLLABLE_GRAPHICAL.md#workstation),
run `.\testproject.ps1 -Mode workstation -Smp 2` after the check.
Quit from the Dock and type `caribe-session` at the guest console to
reopen Syllable without rebooting. Work files last until the VM stops.

[Drag a Work file from FileBrowser into AEdit](docs/SYLLABLE_DROP.md),
save with Ctrl+S and check it from Bash. Run
`.\testproject.ps1 -Mode drop-check` to test cancellation, unsaved
edits and a file changed by Bash while the mouse button is held.

For the separate console-launched profile, try
[Syllable Desktop Preferences](docs/SYLLABLE_PREFERENCES.md) with
`.\testproject.ps1 -Mode preferences-check`, then
`.\testproject.ps1 -Mode preferences -Smp 2`. Right-click empty
desktop space to change the background and click behavior. Alt+Tab
uses [Syllable WinSelect](docs/SYLLABLE_BACKBUFFERS.md). Settings and
Work files are temporary. The two wallpapers are local-build inputs only.

For [native Syllable workspaces](docs/SYLLABLE_SPACES.md), use matching
`develop/syllable-native-v0.2` checkouts. Run
`.\testproject.ps1 -Mode spaces-check` then
`.\testproject.ps1 -Mode spaces -Smp 2`. Switch desktops in the Dock,
edit in AEdit and inspect your file from Bash on another desktop.
The same session owns all 32 workspaces. **Work files live only in RAM.**

For [AEdit, FileBrowser and Bash sharing real guest files](docs/SYLLABLE_WORK.md),
use the matching `develop/syllable-native-v0.2` kernel and runtime. Build
with `.\testproject.ps1 -Mode writer-check`, then start
`.\testproject.ps1 -Mode writer -Smp 2`. Open AEdit from the Dock,
type a note, press Ctrl+S and choose a name. Open **Work** on the
desktop or run `cat Desktop/Work/note.txt` in Terminal. Right-click a
file in Work to rename it or confirm a deletion. **Work is RAM
only: quitting the VM loses these documents.** Neither HFS+ nor the
initrd is modified by the guest.

For the [Studio profile](docs/SYLLABLE_STUDIO.md), run
`.\testproject.ps1 -Mode studio -Smp 2` from this directory on the matching
development branch. Use the Syllable Dock to open FileBrowser, then
double-click `lib` and `caribe.note` to open the actual AEdit 2.3 alongside
Terminal. Edits are in memory only. Use Quit in the Dock to end the session.
`-Mode studio-check` rebuilds the providers and tests the three boot profiles.
In live sessions click the Syllable Dock clock to switch between UTC and
the date. Use `date -u` in Bash, `-Mode clock-check` for the kernel and
musl clock matrix, and `-Mode panel-check` for the clock and focus tests.

On `develop/syllable-native-v0.2`, the [native Dock session](docs/SYLLABLE_DOCK.md)
starts Syllable AppServer, Desktop and Dock in separate RV32 processes.
Run `.\testproject.ps1 -Mode dock` after building the matching XNU kernel
and runtime. Open FileBrowser from the Dock or the desktop and select
Quit in the Dock menu to end the session. Run `.\testproject.ps1 -Mode workspace-check`
to check two overlapping clients, dragging, input and teardown on all three
boot profiles. The [minimal Desktop profile](docs/SYLLABLE_DESKTOP.md)
remains available. Neither profile depends on X11 or Wayland.

For [interactive GNU Bash in the Syllable Terminal](docs/SYLLABLE_TERMINAL.md),
run `.\testproject.ps1 -Mode terminal -Smp 2` with the matching development
kernel. Type into the QEMU window. Use `exit` to close the shell, the Dock
menu to reopen it and Quit to end the desktop. `-Mode terminal-check`
rebuilds the graphical providers and exercises the desktop on three boots.
Try `tty`, `ls -F /usr` and `cat /usr/lib/caribe.note | wc -l` in the
window. `-Mode tools-check` tests the same tools with the serial Bash.

Run `.\testproject.ps1 -Mode local-check` for the [RV32 local IPC gates](docs/SYLLABLE_LOCAL.md).
They use separate XNU processes under Bash, not host sockets or the display server.
Use `-Mode shared-check` to compare a separate RV32 client's shared-memory
frame with the entire QEMU scanout, including the native area regressions.
Use `-Mode events-check` for the [RV32 descriptor wait gates](docs/SYLLABLE_LOCAL.md#descriptor-waits).
Use `-Mode work-check` for [volatile documents](docs/SYLLABLE_WORK.md),
including Bash redirection, simultaneous readers and atomic replacement.
Use `-Mode watch-check` for [directory events](docs/SYLLABLE_WORK.md#directory-notifications)
from the RV32 inotify interface, including overflow recovery and last close.

Run `.\testproject.ps1 -Mode pty-check` for the [XNU pseudoterminal gates](docs/SYLLABLE_PTY.md).
These launch an independent interactive GNU Bash in a separate controlling
session without taking over the serial shell.

`develop/syllable-native-v0.2` additionally verifies native IPC/shared areas,
genuine GNU C++ and Syllable String/Message data cores, counting semaphores,
and the [authentic FreeType RV32-musl dependency](docs/SYLLABLE_FONT_DEPENDENCY.md).
The [raw shared-task thread checkpoint](docs/SYLLABLE_NATIVE_THREADS.md) now
adds genuine CPU0 user threads, join/reaper, timer and same-task semaphore gates.
The optional [private futex backend](docs/SYLLABLE_PRIVATE_FUTEX.md) adds actual
scheduler WAIT/WAKE and cancellation gates without enabling pthread.
The original [Syllable Thread lifecycle](docs/SYLLABLE_NATIVE_THREAD_API.md)
now has a separate opt-in profile with native monotonic clock, worker sleep,
finite Locker timeouts and real cancellation/join. Its tests do not enable
worker allocation/stdio, GNU thread exceptions or a complete Looper.
The optional [original MessageQueue/native worker ports](docs/SYLLABLE_NATIVE_QUEUE.md)
profile adds the genuine intrusive queue, CPU0 typed-message contention and
actual port waits, finite deadlines, generation reuse and blocked cancellation.
That Queue profile still uses controller-only allocation; Looper is not replaced.
The separate [genuine musl worker heap](docs/SYLLABLE_NATIVE_HEAP.md) profile now
verifies concurrent mallocng, worker Message construction/decode/ReadPort and
protected allocator cancellation with real native VM and futex waits.
That heap profile alone does not enable worker-safe stdio, GNU thread
exceptions or full AppServer/Desktop; these dependency gates do not mark
the desktop complete.

The further experimental [original Looper](docs/SYLLABLE_NATIVE_LOOPER.md)
profile runs Handler/filter/timer dispatch with genuine native GNU exception
TLS. The separate [original Messenger delivery](docs/SYLLABLE_NATIVE_MESSENGER.md)
profile adds synchronous/asynchronous replies and an independent fork/exec
service using native XNU ports. They do not implement complete GNU threading,
Variant, Application/AppServer or the desktop and do not replace the stable
v0.15 default profile.

The additional opt-in [original Variant and typed Message values](docs/SYLLABLE_NATIVE_VARIANT.md)
profile supplies the data interface needed by original GUI controls, using
the real toolkit classes and native transport. It does not yet implement
Application/Window/View, the complete AppServer or Desktop/Dock/FileBrowser.

The [authentic client/server frontier](docs/SYLLABLE_CLIENT_SERVER_FRONTIER.md)
now compiles the complete six core client units and 24 of the original 27
server units. The real native relocatable client link is not an executable,
and the server audit remains incomplete rather than claiming a full GUI.

## Required Boot Chain

```text
OpenSBI (M-mode) -> CaribeBootX (S-mode) -> XNU-CaribeOS (S-mode)
```

```mermaid
flowchart LR
    A["OpenSBI<br/>M-mode"] --> B["CaribeBootX<br/>S-mode"]
    B --> C["HFS+ over virtio-blk"]
    C --> D["XNU-CaribeOS"]
    D --> E["Linux personality"]
    E --> F["musl and GNU Bash"]
```

The supported QEMU path is `-bios default -kernel build/caribe_rv32.elf`.
The obsolete direct-kernel `-bios build/caribe_rv32.bin` path is unsupported.

CaribeBootX receives the OpenSBI DTB, initializes UART, Sv32 identity mappings,
minimal traps/timer state, and virtio-blk. It reads HFS+, honors a
`kernel=/kernel.elf` setting in `com.apple.Boot.plist` when present, otherwise
uses `/kernel.elf`, and transfers control to XNU-CaribeOS.

## Current Status

| Status | Capability |
|---|---|
| Implemented | QEMU `virt` RV32 boot through OpenSBI and CaribeBootX, virtio-blk, HFS+ kernel loading, DTB handoff |
| Implemented | Sv32 XNU boot, two-hart kernel SMP, per-hart state, IPI/timer, remote TLB coherence, dual-CPU kernel scheduling |
| Implemented | Task/thread-backed process model, fork/exec/exit/wait, per-process pmap/FDs, signals, `rt_sigreturn`, pipes and pipelines |
| Implemented | Blocking UART TTY, selected job control, musl 1.2.5 and interactive GNU Bash 5.3.5 |
| Experimental | Userspace on CPU1, long process stress, IOKit probes, dynamic ELF support |
| Partial | Linux syscall compatibility, POSIX semantics, drivers, IOKit service matching, filesystem surface |
| Not implemented | Production security, writable general filesystem, networking, broad hardware support, macOS compatibility |

The Linux personality maps selected Linux-compatible syscalls onto XNU. It
does not contain a Linux kernel.

The `develop/caribesecurity-v0.1` branch adds optional SecureSBI (modified
OpenSBI v1.9), functional CaribeSSBI discovery, and Ed25519/SHA-256 CatKey
verification inside CaribeBootX. Stock OpenSBI remains supported. QEMU remains
ORANGE even after signature verification: there is no authenticated hardware
root, protected signing key, or trusted attestation. See
[CaribeSecurity v0.1](docs/CARIBE_SECURITY.md).

## Quick Verification

From this directory in PowerShell:

```powershell
.\testproject.ps1 -Mode up -Seconds 45
.\testproject.ps1 -Mode gates -Seconds 50
.\testproject.ps1 -Mode interactive -Seconds 120
.\testproject.ps1 -Mode console
.\testproject.ps1 -Mode process-stability -Seconds 300
.\testproject.ps1 -Mode process-stress -Seconds 300 -StressRounds 10000
```

`testproject.ps1` finds the sibling XNU tree, rebuilds the current kernel, runs
the selected QEMU boots, and performs semantic assertions over serial output.
`interactive` is the automated Bash gate. `console` rebuilds the same boot
chain and leaves GNU Bash attached to the current terminal; quit QEMU with
`Ctrl+A`, then `X`.
See [TESTING.md](TESTING.md).

## Preserved Tranche 201 Kernel

- File: `xnu-caribeos-rv32-full-stage0.elf`
- Size: 945,004 bytes
- SHA-256: `c63fe4bfbaeaf674a4092c1c579cfe472fc433d2e89b4f55307484ed820e595e`

Generated ELF, initrd, HFS+, DTB, logs, third-party source archives, and build
trees are intentionally excluded from normal Git. They are preserved in the
local raw snapshot or packaged as private release assets.

## Documentation

- [BUILDING.md](BUILDING.md)
- [RUNNING_QEMU.md](RUNNING_QEMU.md)
- [TESTING.md](TESTING.md)
- [RESTORE.md](RESTORE.md)
- [BOOTFLOW_HFSPLUS.md](BOOTFLOW_HFSPLUS.md)
- [docs/BOOT_CHAIN.md](docs/BOOT_CHAIN.md)
- [docs/DEVELOPER_PREVIEW.md](docs/DEVELOPER_PREVIEW.md)
- [docs/TRANCHE_201_RELEASE_NOTES.md](docs/TRANCHE_201_RELEASE_NOTES.md)
- [docs/TRANCHE_201_EVIDENCE.md](docs/TRANCHE_201_EVIDENCE.md)
- [ROADMAP.md](ROADMAP.md), [SUPPORT.md](SUPPORT.md), and [SECURITY.md](SECURITY.md)
- [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- [Contributors](CONTRIBUTORS.md): h0nda1337 and OpenAI Codex (AI coding contributor)
- [docs/DEVELOPMENT_WITH_CODEX.md](docs/DEVELOPMENT_WITH_CODEX.md) and [CITATION.cff](CITATION.cff)
- [docs/SOURCE_TREE.md](docs/SOURCE_TREE.md)
- [docs/CARIBE_SECURITY.md](docs/CARIBE_SECURITY.md)
- [docs/CATKEY_V1.md](docs/CATKEY_V1.md)
- [docs/CARIBE_HYPERVISOR.md](docs/CARIBE_HYPERVISOR.md)
- [docs/CATKEY_PORTAL_CONTRACT.md](docs/CATKEY_PORTAL_CONTRACT.md)

The companion kernel source is
[h0nda1337/caribeos-xnu-rv32](https://github.com/h0nda1337/caribeos-xnu-rv32).

## License Status

Original CaribeOS runtime code carrying the project SPDX header is licensed
under BSD-2-Clause; see [LICENSE](LICENSE) and the exact allowlist in
[docs/RUNTIME_LICENSE_SCOPE.json](docs/RUNTIME_LICENSE_SCOPE.json). This grant
does not relicense XNU, GNU Bash, musl, OpenSBI, QEMU, generated material, or
other external components. See
[docs/PUBLIC_LICENSE_REVIEW.md](docs/PUBLIC_LICENSE_REVIEW.md),
[NOTICE.md](NOTICE.md), and [THIRD_PARTY.md](THIRD_PARTY.md).

The public-preview Release distributes
`caribeos-tranche-201-corresponding-source.zip` beside the Developer Preview.
See the [Tranche 201 release notes](docs/TRANCHE_201_RELEASE_NOTES.md) for the
curated asset set, exact source tags, and verification procedure.

When reporting a problem, include the selected mode, kernel SHA-256, tool
versions, complete serial log, CPU count, and whether UP or SMP failed. Never
include credentials or proprietary SDK material.
