# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""FileBrowser -> AEdit -> AppServer clipboard -> a fresh editor process."""
import re
from syllable_terminal import Keyboard, ORACLE as TERMINAL_ORACLE, drive_session, verify_shells
from syllable_dock import verify_menu_actions

ORACLE=TERMINAL_ORACLE.with_name("studio-scanouts.json")


def exercise(display,expect,capture,serial):
    keys=Keyboard(display)
    def select(y,pattern,name):
        mark=len(serial)
        display.click(15,15)
        expect(rb"^\[menu\] opened by application controller",mark)
        capture(name)
        display.click(45,y)
        expect(rb"^\[menu\] window worker joined PASS",mark)
        expect(pattern,mark)

    def open_icon(x,y,pattern):
        mark=len(serial)
        display.click(x,y,2)
        expect(pattern,mark)

    def close(x,y,app):
        mark=len(serial)
        display.click(x,y)
        expect(rb"^\[session\] reaped "+app+rb" pid=\d+ exit=0",mark)

    def shortcut(key,name,pattern=None):
        mark=len(serial)
        keys.tap(key,"ctrl")
        if pattern: expect(pattern,mark)
        capture(name)

    display.pointer(0,0)
    capture("initial")
    keys.line("echo $BASH_VERSION")
    for tool in ("uname -m","tty"):
        mark=len(serial)
        keys.line(tool)
        expect(rb"^\[linux-exec\] execve path=/bin/"+tool.split()[0].encode()+rb" transactional commit",mark)
    capture("console")
    select(47,rb"^\[FileBrowser\] layout generation=1 path=/usr icons=2 error=0","menu")
    capture("browser")
    open_icon(106,276,rb"^\[FileBrowser\] layout generation=2 path=/usr/lib icons=3 error=0")
    capture("library")
    open_icon(209,277,rb"^\[AEdit\] controller=\d+ worker=\d+ bytes=65 path=/usr/lib/caribe.note")
    capture("note")
    shortcut("a","selection")
    shortcut("c","copy",rb"^\[clipboard\] set owner=\d+ bytes=65")
    close(283,196,b"AEdit")
    capture("afterCopy")

    select(109,rb"^\[AEdit\] controller=\d+ worker=\d+ bytes=0 path=\(new\)","newMenu")
    capture("new")
    shortcut("v","paste",rb"^\[clipboard\] get owner=\d+ message=\d+")
    shortcut("z","undo")
    shortcut("y","redo")
    keys.line("")
    keys.line("CaribeOS RV32IMACSU")
    keys.line("Syllable Desktop",False)
    capture("edited")
    mark=len(serial)
    display.click(379,217)
    expect(rb"^\[menu\] opened by application controller",mark)
    capture("editMenu")
    display.click(403,322)
    expect(rb"^\[menu\] window worker joined PASS",mark)
    capture("all")
    shortcut("x","cut",rb"^\[clipboard\] set owner=\d+ bytes=\d+")
    shortcut("v","restored",rb"^\[clipboard\] get owner=\d+ message=\d+")
    mark=len(serial)
    display.click(706,196)
    expect(rb"^\[tasks\] update target=\d+ visible=0 minimized=1",mark)
    capture("minimized")
    display.click(105,15)
    expect(rb"^\[tasks\] activate target=\d+ owner=\d+ restore=1 visible=1",mark)
    capture("raised")
    close(283,196,b"AEdit")
    close(30,196,b"FileBrowser")
    capture("consoleAgain")

    open_icon(41,140,rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Documents icons=2 error=0")
    capture("documents")
    open_icon(151,277,rb"^\[session\] declined unsupported document")
    capture("declined")
    open_icon(67,277,rb"^\[AEdit\] controller=\d+ worker=\d+ bytes=\d+ path=/home/guest/Desktop/Documents/LICENSE")
    capture("license")
    keys.tap("down")
    keys.tap("down")
    capture("line")
    keys.tap("end")
    capture("right")
    keys.tap("home")
    capture("left")
    shortcut("end","bottom")
    shortcut("home","top")
    select(186,rb"^\[session\] stop AEdit pid=\d+ via M_QUIT","quit")


def verify_editors(trace,pids,live=False):
    owners=[pid for name,pid in pids.items() if name.split(":")[0]=="AEdit"]
    bindings=re.findall(r"^\[AEdit\] controller=(\d+) worker=(\d+) bytes=(\d+) path=([^\r\n]+)\r?$",trace,re.M)
    editors=[dict(pid=int(pid),worker=int(tid),bytes=int(size),path=path) for pid,tid,size,path in bindings]
    workers={e["worker"] for e in editors}
    if ([e["pid"] for e in editors]!=owners or len(workers)!=len(owners) or
            any(not 0x40000000<=tid<0x80000000 for tid in workers) or
            any(e["bytes"]>4096 for e in editors) or
            trace.count("[AEdit] window worker joined PASS")!=len(owners) or
            any(m in trace for m in ("Clipboard: read failed","Clipboard: write failed","[AEdit] load failed"))):
        raise RuntimeError("unmatched editor process or failed clipboard")
    if live: return editors
    if [(e["path"],e["bytes"]) for e in editors]!=[
            ("/usr/lib/caribe.note",65),("(new)",0),("/home/guest/Desktop/Documents/LICENSE",1275)]:
        raise RuntimeError("incorrect editor documents")
    first,second,last=owners
    wanted=[f"[clipboard] set owner={first} bytes=65",
            f"[session] reaped AEdit pid={first} exit=0",
            f"[session] started AEdit pid={second}",
            f"[clipboard] get owner={second} message=136",
            f"[clipboard] set owner={second} bytes=102",
            f"[clipboard] get owner={second} message=173",
            f"[session] reaped AEdit pid={second} exit=0",
            "[session] declined unsupported document",
            f"[session] started AEdit pid={last}",
            f"[session] stop AEdit pid={last} via M_QUIT",
            f"[session] reaped AEdit pid={last} exit=0"]
    if [line for line in trace.splitlines() if line.startswith("[clipboard] ") or line in wanted]!=wanted:
        raise RuntimeError("wrong clipboard owner, document admission or lifecycle")
    return editors


def verify_session(trace,result,live):
    shells=verify_shells(trace,result["pids"],live=True)
    editors=verify_editors(trace,result["pids"],live)
    if {s["worker"] for s in shells}&{e["worker"] for e in editors}:
        raise RuntimeError("aliased terminal and editor workers")
    if not live:
        verify_menu_actions(trace,("43534f50","43534544",None,"43534c47"))
        if len(shells)!=1 or shells[0]["signal"]!=1 or shells[0]["keys"]!=32 or result["menus"]!=4:
            raise RuntimeError("incomplete native terminal or menu sequence")
        targets=re.findall(r"^\[tasks\] add target=(\d+) visible=1 minimized=0\r?$",trace,re.M)
        removed=re.findall(r"^\[tasks\] remove target=(\d+) visible=0 minimized=0\r?$",trace,re.M)
        if len(set(targets))!=6 or len(targets)!=6 or sorted(targets)!=sorted(removed):
            raise RuntimeError("unmatched Studio windows")
        active=re.findall(r"^\[tasks\] activate target=(\d+) owner=(\d+) restore=1 visible=1\r?$",trace,re.M)
        if active!=[(targets[3],str(editors[1]["pid"]))]:
            raise RuntimeError("wrong restored editor")
        result["taskTargets"]=list(map(int,targets))
    result.update(editors=editors,shells=shells)
    return result


def check_scanouts(frames,expected):
    if {k:v["rgb"] for k,v in frames.items()}!=expected:
        raise RuntimeError("unexpected studio scanout")
    for a,b in (("selection","copy"),("paste","redo"),("undo","cut"),("edited","restored"),
                ("restored","raised"),("console","consoleAgain"),("license","top"),("line","left")):
        if frames[a]["rgb"]!=frames[b]["rgb"]:
            raise RuntimeError("not restored: "+a)
    for a,b in (("selection","note"),("paste","undo"),("edited","all"),("line","right"),("license","bottom")):
        if frames[a]["rgb"]==frames[b]["rgb"]:
            raise RuntimeError("missing visual change: "+a)


def session(disk,dest,smp,bios,live=False):
    result,trace=drive_session(disk,dest,smp,bios,live,"Studio",ORACLE,exercise,check_scanouts)
    return verify_session(trace,result,live)
