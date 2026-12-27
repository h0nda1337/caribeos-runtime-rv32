# CaribeOS Runtime for RV32IMACSU

[![Static checks](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/static-checks.yml/badge.svg?branch=main)](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/static-checks.yml?query=branch%3Amain)
[![Documentation checks](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/documentation-checks.yml/badge.svg?branch=main)](https://github.com/h0nda1337/caribeos-runtime-rv32/actions/workflows/documentation-checks.yml?query=branch%3Amain)

CaribeOS boots an experimental port of XNU 2050.48.11 on 32-bit RISC-V.
It runs GNU Bash 5.3.5 and Syllable Desktop on QEMU `virt` through XNU's
Linux compatibility layer. The desktop uses neither X11 nor Wayland.

**Development preview.** The desktop below runs on the [Syllable branch](https://github.com/h0nda1337/caribeos-runtime-rv32/tree/develop/syllable-native-v0.2).
The `main` branch preserves the Tranche 201 console build.

![Syllable Desktop on CaribeOS with a blue wallpaper, Bash in Terminal, two files in FileBrowser and one.txt open in AEdit](docs/screenshots/syllable-desktop-rv32.png)

*QEMU RV32IMACSU, OpenSBI, two harts, 256 MiB. Bash created `one.txt`;
AEdit saved the edited text to the Work folder shown in FileBrowser.*
[Boot walkthrough](https://github.com/h0nda1337/caribeos-runtime-rv32/blob/develop/syllable-native-v0.2/docs/SYLLABLE_GRAPHICAL.md) | [Syllable artwork credits](https://github.com/h0nda1337/caribeos-runtime-rv32/blob/develop/syllable-native-v0.2/THIRD_PARTY.md#desktop-preferences-and-local-artwork)

To run the preview, check out `develop/syllable-native-v0.2` in both
[XNU](https://github.com/h0nda1337/caribeos-xnu-rv32/tree/develop/syllable-native-v0.2) and
[the runtime](https://github.com/h0nda1337/caribeos-runtime-rv32/tree/develop/syllable-native-v0.2).
Follow the [graphical build and boot instructions](https://github.com/h0nda1337/caribeos-runtime-rv32/blob/develop/syllable-native-v0.2/docs/SYLLABLE_GRAPHICAL.md).
The preview is separate from the Tranche 201 release. Work files survive
logout, but closing the VM discards them.

CaribeOS is an independent experimental project. It is not affiliated with,
endorsed by, or supported by Apple Inc. It is not macOS, is not a complete
Darwin distribution, and is not production ready.

This repository contains CaribeBootX, the HFS+ image builder, userland
and QEMU runners. The [companion kernel](https://github.com/h0nda1337/caribeos-xnu-rv32/)
contains the XNU port and its Linux-compatible interfaces.

The badges above cover static and documentation checks on `main`, not
the graphical QEMU tests.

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
