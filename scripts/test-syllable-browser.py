#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Exercise the read-only Syllable FileBrowser on the native RV32 AppServer."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from syllable_apps import BASE, OUT, ROOT, WS, check, prepare, sha
from syllable_gallery import Display
from syllable_session import BUILD, guest

KERNEL=WS/"xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-self-image.elf"
SECURE=WS/"securesbi/build/platform/generic/firmware/fw_dynamic.bin"
INITRD=BUILD/"initrd-browser.img"
REPORT=BUILD/"syllable-browser-gates"
ORACLE=ROOT/"docs/evidence/syllable-browser-20261226/scanouts.json"

def boot(disk,smp,bios,dest,live=False,rounds=1):
    display=Display(dest)
    visits=[]
    oracle=json.loads(ORACLE.read_text())
    with guest(disk,smp,bios,dest,display,visible=live) as (uart,wait,serial):
        start=len(serial)
        uart.sendall(b"/bin/appserver & s=$!; read a; /bin/FileBrowser /usr; echo BROWSER_STATUS=$?; "
                     b"read a; kill -TERM $s; wait $s; echo SERVER_REAP=$?; exit 0\n")
        wait(rb"\[AppServer\] native request port ",start)
        display.begin()
        uart.sendall(b"go\n")
        try:
            targets={"/usr":["d:bin","d:lib"],"/usr/bin":["f:dynamic-script"],
                     "/usr/lib":["f:bash-smoke.sh","f:caribe.note","f:process-fd-fixture"]}
            frames={}
            def visit(name,path,*click,view=None,layout=0,cycle=1):
                generation=len(visits)+1
                frame=name if cycle==1 else f"{name}-{cycle:02d}"
                mark=len(serial)
                if click: display.click(*click)
                if view is not None:
                    display.click(629,127)
                    wait(rb"\[menu\] opened by application controller",mark,9)
                    if cycle==1: display.capture(name+"-menu")
                    if view==2 and cycle%2: display.click(660,156)
                    else:
                        for _ in range(view): display.key("down")
                        display.key("ret")
                    wait(rb"\[menu\] window worker joined PASS",mark,9)
                pattern=rb"^\[FileBrowser\] layout generation=(\d+) path=(\S+) icons=(\d+) error=(\d+)\r?\n|^BROWSER_STATUS=(\d+)\r?\n"
                receipt=wait(pattern,mark,25 if generation==1 else 9)
                if receipt[5] is not None or receipt[1]!=str(generation).encode() or receipt[2]!=path.encode() or receipt[4]!=b"0":
                    raise RuntimeError("wrong directory layout: "+str(receipt[0]))
                rows=re.findall(rb"^\[FileBrowser\] entry generation=(\d+) type=(\w) name=([^\r\n]+)",serial[mark:],re.M)
                entries=sorted(t.decode()+":"+n.decode() for g,t,n in rows if g==receipt[1])
                if entries!=targets[path] or int(receipt[3])!=len(entries): raise RuntimeError("wrong entries: "+str(entries))
                image,digest=display.stable(frame,oracle["sha256"][name],oracle["box"])
                panel=image.crop((149,149,650,493)).tobytes()
                key=(path,layout if view is None else view)
                if key in frames and panel!=frames[key]: raise RuntimeError("different contents on revisit: "+path)
                if key not in frames and panel in frames.values(): raise RuntimeError("old frame after navigation")
                frames[key]=panel
                visits.append({"name":name,"cycle":cycle,"path":path,"entries":entries,"screen":sha(dest/(frame+".png")),
                               "clientSha256":digest})
                print(name,path,entries,flush=True)
            if live:
                wait(rb"\[FileBrowser\] layout generation=1 path=/usr icons=2 error=0",start,25)
                print("FileBrowser online. Close the Syllable window to return to the host.",flush=True)
            else:
                visit("usr","/usr")
                visit("lib","/usr/lib",231,178,2)
                visit("reload","/usr/lib",250,126)
                visit("back","/usr",178,126)
                visit("bin","/usr/bin",178,178,2)
                visit("up","/usr",214,126)
                visit("list","/usr",view=1)
                visit("details","/usr",view=2)
                visit("details-lib","/usr/lib",178,232,2,layout=2)
                visit("details-back","/usr",178,126,layout=2)
                visit("icons","/usr",view=0)
                for cycle in range(2,rounds+1):
                    for name,view in (("list",1),("details",2),("icons",0)):
                        visit(name,"/usr",view=view,cycle=cycle)
                display.click(155,96)
            if wait(rb"^BROWSER_STATUS=(\d+)\r?\n",start,86400 if live else 12)[1]!=b"0":
                raise RuntimeError("FileBrowser exit failure")
            wait(rb"\[AppServer\] joined app worker owner=\d+\r?\n",start,10)
            if not live and display.capture("closed").tobytes()!=display.baseline.tobytes():
                raise RuntimeError("desktop not restored")
            uart.sendall(b"go\n")
            if wait(rb"^SERVER_REAP=(\d+)\r?\n",start)[1]!=b"0": raise RuntimeError("server exit failure")
            wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",start)
        except Exception:
            if live: raise
            display.capture("failed")
            registers=display.qmp.call("human-monitor-command",**{"command-line":"info registers"})
            (dest/"registers.txt").write_text(registers)
            print(serial[start:].decode(errors="replace")[-1800:],flush=True)
            raise
    lines=serial.decode(errors="replace").splitlines()
    menus=lines.count("[menu] opened by application controller")
    if menus!=lines.count("[menu] window worker joined PASS") or (not live and menus!=3*rounds):
        raise RuntimeError("unbalanced FileBrowser menu lifecycle")
    sequence=list(oracle["sha256"])+["list","details","icons"]*(rounds-1)
    if not live and [v["name"] for v in visits]!=sequence:
        raise RuntimeError("incomplete view sequence")
    if not all(any(marker in line for line in lines) for marker in
            ["HFS+ native boot via virtio-blk","MMU Sv32","window worker joined and shared areas released PASS"]):
        raise RuntimeError("missing kernel or application receipt")
    if any("forgot to delete" in line or "[AppServer] rejected " in line or "failed to send" in line
           for line in lines): raise RuntimeError("rendering or teardown failure")
    if smp==2 and not any("dual-processor kernel scheduler and RV32A locks PASS" in line for line in lines):
        raise RuntimeError("SMP proof missing")
    banner=next(line for line in lines if line.startswith("OpenSBI v"))
    if ("securesbi" in banner.lower())!=(bios!="default"): raise RuntimeError("wrong firmware")
    commits=re.findall(rb"execve path=/bin/(appserver|FileBrowser) transactional commit pid=(\d+) ",serial)
    pids={name.decode():int(pid) for name,pid in commits}
    if (len(commits)!=2 or len(pids)!=2 or len(set(pids.values()))!=2 or
        lines.count(f"[AppServer] joined app worker owner={pids['FileBrowser']}")!=1):
        raise RuntimeError("expected independent processes and exactly one join")
    for pid in pids.values():
        if lines.count(f"[gui-heap] pid={pid} musl locks enabled before first worker")!=1:
            raise RuntimeError("worker created without allocator initialization")
    return {"serialSha256":sha(dest/"serial.txt"),"visits":visits,"banner":banner,"pids":pids,
            "menus":menus,"bashExit":0,"serverExit":0,"browserExit":0}


def main():
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--matrix",action="store_true")
    mode.add_argument("--live",action="store_true")
    p.add_argument("--smp",type=int,choices=(1,2),default=1)
    p.add_argument("--rebuild",action="store_true")
    p.add_argument("--repeat-views",type=int,default=1,metavar="N")
    args=p.parse_args()
    if not 1<=args.repeat_views<=32 or (args.live and args.repeat_views!=1):
        p.error("--repeat-views needs 1..32 in a non-live session")
    if args.rebuild or not (BASE/"entry-summary.json").exists():
        subprocess.run([sys.executable,"scripts/audit-syllable-server-compile.py","--filebrowser-png"],cwd=ROOT,check=True)
    if args.rebuild or not (OUT/"result.json").exists():
        subprocess.run([sys.executable,"scripts/syllable_apps.py"],cwd=ROOT,check=True)
    prepare()
    record=json.loads((OUT/"result.json").read_text())
    if not record["linked"] or record["missing"]: raise RuntimeError("missing FileBrowser providers")
    check(OUT/"FileBrowser-session.elf",record["imageSha256"])
    check(OUT/"appserver.elf",record["server"]["elfSha256"])
    report=REPORT if args.matrix else BUILD/("syllable-browser-live" if args.live else "syllable-browser-dev")
    report.mkdir(exist_ok=True)
    result=report/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    def run(cmd): subprocess.run(cmd,cwd=ROOT,check=True)
    run(["make",INITRD.relative_to(ROOT).as_posix(),"PYTHON="+sys.executable.replace("\\","/")])
    runs=[]
    with tempfile.TemporaryDirectory(dir=BUILD) as t:
        disk=shutil.copyfile(ROOT/"hfsplus.img",str(t)+"/private.img")
        updater=[sys.executable,ROOT/"scripts/update-hfs-kernel.py",disk]
        run([*updater,KERNEL,"--allow-grow"])
        run([*updater,INITRD,"--path","/initrd.img","--allow-grow"])
        cases=[(1,"default"),(2,"default"),(2,str(SECURE))]
        for smp,bios in cases if args.matrix else [(args.smp,"default")]:
            name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"
            dest=report/name
            dest.mkdir(exist_ok=True)
            runs.append(dict(case=name,**boot(disk,smp,bios,dest,args.live,args.repeat_views)))
            print(name,"PASS",flush=True)
    result.write_text(json.dumps({"result":"PASS","runs":runs,"kernel":sha(KERNEL),"boot":sha(BUILD/"caribe_rv32.elf"),
                                  "live":args.live,"secureFirmware":sha(SECURE) if args.matrix else None,
                                  "initrd":sha(INITRD),"build":record},indent=2)+"\n")

if __name__=="__main__":
    try: main()
    except Exception as exc:
        report=REPORT if "--matrix" in sys.argv else BUILD/("syllable-browser-live" if "--live" in sys.argv else "syllable-browser-dev")
        if report.exists():
            (report/"verification.json").write_text(json.dumps({"result":"FAIL","errorType":type(exc).__name__})+"\n")
        raise
