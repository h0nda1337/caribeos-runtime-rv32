#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Saturate the fixed and paged RV32 exec arenas from the serial Bash."""
import re
from syllable_apps import sha
from syllable_probe import boot_banner, resource_snapshot, run
from syllable_session import guest

POOLED="[exec-banks] pooled=12 private=7x500 zero-fill frames-full pair-atomic rollback=4 interp=4 refill=12 PASS"
DESKTOP="[exec-banks] pooled=16 private=6x500 zero-fill frames-full pair-atomic rollback=4 interp=4 refill=16 PASS"
FIXED="[exec-banks] static=8 pair-atomic rollback=4 interp=4 refill=8 PASS"


def check_cycle(text,pooled,desktop=False):
    if re.search("fork setup FAIL|fatal user signal|panic\\(cpu|unexpected trap",text):
        raise RuntimeError("exec pressure guest error")
    records=[line for line in text.splitlines() if line.startswith("[exec-banks]")]
    if not records or records[-1]!=(DESKTOP if desktop else POOLED if pooled else FIXED) or len(records)!=(2 if pooled else 1):
        raise RuntimeError("missing saturation checks")
    if (text.count("[linux-exec] interpreter missing /lib/ld-gate6-missing.so.1")!=4 or
            text.count("[interp-probe] main entry reached via ld-caribe")!=4):
        raise RuntimeError("interpreter activation or rollback")
    images=re.findall(r"^\[linux-exec\] execve path=/tests/exec-(banks|frame) transactional commit pid=(\d+) generation=1 .* PASS\r?$",text,re.M)
    if (len(images)!=(40 if desktop else 28 if pooled else 11) or len({pid for _,pid in images})!=len(images)
            or sum(name=="frame" for name,_ in images)!=(12 if desktop else 14 if pooled else 0)):
        raise RuntimeError("wrong image population")
    if not pooled: return 0
    holders=13 if desktop else 9
    sample=re.fullmatch(rf"\[exec-banks\] mmap private={holders}x160 loans=(\d+)",records[0])
    if not sample or not holders*160-1024<=int(sample[1])<=(3840 if desktop else 3968):
        raise RuntimeError("missing private loans")
    return int(sample[1])


def boot(disk,out,smp,bios,enabled,rounds):
    result=profile(disk,out,smp,bios,enabled,rounds,False)
    if enabled: result["desktop"]=profile(disk,out,smp,bios,enabled,rounds,True)
    return result


def profile(disk,out,smp,bios,enabled,rounds,desktop):
    name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"+("" if enabled else "-off")
    if desktop: name+="-desktop"
    dest=out/name
    dest.mkdir(exist_ok=True)
    samples=[]
    with guest(disk,smp,bios,dest,None,exec_pool=enabled,desktop_limits=desktop) as (uart,wait,serial):
        banner=boot_banner(serial,name,smp,bios)
        layout=b"16 frames=3840" if desktop else b"12 frames=3968"
        if (b"[linux-exec] pooled image slots="+layout in serial)!=enabled:
            raise RuntimeError("unexpected exec layout")
        before=resource_snapshot(uart,wait,serial,enabled)
        for _ in range(rounds):
            start=len(serial)
            option=b" --desktop" if desktop else b" --pool" if enabled else b""
            uart.sendall(b"/tests/exec-banks"+option+b"; echo POOL_STATUS=$?\n")
            status=wait(rb"^POOL_STATUS=(\d+)\r?\n",start,60)
            if status[1]!=b"0": raise RuntimeError("failed bank pressure: "+name)
            loans=check_cycle(serial[start:status.start()].decode(errors="replace"),enabled,desktop)
            wait(rb"bash-5\.3\$ ",status.end())
            after=resource_snapshot(uart,wait,serial,enabled)
            if enabled and (after["image_free"]!=before["image_free"] or after["image_loans_peak"]<loans):
                raise RuntimeError("unbalanced frame counts")
            samples.append(dict(activeLoans=loans,final=after))
        start=len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",start)
    print(name,"PASS",[entry["activeLoans"] for entry in samples],flush=True)
    return dict(case=name,firmware=banner,cycles=samples,baseline=before,serialSha256=sha(dest/"serial.txt"))


if __name__=="__main__":
    run("pool",boot)
