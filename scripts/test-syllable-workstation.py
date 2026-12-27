#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Run a checked graphical disk with an attached console, or test three logins."""
import argparse
import hashlib
import json
import plistlib
import re
import subprocess
import time

from syllable_apps import WS,check,sha
from syllable_compose import verify_buffers
from syllable_dock import session_receipt,verify_menu_actions
from syllable_graphical import CLEAN,DATE,HFSPlusImage,ORACLE,PLIST,boot_flags,read_file,verify_boot
from syllable_probe import resource_snapshot
from syllable_session import BUILD,ROOT,guest
from syllable_spaces import menu
from syllable_studio import verify_session
from syllable_terminal import Display,Keyboard

REPORT=BUILD/"syllable-graphical-gates/verification.json"
REFERENCE=ORACLE.with_name("workstation.json")
SECURE=WS/"securesbi/build/platform/generic/firmware/fw_dynamic.bin"
BOOT=BUILD/"caribe_rv32.elf"
CASES=(("opensbi-smp1",1,"default"),("opensbi-smp2",2,"default"),("securesbi-smp2",2,str(SECURE)))
WRITE="echo Survived >Desktop/Work/alive.txt"
READ="cat Desktop/Work/alive.txt"


def checked_disk(report,case):
    name,smp,bios=case
    if (case not in CASES or report.get("result")!="PASS" or report.get("live") is not False
            or [r["case"] for r in report["runs"]]!=[c[0] for c in CASES]):
        raise RuntimeError("complete graphical-check matrix required")
    run=next(r for r in report["runs"] if r["case"]==name)
    digest=run["diskSha256"]
    filename=f"caribeos-graphical-smp{smp}-{digest[:12]}.img"
    image=BUILD/filename
    if (not re.fullmatch("[a-f0-9]{64}",digest) or run["localImage"]!=filename
            or run["smp"]!=smp or run["work"]["diskSha256"]!=digest
            or image.is_symlink() or image.resolve().parent!=BUILD.resolve()):
        raise RuntimeError("unverified graphical disk")
    check(image,digest)
    check(BOOT,report["boot"])
    if bios!="default": check(SECURE,report["secureFirmware"])
    volume=HFSPlusImage(image,read_only=True)
    try:
        volume.mount()
        if plistlib.loads(read_file(volume,PLIST))["Kernel Flags"]!=boot_flags(smp):
            raise RuntimeError("incorrect boot flags")
        for path,key in (("/kernel.elf","kernel"),("/initrd.img","initrd")):
            if hashlib.sha256(read_file(volume,path)).hexdigest()!=report[key]:
                raise RuntimeError("wrong HFS+ file: "+path)
    finally:
        volume.close()
    return image,digest


def command(image,smp,bios="default"):
    # No host controller or network serial endpoint is needed for interactive use.
    if (smp,bios) not in [c[1:] for c in CASES]: raise ValueError("unsupported firmware or hart count")
    return ["qemu-system-riscv32","-M","virt","-cpu","rv32,f=false,d=false,h=false,zfa=false",
            "-m","256","-smp",str(smp),"-bios",bios,"-kernel",str(BOOT),
            "-display","sdl","-monitor","none","-serial","stdio","-snapshot","-no-reboot",
            "-drive",f"if=none,file=build/{image.name},format=raw,id=vd0",
            "-device","virtio-blk-device,drive=vd0","-device","virtio-gpu-device",
            "-device","virtio-keyboard-device","-device","virtio-tablet-device"]


def verify_resources(snapshots):
    if len(snapshots)!=3: raise RuntimeError("expected three desktop exits")
    for i,r in enumerate(snapshots):
        if (r["process_entries"]!=2 or r["process_created"]!=10+9*i
                or r["process_reaped"]!=r["process_created"]-2
                or r["process_removed"]!=r["process_reaped"] or r["process_exited"]!=r["process_reaped"]
                or r["pmap_created"]-r["pmap_destroyed"]!=r["pmaps"]
                or r["pt_alloc"]-r["pt_free"]!=r["pt_pages"]+r["kernel_pt_pages"]
                or (r["work_nodes"],r["work_bytes"])!=(1,9) or r["ofds"]!=4 or r["fd_refs"]!=8
                or r["ofd_alloc"]-r["ofd_free"]!=r["ofds"] or r["pipe_alloc"]!=r["pipe_release"]
                or not r["image_loans_peak"] or any(r[k] for k in (
                    "work_open","memfds","memfd_views","memfd_pages","image_loans","tty_overruns"))):
            raise RuntimeError(f"resource or process imbalance after session {i+1}")


def verify_restarts(serial,smp,secure):
    text=serial.decode(errors="replace")
    console=verify_boot(text,smp,manual_sessions=2)
    starts=list(re.finditer(rb"^\[linux-exec\] execve path=/bin/caribe-session transactional commit pid=(\d+) ",serial,re.M))
    if ([int(m[1]) for m in starts]!=[2,11,20] or console!=10
            or text.count("HFS+ native boot via virtio-blk")!=1
            or re.findall(r"^RESTARTED=([^\r\n]+)",text,re.M)!=["0","0"]
            or re.findall(r"^GUI_REOPEN=([^\r\n]+)",text,re.M)!=["Survived:10"]*3):
        raise RuntimeError("wrong boot, GUI launcher, readback or console")
    sessions=[]
    ports=set()
    for i,start in enumerate(starts):
        # Share only the firmware/kernel prologue. Each GUI needs its own
        # AppServer, children, signal handling, resource samples and exit.
        end=starts[i+1].start() if i<2 else len(serial)
        block=serial[start.start():end]
        local=block.decode(errors="replace")
        result=session_receipt(serial[:starts[0].start()]+block,smp,secure,live=True,tasks=True,
                               expanded=True,graphical=True,restarted=bool(i))
        pids=result["pids"]
        verify_session(local,result,live=True)
        verify_menu_actions(local,("43534c47",))
        result["buffers"]=verify_buffers(local,pids)
        port=int(re.search(r"^\[AppServer\] native request port (\d+) ready",local,re.M)[1])
        owner=pids["SyllableSession"]
        expected=f"child pid={owner} parent={console if i else 1} affinity=cpu0"
        if (local.count(CLEAN)!=1 or port in ports or text.count(expected)!=1 or text.index(expected)>text.index(
                f"execve path=/bin/caribe-session transactional commit pid={owner} ")
                or set(pids)!={"SyllableSession","AppServer","Desktop","Dock","Terminal","FileBrowser","AEdit"}
                or [e["path"] for e in result["editors"]]!=["/home/guest/Desktop/Work/alive.txt"]
                or [(s["keys"],s["signal"]) for s in result["shells"]]!=[(len(READ if i else WRITE)+1,1)]
                or local.count("execve path=/bin/cat transactional commit")!=int(bool(i))
                or local.count("[FileBrowser] entry generation=1 type=f name=alive.txt")!=1
                or local.count("GUI_REOPEN=Survived:10")!=1):
            raise RuntimeError(f"wrong child, command, file or reused service in session {i+1}")
        ports.add(port)
        sessions.append(dict(result,port=port))
    return sessions


def run(image,dest,smp,bios):
    dest.mkdir(exist_ok=True)
    display=Display(dest)
    reference=json.loads(REFERENCE.read_text())["sha256"]
    frames={}
    snapshots=[]
    with guest(image,smp,bios,dest,display,on_disk=True,rtc_base=DATE) as (uart,wait,serial):
        display.qmp=display.open(display.port)
        keys=Keyboard(display)
        def snap(label):
            name=str(i)+label
            display.pointer(0,0)
            _,digest=display.stable(name,reference[name])
            frames[name]={"png":sha(dest/(name+".png")),"rgb":digest}
        def step(trigger,pattern):
            cursor=len(serial)
            trigger()
            return wait(pattern,cursor,18)
        try:
            cursor=0
            for i in range(3):
                start=wait(rb"^\[Terminal\] PTY master child=\d+ sid=pgid=child",cursor,20)
                time.sleep(1)
                display.click(737,15)
                snap("start")
                if not i:
                    keys.line(WRITE)
                else:
                    step(lambda:keys.line(READ),rb"^\[linux-exec\] execve path=/bin/cat transactional commit")
                snap("file")
                step(lambda:display.click(42,220,2),
                     rb"^\[FileBrowser\] layout generation=1 .*Work icons=1 error=0")
                snap("open")
                step(lambda:display.click(62,275,2),
                     rb"^\[AEdit\] controller=\d+ .*bytes=9 path=/home/guest/Desktop/Work/alive\.txt")
                snap("read")
                menu(display,wait,snap,serial,186,"menu")
                marker=rb"^RESTARTED=0\r?$" if i else rb"^\[startup\] PID1 console ready"
                done=wait(marker,start.end(),25)
                wait(rb"bash-5\.3\$ ",done.end(),15)
                step(lambda:uart.sendall(b"IFS= read -r v </home/guest/Desktop/Work/alive.txt; echo GUI_REOPEN=$v:$$\n"),
                     rb"^GUI_REOPEN=Survived:10\r?\n")
                snapshots.append(resource_snapshot(uart,wait,serial,full=True))
                cursor=len(serial)
                if i<2: uart.sendall(b"caribe-session; echo RESTARTED=$?\n")
            uart.sendall(b'echo "GRAPHICAL_CONSOLE=$$:$BASH_VERSION"; exit 0\n')
            wait(rb"^\[process-gate-11\] Gate 11 persistent interactive Bash PASS",cursor,16)
        except Exception:
            try: display.capture("failed")
            except Exception as exc: print("diagnostic:",exc,flush=True)
            raise
    verify_resources(snapshots)
    sessions=verify_restarts(serial,smp,bios!="default")
    if set(frames)!=set(reference): raise RuntimeError("incomplete workstation frame set")
    return dict(sessions=sessions,frames=frames,resources=snapshots,serialSha256=sha(dest/"serial.txt"))


def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live",action="store_true")
    mode.add_argument("--matrix",action="store_true")
    parser.add_argument("--smp",type=int,choices=(1,2))
    parser.add_argument("--secure",action="store_true")
    args=parser.parse_args()
    if args.secure and (not args.live or args.smp!=2): parser.error("--secure requires --live --smp 2")
    if args.matrix and args.smp: parser.error("matrix selects all harts")
    if not REPORT.exists(): parser.error("run graphical-check first")
    report=json.loads(REPORT.read_text())
    if args.live:
        case=CASES[2 if args.secure else (args.smp or 1)-1]
        image,digest=checked_disk(report,case)
        print("Workstation:",image.name,"Quit in the Dock, then run caribe-session to return.",flush=True)
        try:
            subprocess.run(command(image,case[1],case[2]),cwd=ROOT,check=True)
        finally:
            check(image,digest)
        return
    folder=BUILD/"syllable-workstation-gates"
    folder.mkdir(exist_ok=True)
    result=folder/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    runs=[]
    try:
        for case in CASES:
            name,smp,bios=case
            image,digest=checked_disk(report,case)
            receipt=run(image,folder/name,smp,bios)
            check(image,digest)
            runs.append(dict(case=name,diskSha256=digest,**receipt))
            print(name,"3 sessions PASS",flush=True)
    except Exception:
        result.write_text('{"result":"FAIL"}\n')
        raise
    result.write_text(json.dumps(dict(result="PASS",runs=runs,boot=report["boot"],kernel=report["kernel"],
                                      initrd=report["initrd"],secureFirmware=report["secureFirmware"]),indent=2)+"\n")


if __name__=="__main__":
    main()
