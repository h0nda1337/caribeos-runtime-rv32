# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
param([ValidateSet(1,2)][int]$Smp = 1, [string]$Bios = 'default', [string]$PythonPath = '',
      [ValidateSet('raster','display','session','peer','app','type','window','widget','label')][string]$Profile = 'raster', [switch]$Live, [int]$LiveSeconds=0)
$ErrorActionPreference = 'Stop'
if (($Live -and $Profile -ne 'label') -or $LiveSeconds -lt 0 -or ($LiveSeconds -and -not $Live)) {
    throw 'Only the label profile supports a live About session.'
}
$root = Split-Path -Parent $PSScriptRoot
$ws = Split-Path -Parent (Split-Path -Parent $root)
$env:PATH = "$ws\msys64\ucrt64\bin;$ws\msys64\usr\bin;$env:PATH"
$env:TEMP = $env:TMP = $env:TMPDIR = Join-Path $ws 'tmp'
if (-not $PythonPath) {
    $PythonPath = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    if (-not (Test-Path -LiteralPath $PythonPath)) { $PythonPath = (Get-Command python).Source }
}
$kernel = Join-Path $ws 'xnu-2050.48.11\BUILD\obj\RELEASE_RISCV32\osfmk\RELEASE\xnu-caribeos-rv32-full-stage0.elf'
$disk = Join-Path $root ("build\raster-" + [guid]::NewGuid().ToString('N') + '.img')
$lock = New-Object Threading.Mutex($false, 'Local\CaribeOS-HFS-Graphics')
$owned = $false
Push-Location $root
try {
    try { $owned = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $owned = $true }
    if (-not $owned) { throw 'Another graphics test is active.' }
    if ($Profile -in @('peer','app','type','window','widget','label')) {
        $tools = Join-Path $ws 'xnu-2050.48.11/tools'
        & powershell -NoProfile -File "$tools/riscv32-make-osfmk.ps1" -ForceRiscv32Sources native_ipc -Target native_ipc.o
        if ($LASTEXITCODE) { throw 'Peer IPC kernel build failed.' }
        & powershell -NoProfile -File "$tools/riscv32-link-full-stage0.ps1" -Variant ipc-peer -SkipObjectRefresh
        if ($LASTEXITCODE) { throw 'Peer IPC kernel link failed.' }
        $kernel = Join-Path (Split-Path -Parent $kernel) 'xnu-caribeos-rv32-ipc-peer.elf'
    }
    $compilerMode = if ($Profile -eq 'label') { '--label-session' } elseif ($Profile -eq 'widget') { '--widget-session' } elseif ($Profile -eq 'window') { '--window-session' } elseif ($Profile -eq 'type') { '--type-session' } elseif ($Profile -eq 'app') { '--application-session' } elseif ($Profile -eq 'peer') { '--peer-session' } elseif ($Profile -eq 'session') { '--native-session' } else { "--check-$Profile" }
    & $PythonPath scripts/audit-syllable-server-compile.py $compilerMode
    if ($LASTEXITCODE) { throw 'RV32 raster compiler gate failed.' }
    & make "build/initrd-$Profile.img" "PYTHON=$($PythonPath.Replace('\','/'))"
    if ($LASTEXITCODE) { throw 'Isolated raster initrd build failed.' }
    # Refuse a concurrent writer. Only the private copy is ever mounted for editing.
    $source = [IO.File]::Open((Join-Path $root 'hfsplus.img'), 'Open', 'Read', 'Read')
    try {
        $dest = [IO.File]::Open($disk, 'CreateNew', 'Write', 'None')
        try { $source.CopyTo($dest) } finally { $dest.Dispose() }
    } finally { $source.Dispose() }
    & $PythonPath scripts/update-hfs-kernel.py $disk $kernel --allow-grow
    if ($LASTEXITCODE) { throw 'Could not install XNU in the private HFS image.' }
    & $PythonPath scripts/update-hfs-kernel.py $disk "build/initrd-$Profile.img" --path /initrd.img --allow-grow
    if ($LASTEXITCODE) { throw 'Could not install initrd in the private HFS image.' }
    $displayArgs = if ($Live) { @('--live','--live-seconds',"$LiveSeconds") } else { @() }
    & $PythonPath scripts/test-graphics.py --smp $Smp --bios $Bios --cpu 'rv32,f=false,d=false,h=false,zfa=false' "--$Profile-disk" $disk @displayArgs
    if ($LASTEXITCODE) { throw 'Raster guest/scanout or graphics regression gate failed.' }
} finally {
    if (Test-Path -LiteralPath $disk) { Remove-Item -LiteralPath $disk }
    if ($owned) { $lock.ReleaseMutex() }
    $lock.Dispose()
    Pop-Location
}
