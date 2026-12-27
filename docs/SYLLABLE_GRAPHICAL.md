# Direct Syllable boot on XNU RV32

Use matching `develop/syllable-native-v0.2` checkouts and the build prerequisites
in [Desktop Preferences](SYLLABLE_PREFERENCES.md). XNU must include the 16-slot
desktop image pool. Run from the runtime directory:

```powershell
.\testproject.ps1 -Mode graphical-check
.\testproject.ps1 -Mode graphical -Smp 2
```

The first command rebuilds the Syllable providers and tests OpenSBI with one
and two harts and SecureSBI with two. The second opens an SDL display using
OpenSBI and the host RTC. Click in Terminal to use the RV32 Bash shell.
Desktop, Dock, Preferences, FileBrowser, Terminal and AEdit run in the guest,
using the Syllable AppServer on XNU. Neither X11 nor Wayland is required.
The Dock's Quit action ends the desktop. The runner verifies the console
handback and exits Bash. Work files and GUI settings last only for this boot.

## Run without the runner

Each successful check records `localImage` and `diskSha256` per run in
`build/syllable-graphical-gates/verification.json`. These 64 MiB local-only
images include the kernel, initrd and CBX flags. Do not distribute them.
To keep using the serial console after leaving the desktop:

```powershell
$r = Get-Content -Raw build/syllable-graphical-gates/verification.json | ConvertFrom-Json
if ($r.result -ne 'PASS') { throw 'Run graphical-check first' }
$case = $r.runs | Where-Object case -eq 'opensbi-smp2'
$disk = Join-Path build $case.localImage
if ((Get-FileHash $disk).Hash -ne $case.diskSha256) { throw 'Disk mismatch' }
if ((Get-FileHash build/caribe_rv32.elf).Hash -ne $r.boot) { throw 'CBX mismatch' }
qemu-system-riscv32 -M virt -cpu rv32,f=false,d=false,h=false,zfa=false `
  -m 256 -smp 2 -bios default -kernel build/caribe_rv32.elf `
  -display sdl -monitor none -serial stdio -no-reboot -snapshot `
  -drive "if=none,file=$disk,format=raw,id=vd0" -device virtio-blk-device,drive=vd0 `
  -device virtio-gpu-device -device virtio-keyboard-device -device virtio-tablet-device
```

Do not add `-append` or pass CaribeBootX as firmware. OpenSBI starts
CaribeBootX in S-mode. CBX reads `/com.apple.Boot.plist`, `/kernel.elf` and
`/initrd.img` on HFS+ via virtio-blk. The test checks the exact flag string,
the XNU boot report, the SHA-256 of both data forks and the unchanged volume.

## PID 1 and recovery

Only `initrd-graphical.img` builds PID 1 with `CARIBE_GRAPHICAL_INIT`. Its
`/etc/caribe/session.conf` comes from the two LF-terminated lines in
[`graphical.conf`](../userland/stage1/etc/caribe/graphical.conf).
The first selects Syllable. The second selects `startup=desktop` or
`startup=console`. Other content is invalid; the file is never evaluated as
a script. This is an image choice, not a writable preferences service.

PID 1 creates a foreground group for PID 2, which executes `caribe-session`
and then `SyllableSession` in place. Bash is first started by Terminal, with
a separate PTY. PID 1 waits for the session, reclaims the foreground group
and starts a new interactive console shell. The unchanged console image
still goes straight to Bash. There is no crash-restart loop or login manager.

The matrix sends no UART input before PID 1 has reclaimed the console. It
checks the live Dock clock, six exact RGB scanouts, keyboard delivery, Bash
version, `uname`, `tty`, process ancestry, window ownership and memory return.
The Linux ABI reports Linux to guest tools; it is not a Linux kernel.
Each configuration also boots one isolated recovery image: console selected,
duplicate startup directive or missing DesktopPrefs. These must not start
the AppServer. Inspect the run's `serial.txt`, PNG files and `recovery/` logs.

The `work/` case starts the **same disk** a second time. With no UART input
before logout, the guest creates two files from the PTY, drags them from
FileBrowser to AEdit and reads back the saved edits using an external
`cat` launched by Bash. The new console shell independently checks both
files after PID 1 reclaims the TTY. The gate checks 21 additional exact
[RGB states](evidence/syllable-work-20261227/graphical-work.json), the
parent of `cat`, the console PID, zero open Work handles and the release
of all 629 private window pages. See [drag and drop](SYLLABLE_DROP.md).
