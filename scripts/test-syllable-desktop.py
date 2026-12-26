#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Boot Desktop and open the real FileBrowser via native Syllable input."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from syllable_apps import BASE, OUT, ROOT, WS, check, prepare, sha
from syllable_desktop import DESK
from syllable_gallery import Display
from syllable_session import BUILD, guest

KERNEL=WS/"xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-self-image.elf"
SECURE=WS/"securesbi/build/platform/generic/firmware/fw_dynamic.bin"
INITRD=BUILD/"initrd-desktop.img"
ORACLE=ROOT/"docs/evidence/syllable-desktop-20261226/scanouts.json"

REPORT=BUILD/"syllable-desktop-gates"


def session_receipt(serial,smp,secure,live=False):
    trace=serial.decode(errors="replace")
    banner=re.search(r"^OpenSBI v[^\r\n]+",trace,re.M)
    if not banner or ("securesbi" in banner[0].lower())!=secure:
        raise RuntimeError("wrong firmware")
    if smp==2 and "dual-processor kernel scheduler and RV32A locks PASS" not in trace:
        raise RuntimeError("SMP proof missing")
    if any(marker in trace for marker in ("[AppServer] rejected ","forgot to delete","failed to send",
                                           "unexpected trap","fatal user signal","panic(cpu")):
        raise RuntimeError("guest fault, rendering or cleanup failure")
    for marker in ("HFS+ native boot via virtio-blk","MMU Sv32","[Desktop] window worker joined PASS",
                   "[FileBrowser] window worker joined and shared areas released PASS",
                   "[session] all clients reaped, shared areas back to baseline PASS",
                   "[AppServer] request port closed","Bash exited status=0 and PID1 reaped PID2 PASS"):
        if marker not in trace: raise RuntimeError("missing receipt: "+marker)
    images={}
    for name,pid,generation in re.findall(
            r"^\[linux-exec\] execve path=/bin/(\S+) transactional commit pid=(\d+) generation=(\d+) .* PASS\r?$",
            trace,re.M):
        images.setdefault(name,[]).append((int(pid),int(generation)))
    selector=images.get("caribe-session",[])
    if len(selector)!=1 or selector[0][1]!=1 or images.get("SyllableSession")!=[(selector[0][0],2)]:
        raise RuntimeError("session image replacement not verified")
    owner=selector[0][0]
    ports=re.findall(r"^\[AppServer\] native request port ([1-9]\d*) ready\r?$",trace,re.M)
    if len(ports)!=1 or not re.search(rf"config=read-only-initrd; pid={owner}\r?$",trace,re.M):
        raise RuntimeError("wrong session configuration")
    pids={"SyllableSession":owner}
    for app,image in (("AppServer","appserver"),("Desktop","Desktop"),("FileBrowser","FileBrowser")):
        commit=images.get(image,[])
        if len(commit)!=1 or commit[0][1]!=1: raise RuntimeError("missing exec: "+app)
        pid=commit[0][0]
        if pid in pids.values(): raise RuntimeError("duplicate client pid")
        pids[app]=pid
        markers=[f"[session] started {app} pid={pid}",f"[session] reaped {app} pid={pid} exit=0",
                 f"child pid={pid} parent={owner} affinity=cpu0",f"fork child pid={pid} entered U-mode cpu=0"]
        if app=="AppServer":
            markers.append(f"[session] verified AppServer pid={pid} port={ports[0]}")
        else:
            markers.append(f"[AppServer] joined app worker owner={pid}")
        if app=="Desktop": markers.append(f"[session] registered Desktop pid={pid}")
        if not all(re.search(re.escape(m)+r"\r?$",trace,re.M) for m in markers):
            raise RuntimeError("bad process lifecycle: "+app)
    if not live:
        for client,names in (("Desktop",["d:CaribeOS","d:Documents"]),
                             ("FileBrowser",["f:caribe-release","f:os-release"])):
            entries=re.findall(r"^\["+client+r"\] entry generation=1 type=(\w) name=([^\r\n]+)",trace,re.M)
            if sorted(t+":"+n for t,n in entries)!=names: raise RuntimeError("unexpected "+client+" entries")
    return {"pids":pids,"firmware":banner[0],"smp":smp}


def session(disk,dest,smp,bios,live=False):
    display=Display(dest)
    oracle=json.loads(ORACLE.read_text())
    frames={}
    def capture(name):
        image=display.capture(name)
        pixels=hashlib.sha256(image.tobytes()).hexdigest()
        frames[name]={"png":sha(dest/(name+".png")),"rgb":pixels}
        if pixels!=oracle["sha256"][name]:
            raise RuntimeError("changed "+name+" scanout "+pixels)
        return image
    with guest(disk,smp,bios,dest,display,visible=live) as (uart,wait,serial):
        if not live:
            start=len(serial)
            uart.sendall(b"/tests/exec-banks; echo BANK_STATUS=$?\n")
            banks=wait(rb"^BANK_STATUS=(\d+)\r?\n",start,35)
            if banks[1]!=b"0" or (
                b"[exec-banks] static=8 pair-atomic rollback=4 interp=4 refill=8 PASS" not in serial[start:]
                or serial[start:].count(b"[interp-probe] main entry reached via ld-caribe")!=4):
                raise RuntimeError("exec bank pressure failed")
            wait(rb"bash-5\.3\$ ",banks.end())
        start=len(serial)
        display.qmp=display.open(display.port)
        uart.sendall(b"/bin/caribe-session; echo SESSION_STATUS=$?; exit 0\n")
        def expect(pattern,seconds=20):
            hit=wait(pattern+rb"|^SESSION_STATUS=(\d+)\r?\n",start,seconds)
            if hit[0].startswith(b"SESSION_STATUS"): raise RuntimeError("early session termination")
        try:
            expect(rb"\[Desktop\] layout generation=1 path=/home/guest/Desktop icons=2 error=0\r?\n")
            if live:
                print("Syllable Desktop ready. Open a folder, then close FileBrowser to end the session.",flush=True)
            else:
                display.pointer(0,0)
                time.sleep(1)
                desktop=capture("desktop")
                if desktop.getpixel((400,400))!=(58,110,170): raise RuntimeError("missing desktop background")
                print("Desktop painted",flush=True)
                display.click(46,29,2)
                expect(rb"\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/CaribeOS icons=2 error=0\r?\n")
                time.sleep(1)
                browser=capture("folder")
                if browser.getpixel((400,400))!=(255,255,255) or browser.getpixel((70,500))!=(58,110,170):
                    raise RuntimeError("unexpected window composition")
                display.click(155,96)
            if wait(rb"^SESSION_STATUS=(\d+)\r?\n",start,86400 if live else 25)[1]!=b"0":
                raise RuntimeError("session teardown failed")
            if not live: capture("closed")
            wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",start)
        except Exception:
            if live: raise
            try:
                registers=display.qmp.call("human-monitor-command",**{"command-line":"info registers"})
                (dest/"registers.txt").write_text(registers)
                display.capture("failed")
            except Exception as error:
                print("No diagnostic screen:",error,flush=True)
            print(serial[start:].decode(errors="replace")[-1200:],flush=True)
            raise
    return {"serialSha256":sha(dest/"serial.txt"),"frames":frames,
            **session_receipt(serial,smp,bios!="default",live)}



def main():
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--matrix",action="store_true")
    mode.add_argument("--live",action="store_true")
    p.add_argument("--smp",type=int,choices=(1,2),default=1)
    p.add_argument("--rebuild",action="store_true")
    args=p.parse_args()
    report=REPORT if args.matrix else BUILD/("syllable-desktop-live" if args.live else "syllable-desktop-dev")
    report.mkdir(exist_ok=True)
    result=report/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    def run(cmd): subprocess.run(cmd,cwd=ROOT,check=True)
    base=args.rebuild or not (BASE/"entry-summary.json").exists()
    if base:
        run([sys.executable,"scripts/audit-syllable-server-compile.py","--filebrowser-png"])
    browser=base or not (OUT/"result.json").exists()
    if browser: run([sys.executable,"scripts/syllable_apps.py"])
    prepare()
    provider=json.loads((OUT/"result.json").read_text())
    if not provider["linked"] or provider["missing"]: raise RuntimeError("missing FileBrowser providers")
    check(OUT/"FileBrowser-session.elf",provider["imageSha256"])
    if browser or not (DESK/"result.json").exists():
        run([sys.executable,"scripts/syllable_desktop.py"])
    record=json.loads((DESK/"result.json").read_text())
    if not record.get("linked") or record.get("browserBuild")!=sha(OUT/"result.json"):
        raise RuntimeError("stale desktop providers: run desktop-check")
    for name,digest in record["images"].items(): check(DESK/name,digest)
    run(["make",INITRD.relative_to(ROOT).as_posix(),"PYTHON="+Path(sys.executable).as_posix()])
    if INITRD.stat().st_size>16*1024*1024: raise RuntimeError("CaribeBootX initrd limit")
    runs=[]
    with tempfile.TemporaryDirectory(dir=BUILD) as t:
        disk=shutil.copyfile(ROOT/"hfsplus.img",Path(t)/"private.img")
        updater=[sys.executable,ROOT/"scripts/update-hfs-kernel.py",disk]
        run([*updater,KERNEL,"--allow-grow"])
        run([*updater,INITRD,"--path","/initrd.img","--allow-grow"])
        cases=[(1,"default"),(2,"default"),(2,str(SECURE))]
        for smp,bios in cases if args.matrix else [(args.smp,"default")]:
            name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"
            dest=report/name
            dest.mkdir(exist_ok=True)
            runs.append(dict(case=name,**session(disk,dest,smp,bios,args.live)))
            print(name,"PASS",flush=True)
    result.write_text(json.dumps({"result":"PASS","runs":runs,"kernel":sha(KERNEL),
                                  "boot":sha(BUILD/"caribe_rv32.elf"),"live":args.live,
                                  "secureFirmware":sha(SECURE) if args.matrix else None,
                                  "initrd":sha(INITRD),"build":record},indent=2)+"\n")


if __name__=="__main__":
    try: main()
    except Exception as exc:
        report=REPORT if "--matrix" in sys.argv else BUILD/("syllable-desktop-live" if "--live" in sys.argv else "syllable-desktop-dev")
        if report.exists():
            (report/"verification.json").write_text(json.dumps({"result":"FAIL","errorType":type(exc).__name__})+"\n")
        raise
