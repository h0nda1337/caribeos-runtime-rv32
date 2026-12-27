#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Shared firmware, integrity and execution checks for headless Syllable prerequisites."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from syllable_apps import WS, sha
from syllable_session import BUILD, ROOT, private_disk

KERNEL=WS/"xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-self-image.elf"
SECURE=WS/"securesbi/build/platform/generic/firmware/fw_dynamic.bin"


def boot_banner(serial,name,smp,bios):
    banner=re.search(rb"^OpenSBI v[^\r\n]+",serial,re.M)
    if (not banner or (b"securesbi" in banner[0].lower())!=(bios!="default") or
            (smp==2 and b"dual-processor kernel scheduler and RV32A locks PASS" not in serial)
            or b"HFS+ native boot via virtio-blk" not in serial or b"MMU Sv32" not in serial):
        raise RuntimeError("unexpected boot profile: "+name)
    return banner[0].decode()


def resource_snapshot(uart,wait,serial,pooled=True,full=False):
    start=len(serial)
    uart.sendall(b'read -r sample </proc/caribe/resources; echo XNU_USAGE "$sample"\n')
    match=wait(rb"^XNU_USAGE (version=[^\r\n]+)\r?\n",start)
    wait(rb"bash-5\.3\$ ",match.end())
    values={k:int(v) for k,v in re.findall(r"(\w+)=(\d+)",match[1].decode())}
    checked=check_resources(values,pooled,pool_size(serial) if pooled else 0)
    return values if full else checked


def pool_size(serial):
    layouts=re.findall(rb"^\[linux-exec\] pooled image slots=(\d+) frames=(\d+)\r?$",serial,re.M)
    if len(layouts)!=1 or layouts[0] not in ((b"12",b"3968"),(b"16",b"3840")):
        raise RuntimeError("missing or inconsistent ELF pool layout")
    return int(layouts[0][1])


def check_resources(values,pooled=True,expected_frames=3968):
    if (values["version"]!=1 or values["process_live"]!=2 or values["zombies"]!=0 or
            values["exec_arenas"]!=2 or values["user_pages"]!=values["backing_alloc"]-values["backing_free"] or
            values["pipes"] or values["signal_frames"] or values["signal_failures"]):
        raise RuntimeError("unreaped process or private backing")
    keys=["user_pages","exec_arenas","zombies","process_live"]
    if pooled:
        if values["image_loans"] or values["image_frames"]+values["image_free"]!=expected_frames:
            raise RuntimeError("ELF pool ownership mismatch")
        keys+=["image_frames","image_free","image_loans","image_loans_peak"]
    elif "image_frames" in values:
        raise RuntimeError("pool active without boot argument")
    return {k:values[k] for k in keys}


def task_receipts(text, program, codes, exec_indices):
    forks = [(int(c), int(p)) for c, p in re.findall(
        r"^\[linux-clone\] real task/thread child pid=(\d+) parent=(\d+) affinity=cpu0\r?$", text, re.M)]
    execs = [(int(pid), int(generation)) for pid, generation in re.findall(
        rf"^\[linux-exec\] execve path=/tests/{program} transactional commit pid=(\d+) generation=(\d+) .* PASS\r?$",
        text, re.M)]
    exits = [int(v) for v in re.findall(r"^\[linux\] exit status=(\d+)\r?$", text, re.M)]
    users = [int(pid) for pid in re.findall(
        r"^\[linux-process\] fork child pid=(\d+) entered U-mode cpu=0\r?$", text, re.M)]
    closed = [int(pid) for pid in re.findall(
        r"^\[linux-process\] pid=(\d+) state=ZOMBIE closed-fds=3 ", text, re.M)]
    if re.search(r"panic\(cpu|fatal user signal|unexpected trap|FAIL", text):
        raise RuntimeError("local IPC guest fault")
    pids = [c for c, _ in forks]
    if len(pids) != len(codes) or len(set(pids)) != len(codes):
        raise RuntimeError("missing independent child tasks")
    expected = []
    for i in exec_indices:
        generation = 1 + sum(pid == pids[i] for pid, _ in expected)
        expected.append((pids[i], generation))
    if (min(pids) <= 2 or [p for _, p in forks] != [2] + [pids[0]] * (len(pids)-1) or
            users != pids or closed != pids[1:] + pids[:1] or
            execs != expected or exits != codes):
        raise RuntimeError("incorrect parent, exec or exit status")
    return pids


def headless_rounds(disk, out, smp, bios, enabled, rounds, *, programs, accounting, label, work=False,
                    native_surfaces=False):
    from syllable_session import guest
    name = ("opensbi" if bios == "default" else "securesbi") + f"-smp{smp}" + ("" if enabled else "-base")
    dest = out / name
    dest.mkdir(exist_ok=True)
    seen, samples = set(), []
    with guest(disk, smp, bios, dest, None, native_pty=enabled, desktop_limits=enabled,
               exec_pool=enabled, work=work, native_surfaces=native_surfaces) as (uart, wait, serial):
        banner = boot_banner(serial, name, smp, bios)
        for _ in range(rounds):
            before = resource_snapshot(uart, wait, serial, pooled=enabled, full=True)
            pids = []
            for program, check in programs:
                mark = len(serial)
                uart.sendall(f"/tests/{program}; echo {label}_STATUS=$?\n".encode())
                result = wait(b"^"+label.encode()+rb"_STATUS=(\d+)\r?\n", mark, 45)
                if result[1] != b"0":
                    raise RuntimeError(f"{program} failed: {name}")
                new = check(serial[mark:result.start()].decode(errors="replace"))
                if seen.intersection(new):
                    raise RuntimeError("unexpected PID reuse")
                seen.update(new)
                pids.extend(new)
                wait(rb"bash-5\.3\$ ", result.end())
            after = resource_snapshot(uart, wait, serial, pooled=enabled, full=True)
            samples.append(dict(pids=pids, **accounting(before, after)))
        mark = len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS", mark)
    print(name, "PASS", rounds, "rounds", label, flush=True)
    return dict(case=name, firmware=banner, samples=samples, serialSha256=sha(dest / "serial.txt"))


def run(profile,boot):
    INITRD=BUILD/f"initrd-{profile}.img"
    parser=argparse.ArgumentParser()
    parser.add_argument("--matrix",action="store_true")
    parser.add_argument("--repeat",type=int,default=1)
    args=parser.parse_args()
    if not 1<=args.repeat<=32: parser.error("repeat must be in 1..32")
    out=BUILD/("syllable-"+profile+("-gates" if args.matrix else "-dev"))
    out.mkdir(exist_ok=True)
    result=out/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    try:
        subprocess.run(["make",INITRD.relative_to(ROOT).as_posix(),"PYTHON="+Path(sys.executable).as_posix()],cwd=ROOT,check=True)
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
