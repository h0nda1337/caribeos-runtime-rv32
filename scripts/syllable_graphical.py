# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Graphical PID 1 boot from the private HFS+ system volume."""
import hashlib
import json
import plistlib
import re
import runpy
import shutil
import tempfile
import time
from pathlib import Path

from syllable_apps import sha
from syllable_compose import verify_buffers
from syllable_dock import session_receipt,verify_menu_actions
from syllable_panel import clock_change
from syllable_preferences import verify_preferences
from syllable_probe import boot_banner,resource_snapshot
from syllable_session import BUILD,ROOT,guest
from syllable_studio import verify_session
from syllable_terminal import Display,Keyboard
from syllable_writer import ORACLE as MAIN

PLIST="/com.apple.Boot.plist"
HFSPlusImage=runpy.run_path(str(ROOT/"scripts/update-hfs-kernel.py"))["HFSPlusImage"]


def boot_flags(smp):
    if smp not in (1,2): raise ValueError("only one or two harts")
    flags=["console=ttyS0","loglevel=7","BOOT=caribe","kernel=/kernel.elf","initrd=/initrd.img"]
    if smp==2: flags+=["smp-start","smp-gate-f"]
    flags+=["native-threads","native-futex","native-heap","native-pty","native-exec-pool",
            "native-desktop","native-work","process-gate-11","native-surfaces","cbx-blk-summary"]
    result=" ".join(flags)
    if len(result.encode("ascii"))>=256: raise RuntimeError("CBX command line too long")
    return result


def read_file(volume,name):
    entry=volume.find_file(name)
    fork=volume.fork_from(entry["node"],entry["data_off"]+volume.FILE_DATA_FORK_OFF)
    return bytes(volume.read_fork(fork,0,fork.size))


def configure_plist(disk,smp):
    disk=Path(disk).resolve()
    if not disk.is_relative_to(BUILD.resolve()) or disk.samefile(ROOT/"hfsplus.img"):
        raise ValueError("expected a private build image")
    flags=boot_flags(smp)
    volume=HFSPlusImage(disk)
    try:
        volume.mount()
        config=plistlib.loads(read_file(volume,PLIST))
        config["Kernel Flags"]=flags
        volume.replace_file(PLIST,plistlib.dumps(config,fmt=plistlib.FMT_XML))
    finally:
        volume.close()
    volume=HFSPlusImage(disk,read_only=True)
    try:
        volume.mount()
        if plistlib.loads(read_file(volume,PLIST))!=config:
            raise RuntimeError("CBX configuration readback failed")
    finally:
        volume.close()
    return flags


DATE="2026-12-26T12:30:00"
ORACLE=MAIN.with_name("graphical.json")
COMMAND="echo $BASH_VERSION; uname -a; tty"
READY="[startup] PID1 console ready"
LAUNCH="[startup] PID1 session=syllable startup=desktop"
REAP="[startup] PID1 reaped desktop pid=2 status=0 signal=0 foreground=1"
CLEAN="[session] all clients reaped, shared areas back to baseline PASS"


def verify_boot(trace,smp,*,fallback=None,manual_sessions=0):
    def once(marker):
        if marker==CLEAN and manual_sessions:
            if prefix.count(CLEAN)!=1 or console.count(CLEAN)!=manual_sessions:
                raise RuntimeError("wrong desktop exit count before or after PID 1 handback")
            return prefix.index(CLEAN)
        if trace.count(marker)!=1: raise RuntimeError("missing or repeated: "+marker)
        return trace.index(marker)
    if any(word in trace for word in ("[DTB] bootargs=","SESSION_STATUS=","[process-gate-11] FAIL",
                                       "panic(cpu","fatal user signal","unexpected trap","fork setup FAIL")):
        raise RuntimeError("unexpected host command line, shell launcher or boot fault")
    flags=re.findall(r"^\[Boot.plist\] flags=([^\r\n]*)\r?$",trace,re.M)
    if flags!=[boot_flags(smp)]: raise RuntimeError("wrong on-disk boot profile")
    markers=["MMU Sv32 activa","[CaribeBootX] HFS+ native boot via virtio-blk",
             "[Boot.plist] kernel=/kernel.elf","[Boot.plist] initrd=/initrd.img",
             "[boot] cargando /kernel.elf","[boot] initrd cargado /initrd.img",
             "[boot-report] bootloader CaribeBootX v=2","[linux-exec] pooled image slots=16 frames=3840",
             "execve path=/sbin/interactive-init transactional commit pid=1 generation=1",
             "PID 1 interactive init started tty=1 pgid=1 sid=1 PASS"]
    startup=[line for line in trace.splitlines() if line.startswith("[startup] ")]
    if fallback:
        if any(key in trace for key in ("[AppServer] ","[session] started ","execve path=/bin/caribe-session ")):
            raise RuntimeError("session started on a recovery boot")
        markers.append(fallback)
    else:
        markers.extend([LAUNCH,"child pid=2 parent=1 affinity=cpu0",
                        "execve path=/bin/caribe-session transactional commit pid=2 generation=1",
                        "execve path=/bin/SyllableSession transactional commit pid=2 generation=2",
                        "[Terminal] PTY master child=7 sid=pgid=child",
                        CLEAN,REAP])
    markers.extend([READY,"CaribeOS login shell"])
    prefix,console=trace.split(READY) if trace.count(READY)==1 else ("","")
    if not prefix or "bash-5.3$ " in prefix:
        raise RuntimeError("missing handback or early console shell")
    first=re.search(r"execve path=/bin/(\S+) transactional commit pid=(\d+) ",prefix)
    if (fallback and first) or (not fallback and (not first or first.groups()!=("caribe-session","2"))):
        raise RuntimeError("PID 1 did not use the requested boot path")
    proof=re.findall(r"^GRAPHICAL_CONSOLE=(\d+):5\.3\.5\(1\)-release\r?$",console,re.M)
    if len(proof)!=1: raise RuntimeError("console did not execute Bash builtins")
    pid=int(proof[0])
    if (fallback and pid!=2) or (not fallback and pid<=7):
        raise RuntimeError("wrong console PID")
    markers.extend([f"child pid={pid} parent=1 affinity=cpu0",
                    f"execve path=/bin/bash transactional commit pid={pid} generation=1",
                    f"GRAPHICAL_CONSOLE={pid}:","[startup] Bash exited status=0 and PID1 reaped pid=",
                    "[process-gate-11] Gate 11 persistent interactive Bash PASS"])
    order=[once(m) for m in markers]
    expected=([fallback] if fallback else [LAUNCH,REAP])+[READY,
              f"[startup] Bash exited status=0 and PID1 reaped pid={pid} PASS"]
    if startup!=expected or order!=sorted(order):
        raise RuntimeError("out-of-order PID 1 handoff, session or reap")
    return pid


def console_recovery(uart,wait,serial,mark,*,workflow=False):
    # This is the first host write to the UART, after PID 1 took the console back.
    wait(rb"bash-5\.3\$ ",mark,25)
    if workflow:
        from syllable_drop import readback
        readback(uart,wait,serial,race=False)
    after=resource_snapshot(uart,wait,serial,full=True)
    if (any(after[k] for k in ("memfds","memfd_pages","memfd_views","work_open")) or
            after["process_entries"]!=2 or after["process_created"]!=after["process_reaped"]+2 or
            after["process_removed"]!=after["process_reaped"] or after["fd_refs"]!=8 or after["ofds"]!=4):
        raise RuntimeError("live resource or orphan after graphical handback")
    uart.sendall(b'echo "GRAPHICAL_CONSOLE=$$:$BASH_VERSION"; exit 0\n')
    wait(rb"^\[process-gate-11\] Gate 11 persistent interactive Bash PASS",mark,15)
    return after


def exercise(display,wait,dest):
    expected=json.loads(ORACLE.read_text())["sha256"]
    frames={}
    def shot(name):
        if name in ("screen","tick"):
            image=display.capture(name)
            digest=hashlib.sha256(image.tobytes()).hexdigest()
        else:
            image,digest=display.stable(name,expected[name])
        frames[name]={"png":sha(dest/(name+".png")),"rgb":digest}
        return image

    display.pointer(0,0)
    time.sleep(1)
    first=shot("screen")
    time.sleep(1)
    clock_change(first,shot("tick"),seconds=True)
    display.click(737,15)
    display.pointer(0,0)
    shot("date")
    keys=Keyboard(display)
    keys.line(COMMAND)
    wait(rb"^\[linux-exec\] execve path=/bin/tty transactional commit")
    shot("bash")
    keys.line("exit 0")
    wait(rb"^\[session\] reaped Terminal pid=6 exit=0")
    shot("closed")
    display.click(42,220,2)
    wait(rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0")
    shot("work")
    display.click(707,480,button="right")
    wait(rb"^\[prefs\] ready pid=\d+")
    shot("prefs")
    display.click(15,15)
    wait(rb"^\[menu\] opened by application controller")
    shot("menu")
    display.click(45,186)
    return frames


WORK_ORACLE=MAIN.with_name("graphical-work.json")


def exercise_work(display,wait,serial,dest):
    from syllable_drop import exercise as drag
    expected=json.loads(WORK_ORACLE.read_text())["sha256"]
    frames={}
    def shot(name):
        _,rgb=display.stable(name,expected[name])
        frames[name]={"png":sha(dest/(name+".png")),"rgb":rgb}

    # Switch the live Dock clock to its date view for exact scanout checks.
    time.sleep(1)
    display.click(737,15)
    drag(display,wait,shot,serial,race=False)
    if set(frames)!=set(expected): raise RuntimeError("incomplete graphical Work run")
    return frames


def verify_work(text,result,after):
    from syllable_drop import READ,SETUP,verify_route
    pids=result["pids"]
    actions=verify_route(text,pids,False)
    verify_menu_actions(text,("43534544","43534c47"))
    before,_,console=text.partition(READY)
    forks="child pid=10 parent=7 affinity=cpu0"
    command="execve path=/bin/cat transactional commit pid=10 generation=1 "
    prompts=re.findall(r"^DROPPED=([^\r\n]*)\r?$",console,re.M)
    if (pids!={"SyllableSession":2,"AppServer":3,"Dock":4,"Desktop":5,"Terminal":6,
               "FileBrowser":8,"AEdit":9} or
            any(s in before for s in (*SETUP,READ,"CaribeOS:~$","DROPPED=")) or
            before.count(forks)!=1 or before.count(command)!=1 or before.index(forks)>before.index(command)
            or prompts!=["From Alpha:New Beta"] or result["consolePid"]!=11
            or [(s["owner"],s["pid"],s["keys"],s["signal"]) for s in result["shells"]]!=[(6,7,75,1)]
            or [e["path"] for e in result["editors"]]!=["(new)"]
            or result["privateBuffers"]["pages"]!=629 or result["privateBuffers"]["rasters"]!=3
            or (after["work_nodes"],after["work_bytes"],after["work_open"])!=(2,20,0)
            or after["image_loans"] or not after["image_loans_peak"]):
        raise RuntimeError("wrong GUI edit, PTY read, console handback or resource balance")
    return actions


def desktop(disk,dest,smp,bios,live,*,workflow=False):
    if workflow and live: raise ValueError("automated workflow requires a headless guest")
    display=Display(dest)
    frames={}
    with guest(disk,smp,bios,dest,display,visible=live,on_disk=True,
               rtc_base=None if live else DATE) as (uart,wait,serial):
        display.qmp=display.open(display.port)
        try:
            started=wait(rb"^\[Terminal\] PTY master child=\d+ sid=pgid=child|^\[startup\] PID1 console ready")
            if started[0].startswith(b"[startup]"): raise RuntimeError("unexpected fallback")
            if live:
                print("PID 1 started Syllable. Quit in the Dock to return to PID 1.",flush=True)
            elif workflow:
                frames=exercise_work(display,wait,serial,dest)
            else:
                frames=exercise(display,wait,dest)
            end=wait(rb"^\[startup\] PID1 console ready",started.end(),86400 if live else 45)
            after=console_recovery(uart,wait,serial,end.end(),workflow=workflow)
        except Exception:
            if not live:
                try: display.capture("failed")
                except Exception as exc: print("diagnostic:",exc,flush=True)
            raise
    text=serial.decode(errors="replace")
    result=session_receipt(serial,smp,bios!="default",live=True,tasks=True,expanded=True,graphical=True)
    result["consolePid"]=verify_boot(text,smp)
    verify_session(text,result,live=True)
    pids=result["pids"]
    result["preferences"]=verify_preferences(text,pids,live=True)
    result["privateBuffers"]=verify_buffers(text,pids,live=True)
    if workflow:
        result["drop"]=verify_work(text,result,after)
    elif not live:
        verify_menu_actions(text,("43534c47",))
        if (set(pids)!={"SyllableSession","AppServer","Dock","Desktop","FileBrowser","DesktopPrefs","Terminal"}
                or [(s["pid"],s["keys"],s["signal"],s["exit"]) for s in result["shells"]]!=[(7,len(COMMAND)+8,0,0)]
                or result["privateBuffers"]["pages"]!=551 or result["privateBuffers"]["rasters"]!=3
                or any(s in text for s in (COMMAND,"/dev/pts/0","CaribeOS:~$"))
                or after["work_nodes"] or after["work_bytes"]):
            raise RuntimeError("desktop input, PTY, images or memory mismatch")
        for name,pid in (("uname",8),("tty",9)):
            if (text.count(f"child pid={pid} parent=7 affinity=cpu0")!=1 or
                    text.count(f"execve path=/bin/{name} transactional commit pid={pid} generation=1 ")!=1):
                raise RuntimeError("command did not run from the guest PTY: "+name)
    return dict(result,final=after,serialSha256=sha(dest/"serial.txt"),frames=frames)


def session(disk,dest,smp,bios,live=False,*,workflow=False):
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        private=shutil.copyfile(disk,Path(tmp)/"graphical.img")
        flags=configure_plist(private,smp)
        digest=sha(private)
        result=desktop(private,dest,smp,bios,live,workflow=workflow)
        if sha(private)!=digest: raise RuntimeError("QEMU changed the system volume")
        return dict(result,diskSha256=digest,flags=flags)



CONF="etc/caribe/session.conf"
DESKTOP_CONF=b"session=syllable\nstartup=desktop\n"
RECOVERY={
    "console":({CONF:b"session=syllable\nstartup=console\n"},"[startup] configured console"),
    "invalid":({CONF:DESKTOP_CONF+b"startup=console\n"},"[startup] invalid configuration; using console"),
    "missing":({"bin/DesktopPrefs":None},"[startup] missing /bin/DesktopPrefs; using console")
}


def fixture(source,target,overrides):
    """Re-encode a private newc archive, never relying on duplicate name resolution."""
    newc=runpy.run_path(str(ROOT/"scripts/make-newc-initrd.py"))
    align=newc["align4"]
    data=source.read_bytes()
    offset=0
    output=bytearray()
    seen=set()
    while offset<len(data):
        head=data[offset:offset+110]
        if len(head)!=110 or head[:6]!=b"070701": raise ValueError("expected newc header")
        fields=[int(head[n:n+8],16) for n in range(6,110,8)]
        ino,mode,size,length=fields[0],fields[1],fields[6],fields[11]
        start=offset+110
        pos=align(start+length)
        name=data[start:start+length-1].decode("utf-8")
        end=pos+size
        if (length<2 or end>len(data) or data[start+length-1] or name in seen
                or newc["newc_header"](name,data[pos:end],mode,ino)!=head):
            raise ValueError("unexpected or duplicate newc entry")
        if name==CONF and data[pos:end]!=DESKTOP_CONF: raise ValueError("wrong graphical configuration")
        seen.add(name)
        body=overrides.get(name,data[pos:end])
        if body is not None: newc["append_entry"](output,name,body,mode,ino)
        offset=align(end)
        if name=="TRAILER!!!": break
    if (offset!=len(data) or "TRAILER!!!" not in seen or CONF not in seen or not overrides.keys()<=seen
            or "TRAILER!!!" in overrides or len(output)>16*1024*1024):
        raise ValueError("incomplete graphical initrd")
    target.write_bytes(output)


def recover(kernel,initrd,dest,smp,bios,name):
    from syllable_session import private_disk
    overrides,expected=RECOVERY[name]
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        image=Path(tmp)/"recovery.img"
        fixture(initrd,image,overrides)
        digest=sha(image)
        with private_disk(kernel,image) as disk:
            flags=configure_plist(disk,smp)
            original=sha(disk)
            with guest(disk,smp,bios,dest,Display(dest),on_disk=True) as (uart,wait,serial):
                end=wait(rb"^\[startup\] PID1 console ready",seconds=18)
                after=console_recovery(uart,wait,serial,end.end())
            if sha(disk)!=original: raise RuntimeError("changed recovery medium")
    firmware=boot_banner(serial,name,smp,bios)
    pid=verify_boot(serial.decode(errors="replace"),smp,fallback=expected)
    return dict(reason=expected,consolePid=pid,initrd=digest,firmware=firmware,flags=flags,
                serialSha256=sha(dest/"serial.txt"),final=after)



def keep_disk(disk,run,kernel,initrd):
    """Keep only the exact HFS+ image exercised by QEMU, outside Git."""
    smp=run["smp"]
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        image=shutil.copyfile(disk,Path(tmp)/"graphical.img")
        configure_plist(image,smp)
        digest=sha(image)
        if digest!=run["diskSha256"]: raise RuntimeError("not the volume booted by the runner")
        volume=HFSPlusImage(image,read_only=True)
        try:
            volume.mount()
            for path,source in (("/kernel.elf",kernel),("/initrd.img",initrd)):
                if hashlib.sha256(read_file(volume,path)).hexdigest()!=sha(source):
                    raise RuntimeError("wrong system file: "+path)
        finally:
            volume.close()
        name=f"caribeos-graphical-smp{smp}-{digest[:12]}.img"
        target=BUILD/name
        if target.exists():
            if target.is_symlink() or sha(target)!=digest: raise RuntimeError("local disk conflict")
        else:
            image.rename(target)
    print("Local HFS+ image:",target,flush=True)
    return target.name
