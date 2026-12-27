# CaribeOS Runtime for RV32IMACSU

[![Static checks](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/static-checks.yml/badge.svg?branch=main)](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/static-checks.yml?query=branch%3Amain)
[![Documentation checks](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/documentation-checks.yml/badge.svg?branch=main)](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/documentation-checks.yml?query=branch%3Amain)

CaribeOS boots an experimental port of XNU 2050.48.11 on 32-bit RISC-V.
It runs GNU Bash 5.3.5 and Syllable Desktop on QEMU `virt` through XNU's
Linux compatibility layer. The desktop uses neither X11 nor Wayland.

![Syllable Desktop on CaribeOS with a blue wallpaper, Bash in Terminal, two files in FileBrowser and one.txt open in AEdit](docs/screenshots/syllable-desktop-rv32.png)

*QEMU RV32IMACSU, OpenSBI, two harts, 256 MiB. Bash created `one.txt`;
AEdit saved the edited text to the Work folder shown in FileBrowser.*
[Boot walkthrough](docs/SYLLABLE_GRAPHICAL.md) | [Syllable artwork credits](https://github.com/h0nda1337/caribeos-runtime-rv32/blob/develop/syllable-native-v0.2/THIRD_PARTY.md#desktop-preferences-and-local-artwork)

## Run the Desktop

Use [the matching XNU branch](https://github.com/h0nda1337/caribeos-xnu-rv32/tree/develop/syllable-native-v0.2)
and the [RV32 build prerequisites](docs/SYLLABLE_PREFERENCES.md). Build
the graphical kernel in the XNU checkout with
`.\tools\riscv32-link-full-stage0.ps1 -Variant self-image`. With both
firmware builds available, run from the runtime checkout:

```powershell
.\testproject.ps1 -Mode graphical-check
.\testproject.ps1 -Mode workstation -Smp 2
```

The first command builds the guest desktop and checks OpenSBI on one and
two harts and SecureSBI on two. The second boots the verified HFS+ disk
directly into Syllable. Add `-SecureSBI` to the second command to use
the modified firmware. Stock OpenSBI is the default.

In Terminal, run `cd Desktop/Work` and `echo Alpha >one.txt`. Open **Work**
on the desktop, launch AEdit from the Dock and drag the file into its text
area. Save with Ctrl+S, then run `cat one.txt` in Terminal.

**Work is a RAM filesystem.** Quit from the Dock and type `caribe-session`
at the guest console to return to the same files. Closing QEMU discards
them. Type the command manually if Windows drops characters during a fast
paste. Use `-Mode graphical -Smp 2` instead for automatic shutdown after logout.

CaribeOS is an independent experimental project. It is not affiliated with,
endorsed by, or supported by Apple Inc. It is not macOS, is not a complete
Darwin distribution, and is not production ready.

This repository contains CaribeBootX, the HFS+ image builder, userland
and QEMU runners. The [companion kernel](https://github.com/h0nda1337/caribeos-xnu-rv32/tree/develop/syllable-native-v0.2)
contains the XNU port and its Linux-compatible interfaces.

The badges above cover static and documentation checks on `main`, not
the graphical QEMU tests.

## Desktop Checks

Run `.\testproject.ps1 -Mode <mode>` from the runtime checkout. The
desktop uses the original Syllable AppServer and GUI code with RV32
adaptations. This is a working subset, not a complete Syllable port.

| Mode | What it checks |
| --- | --- |
| [workstation-check](docs/SYLLABLE_GRAPHICAL.md#workstation) | Three sessions per boot, fresh AppServer ports, file readback and resource recovery |
| [drop-check](docs/SYLLABLE_DROP.md) | FileBrowser to AEdit drag and drop, including an intervening Bash write |
| [writer-check](docs/SYLLABLE_WORK.md) | Save, rename, delete, conflict detection and unsaved edits during logout |
| [preferences-check](docs/SYLLABLE_PREFERENCES.md) | Wallpaper, click behavior and the Desktop Preferences panel |
| [spaces-check](docs/SYLLABLE_SPACES.md) | Virtual desktops, focus and window restoration |
| [compose-check](docs/SYLLABLE_BACKBUFFERS.md) | Window buffers, resizing and Alt+Tab previews |
| [terminal-check](docs/SYLLABLE_TERMINAL.md) | PTY input, shell commands and client shutdown |

Run `graphical-check` before `workstation-check`. The automated boot checks
cover OpenSBI with one and two harts and SecureSBI with two. The
[graphical boot guide](docs/SYLLABLE_GRAPHICAL.md) describes the disk,
PID 1 recovery and local verification files.

<details>
<summary>Earlier profiles and subsystem tests</summary>

These are focused tests, not requirements to run one by one before booting.
The [graphics checkpoint](docs/GRAPHICS_V0_1.md) exercised a decorator.
The [Desktop](docs/SYLLABLE_DESKTOP.md), [Dock](docs/SYLLABLE_DOCK.md)
and [Studio](docs/SYLLABLE_STUDIO.md) profiles cover later integration.

- [IPC and descriptor waits](docs/SYLLABLE_LOCAL.md): `local-check`, `shared-check`, `events-check`.
- [Work and directory events](docs/SYLLABLE_WORK.md): `work-check`, `watch-check`.
- [Pseudoterminals](docs/SYLLABLE_PTY.md): `pty-check`, `tools-check`.
- [Thread lifecycle](docs/SYLLABLE_NATIVE_THREAD_API.md), [raw threads](docs/SYLLABLE_NATIVE_THREADS.md), [futexes](docs/SYLLABLE_PRIVATE_FUTEX.md) and [worker heap](docs/SYLLABLE_NATIVE_HEAP.md).
- [FreeType](docs/SYLLABLE_FONT_DEPENDENCY.md), [MessageQueue](docs/SYLLABLE_NATIVE_QUEUE.md), [Looper](docs/SYLLABLE_NATIVE_LOOPER.md), [Messenger](docs/SYLLABLE_NATIVE_MESSENGER.md) and [Variant](docs/SYLLABLE_NATIVE_VARIANT.md).
- [Early client/server compilation audit](docs/SYLLABLE_CLIENT_SERVER_FRONTIER.md).

</details>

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
    E --> F["PID 1"]
    F --> G["Syllable Desktop"]
    G --> H["Terminal / GNU Bash"]
    F --> I["Console / GNU Bash"]
```

The supported QEMU path is `-bios default -kernel build/caribe_rv32.elf`.
The obsolete direct-kernel `-bios build/caribe_rv32.bin` path is unsupported.

CaribeBootX receives the OpenSBI DTB, initializes UART, Sv32 identity mappings,
minimal traps/timer state, and virtio-blk. It reads HFS+, honors a
`kernel=/kernel.elf` setting in `com.apple.Boot.plist` when present, otherwise
uses `/kernel.elf`, and transfers control to XNU-CaribeOS.

## Kernel and Console Status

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
