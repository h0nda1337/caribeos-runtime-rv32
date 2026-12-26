#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Focused worker/allocator regression on the graphical self-image kernel."""
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

from syllable_apps import WS, sha
from syllable_session import BUILD, ROOT, guest

KERNEL=WS/"xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-self-image.elf"
SECURE=WS/"securesbi/build/platform/generic/firmware/fw_dynamic.bin"
INITRD=BUILD/"initrd-heap.img"
REPORT=BUILD/"syllable-heap-self-image"
validate=runpy.run_path(str(ROOT/"scripts/test-graphics.py"))["validate_heap_log"]


def sample(disk,smp,bios,enabled):
    name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"+("" if enabled else "-off")
    dest=REPORT/name
    dest.mkdir(exist_ok=True)
    with guest(disk,smp,bios,dest,None,native_heap=enabled) as (uart,wait,serial):
        mark=len(serial)
        option=b"--gate C" if enabled else b"--disabled"
        uart.sendall(b"/bin/native-heap-probe "+option+b"; echo HEAP_STATUS=$?; exit 0\n")
        if wait(rb"^HEAP_STATUS=(\d+)\r?\n",mark,300)[1]!=b"0":
            raise RuntimeError("guest heap exit: "+name)
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",mark)
    banner=re.search(rb"^OpenSBI v[^\r\n]+",serial,re.M)
    if (not banner or (b"securesbi" in banner[0].lower())!=(bios!="default") or
            (smp==2 and b"dual-processor kernel scheduler and RV32A locks PASS" not in serial)
            or b"HFS+ native boot via virtio-blk" not in serial or b"MMU Sv32" not in serial):
        raise RuntimeError("unexpected boot profile: "+name)
    log=serial[mark:].decode(errors="replace")
    gates=validate(log,"C",not enabled)
    for path,receipt in gates.items():
        (dest/path).write_text(receipt)
    metrics={}
    if enabled:
        elapsed,scopes=re.search(r"stress elapsed-ms=(\d+) worker-scopes=(\d+)",log).groups()
        metrics=dict(elapsedMs=int(elapsed),workerScopes=int(scopes))
    print(name,"PASS",metrics,flush=True)
    return dict(case=name,serialSha256=sha(dest/"serial.txt"),gates=sorted(gates),**metrics)


def main():
    REPORT.mkdir(exist_ok=True)
    result=REPORT/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    try:
        subprocess.run(["make","build/initrd-heap.img","PYTHON="+Path(sys.executable).as_posix()],cwd=ROOT,check=True)
        with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
            disk=shutil.copyfile(ROOT/"hfsplus.img",Path(tmp)/"private.img")
            update=[sys.executable,ROOT/"scripts/update-hfs-kernel.py",disk]
            subprocess.run([*update,KERNEL,"--allow-grow"],check=True)
            subprocess.run([*update,INITRD,"--path","/initrd.img","--allow-grow"],check=True)
            images=dict(kernel=KERNEL,boot=BUILD/"caribe_rv32.elf",secureFirmware=SECURE,initrd=INITRD,disk=disk)
            hashes={k:sha(v) for k,v in images.items()}
            runs=[sample(disk,2,"default",False)]
            for smp,bios in ((1,"default"),(2,"default"),(2,str(SECURE))):
                runs.append(sample(disk,smp,bios,True))
            if any(sha(v)!=hashes[k] for k,v in images.items()):
                raise RuntimeError("boot artifact changed during heap matrix")
        result.write_text(json.dumps(dict(result="PASS",runs=runs,**hashes),indent=2)+"\n")
    except Exception as exc:
        result.write_text(json.dumps({"result":"FAIL","errorType":type(exc).__name__})+"\n")
        raise


if __name__=="__main__":
    main()
