#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Boot the RV32 PTY probe and a second interactive GNU Bash beneath XNU."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from syllable_apps import WS, sha
from syllable_session import BUILD, ROOT, guest, private_disk

KERNEL=WS/"xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-self-image.elf"
SECURE=WS/"securesbi/build/platform/generic/firmware/fw_dynamic.bin"
INITRD=BUILD/"initrd-pty.img"
DISCIPLINE="[pty] discipline canonical/EOF raw echo vector-IO backpressure=8192 UART-isolated last-close PASS"
OFF="[pty] disabled ENOENT console preserved PASS"


def check_probe(text,enabled):
    records=[line for line in text.splitlines() if line.startswith("[pty]")]
    execs=re.findall(r"^\[linux-exec\] execve path=/bin/bash transactional commit pid=(\d+) generation=1 .* PASS\r?$",text,re.M)
    if re.search(r"PTY> |XNU-5\.3|panic\(cpu|fatal user signal|unexpected trap",text):
        raise RuntimeError("PTY text escaped to UART or guest fault")
    if not enabled:
        if records!=[OFF] or execs: raise RuntimeError("PTY available without opt-in")
        return None
    if len(execs)!=1 or int(execs[0])<=2: raise RuntimeError("no independent Bash exec")
    pid=int(execs[0])
    expected=[DISCIPLINE,
              "[pty] poll VTIME and interbyte VMIN deadlines PASS",
              "[pty] SIGWINCH pselect blocking-read foreground signal=2 PASS",
              "[pty] SIGWINCH pselect blocking-read foreground signal=1 PASS",
              f"[pty] interactive GNU Bash 5.3.5 pid={pid} sid=pgid=child arithmetic=42 exit=7 PASS",
              DISCIPLINE,"[pty] reopened fresh pair, returned to UART PASS"]
    if records!=expected or not re.search(r"^\[linux\] exit status=7\r?$",text,re.M):
        raise RuntimeError("wrong PTY handoff, signal or child teardown")
    return pid


def boot(disk,out,smp,bios,enabled,rounds):
    name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"+("" if enabled else "-off")
    dest=out/name
    dest.mkdir(exist_ok=True)
    pids=[]
    with guest(disk,smp,bios,dest,None,native_pty=enabled) as (uart,wait,serial):
        banner=re.search(rb"^OpenSBI v[^\r\n]+",serial,re.M)
        if (not banner or (b"securesbi" in banner[0].lower())!=(bios!="default") or
                (smp==2 and b"dual-processor kernel scheduler and RV32A locks PASS" not in serial)
                or b"HFS+ native boot via virtio-blk" not in serial or b"MMU Sv32" not in serial):
            raise RuntimeError("unexpected boot profile: "+name)
        for _ in range(rounds if enabled else 1):
            mark=len(serial)
            uart.sendall(b"/tests/pty"+(b"" if enabled else b" --off")+b"; echo PTY_STATUS=$?\n")
            result=wait(rb"^PTY_STATUS=(\d+)\r?\n",mark,45)
            if result[1]!=b"0": raise RuntimeError("PTY guest failure: "+name)
            pid=check_probe(serial[mark:result.start()].decode(errors="replace"),enabled)
            if enabled:
                if pid in pids: raise RuntimeError("unexpected Bash PID reuse")
                pids.append(pid)
            wait(rb"bash-5\.3\$ ",result.end())
        mark=len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",mark)
    print(name,"PASS",pids,flush=True)
    return dict(case=name,firmware=banner[0].decode(),shellPids=pids,serialSha256=sha(dest/"serial.txt"))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--matrix",action="store_true")
    parser.add_argument("--repeat",type=int,default=1)
    args=parser.parse_args()
    if not 1<=args.repeat<=32: parser.error("repeat must be in 1..32")
    out=BUILD/("syllable-pty-gates" if args.matrix else "syllable-pty-dev")
    out.mkdir(exist_ok=True)
    result=out/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    try:
        subprocess.run(["make","build/initrd-pty.img","PYTHON="+Path(sys.executable).as_posix()],cwd=ROOT,check=True)
        with private_disk(KERNEL,INITRD) as disk:
            images=dict(kernel=KERNEL,boot=BUILD/"caribe_rv32.elf",initrd=INITRD,disk=disk)
            if args.matrix: images["secureFirmware"]=SECURE
            hashes={k:sha(v) for k,v in images.items()}
            cases=[(2,"default",False),(1,"default",True)]
            if args.matrix: cases.extend([(2,"default",True),(2,str(SECURE),True)])
            runs=[boot(disk,out,*case,args.repeat) for case in cases]
            if any(sha(v)!=hashes[k] for k,v in images.items()): raise RuntimeError("boot inputs changed")
        result.write_text(json.dumps(dict(result="PASS",runs=runs,rounds=args.repeat,**hashes),indent=2)+"\n")
    except Exception as exc:
        result.write_text(json.dumps({"result":"FAIL","errorType":type(exc).__name__})+"\n")
        raise


if __name__=="__main__":
    main()
