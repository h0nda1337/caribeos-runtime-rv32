#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Exercise actual native tables and XNU scheduler waiters from RV32 musl."""
import re
from syllable_apps import sha
from syllable_gallery import Display
from syllable_probe import boot_banner, resource_snapshot, run
from syllable_session import guest


def verify(text,enabled):
    caps=(56,192,56,112) if enabled else (32,112,32,64)
    lines=[line for line in text.splitlines() if line.startswith("[limits]")]
    if lines!=["[limits] ports=%u sync=%u objects=%u views=%u stale=3 exit+release PASS"%caps,
               "[limits] writers blocked=5 resumed=5 directed=3 deleted=2 timeout=0 PASS",
               "[limits] no-pressure transfers=10000 writer-signals=0 PASS",
               "[limits] tables empty and pages balanced PASS"]:
        raise RuntimeError("wrong capacity, wakeup or teardown")
    image=re.findall(r"^\[linux-exec\] execve path=/tests/limits transactional commit pid=(\d+) generation=1 .* PASS\r?$",text,re.M)
    if len(image)!=1: raise RuntimeError("unexpected probe image")
    children=re.findall(rf"^\[linux-clone\] real task/thread child pid=(\d+) parent={image[0]} affinity=cpu0\r?$",text,re.M)
    if len(children)!=6 or len(set(children))!=6: raise RuntimeError("missing pressure children")
    for pid in children:
        if text.splitlines().count(f"[linux-process] fork child pid={pid} entered U-mode cpu=0")!=1:
            raise RuntimeError("worker did not enter U-mode")
    return dict(pid=int(image[0]),children=list(map(int,children)),transfers=10000,writerSignals=3,blocked=5,
                **dict(zip(("ports","sync","objects","views"),caps)))


def boot(disk,out,smp,bios,enabled,rounds):
    name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"+("" if enabled else "-off")
    dest=out/name
    dest.mkdir(exist_ok=True)
    samples=[]
    legacy=[]
    with guest(disk,smp,bios,dest,None if enabled else Display(dest),
               desktop_limits=enabled,legacy_areas=True) as (uart,wait,serial):
        banner=boot_banner(serial,name,smp,bios)
        before=resource_snapshot(uart,wait,serial,False)
        if not enabled:
            # The original area gate needs all 64 first-fit slots and a GPU.
            for profile,last in (("ipc","D"),("area","E"),("sync","E")):
                start=len(serial)
                uart.sendall(f"/bin/native-{profile}-probe; echo LEGACY_STATUS=$?\n".encode())
                status=wait(rb"^LEGACY_STATUS=(\d+)\r?\n",start,120)
                trace=serial[start:status.start()].decode(errors="replace")
                gates=re.findall(rf"^\[native-{profile}-gate-([A-E])\] .* PASS\r?$",trace,re.M)
                if (status[1]!=b"0" or "".join(gates)!=("ABCD" if last=="D" else "ABCDE") or
                        f"[native-{profile}] gates A-{last} PASS" not in trace):
                    raise RuntimeError("legacy gate failure: "+profile)
                wait(rb"bash-5\.3\$ ",status.end())
                legacy.append(dict(profile=profile,gates=gates))
        for _ in range(rounds):
            start=len(serial)
            uart.sendall(b"/tests/limits"+(b" --desktop" if enabled else b"")+b"; echo LIMIT_STATUS=$?\n")
            status=wait(rb"^LIMIT_STATUS=(\d+)\r?\n",start,45)
            if status[1]!=b"0": raise RuntimeError("pressure probe failed: "+name)
            receipt=verify(serial[start:status.start()].decode(errors="replace"),enabled)
            wait(rb"bash-5\.3\$ ",status.end())
            samples.append(dict(**receipt,final=resource_snapshot(uart,wait,serial,False)))
        start=len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",start)
    print(name,"PASS",len(samples),"rounds",flush=True)
    return dict(case=name,firmware=banner,cycles=samples,baseline=before,legacy=legacy,serialSha256=sha(dest/"serial.txt"))


if __name__=="__main__":
    run("limits",boot)
