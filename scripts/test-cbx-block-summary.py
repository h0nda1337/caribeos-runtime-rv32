#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Compare the same CBX and HFS+ snapshot with and without bulk UART tracing."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from syllable_apps import WS, sha
from syllable_session import BUILD, ROOT, guest

KERNEL=WS/"xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-self-image.elf"
INITRD=BUILD/"initrd-dock.img"
BOOT=BUILD/"caribe_rv32.elf"
REPORT=BUILD/"cbx-block-summary"


def sample(disk,brief):
    folder=REPORT/("summary" if brief else "verbose")
    folder.mkdir(exist_ok=True)
    started=time.monotonic()
    with guest(disk,1,"default",folder,None,summarize=brief) as (uart,wait,serial):
        elapsed=time.monotonic()-started
        prefix=bytes(serial[:serial.index(b"bash-5.3$ ")])
        mark=len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",mark)
    if any(s not in prefix for s in (b"HFS+ native boot via virtio-blk",b"[virtio] read OK.",
                                     b"MMU Sv32",b"bootloader CaribeBootX v=2")):
        raise RuntimeError("incomplete boot")
    start=prefix.index(b"[boot] cargando /kernel.elf")
    data=prefix[start:prefix.index(b"[ELF]",start)]
    reads=re.findall(rb"^\[hfs-disk\] read lba=\d+ count=(\d+)\r?$",data,re.M)
    totals=re.findall(rb"^\[hfs-disk\] image reads=(\d+) sectors=(\d+)\r?$",data,re.M)
    if brief:
        if len(totals)!=1 or reads or b"[virtio] data lba=" in data:
            raise RuntimeError("summary did not suppress bulk dumps")
        n,sectors=map(int,totals[0])
    else:
        if totals or not reads or len(reads)!=data.count(b"[virtio] read OK."):
            raise RuntimeError("incorrect default trace")
        n,sectors=len(reads),sum(map(int,reads))
    if not n or sectors*512<KERNEL.stat().st_size+INITRD.stat().st_size:
        raise RuntimeError("short HFS+ image read")
    return dict(reads=n,sectors=sectors,bytesToPrompt=len(prefix),secondsToPrompt=round(elapsed,3),
                serialSha256=sha(folder/"serial.txt"))


def main():
    REPORT.mkdir(exist_ok=True)
    result=REPORT/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    with tempfile.TemporaryDirectory(dir=BUILD) as temp:
        disk=shutil.copyfile(ROOT/"hfsplus.img",Path(temp)/"private.img")
        updater=[sys.executable,ROOT/"scripts/update-hfs-kernel.py",disk]
        subprocess.run([*updater,KERNEL,"--allow-grow"],check=True)
        subprocess.run([*updater,INITRD,"--path","/initrd.img","--allow-grow"],check=True)
        hashes=[sha(f) for f in (BOOT,KERNEL,INITRD,disk)]
        verbose=sample(disk,False)
        print("verbose",verbose,flush=True)
        summary=sample(disk,True)
        print("summary",summary,flush=True)
        if hashes!=[sha(f) for f in (BOOT,KERNEL,INITRD,disk)]: raise RuntimeError("artifact changed")
    if any(verbose[k]!=summary[k] for k in ("reads","sectors")): raise RuntimeError("different disk I/O")
    if summary["bytesToPrompt"]*2>=verbose["bytesToPrompt"]: raise RuntimeError("excessive diagnostic volume")
    result.write_text(json.dumps(dict(result="PASS",verbose=verbose,summary=summary,
                          boot=hashes[0],kernel=hashes[1],initrd=hashes[2],disk=hashes[3]),indent=2)+"\n")
    print("CBX disk summary PASS")


if __name__=="__main__":
    main()
