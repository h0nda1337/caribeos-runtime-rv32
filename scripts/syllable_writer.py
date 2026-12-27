# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Native Work interoperability: AEdit, FileBrowser, the PTY and a separate shell."""
import re

from syllable_apps import ROOT
from syllable_dock import verify_menu_actions
from syllable_studio import verify_session
from syllable_terminal import Keyboard, drive_session

ORACLE=ROOT/"docs/evidence/syllable-work-20261227/writer-scanouts.json"
WORK="/home/guest/Desktop/Work"
SHELL=("cd Desktop/Work","cat demo.txt; echo","echo external > demo.txt","cat demo.txt; cat copy.txt",
       "echo Ready > shell.txt")


def exercise(display,expect,capture,serial):
    keys=Keyboard(display)

    def action(trigger,pattern):
        mark=len(serial)
        trigger()
        expect(pattern,mark)

    def click(x,y,pattern,count=1):
        action(lambda: display.click(x,y,count),pattern)

    def menu(y,name):
        click(15,15,rb"^\[menu\] opened by application controller")
        capture(name)
        click(45,y,rb"^\[menu\] window worker joined PASS")

    def publication(trigger,error):
        action(trigger,rb"^\[AEdit\] publish .+ error="+str(error).encode()+rb"\r?\n")

    display.pointer(0,0)
    capture("desktop")
    menu(109,"menu")
    expect(rb"^\[AEdit\] controller=\d+ worker=\d+ bytes=0 path=\(new\)")
    capture("new")
    keys.line("Notes from XNU")
    keys.line("Syllable Desktop",False)
    capture("edit")
    keys.tap("s","ctrl")
    capture("saveas")
    keys.line("demo.txt",False)
    capture("named")
    publication(lambda: display.click(677,543),0)
    capture("done")
    reaped=rb"^\[session\] reaped AEdit pid=\d+ exit=0"
    click(283,196,reaped)
    capture("dismissed")

    layout=rb"^\[FileBrowser\] layout generation=%d path=/home/guest/Desktop/Work icons=%d error=0"
    click(42,220,layout%(1,1),2)
    capture("work")
    click(80,276,rb"^\[AEdit\] controller=\d+ worker=\d+ bytes=31 path=/home/guest/Desktop/Work/demo\.txt",2)
    capture("reopened")
    keys.tap("end","ctrl")
    keys.tap("ret")
    keys.line("Bash and AEdit",False)
    publication(lambda: keys.tap("s","ctrl"),0)
    capture("updated")

    display.click(407,119)
    keys.line(SHELL[0])
    cat=rb"^\[linux-exec\] execve path=/bin/cat transactional commit"
    action(lambda: keys.line(SHELL[1]),cat)
    capture("bash")
    keys.line(SHELL[2])
    capture("external")
    display.click(560,481)
    keys.tap("end","ctrl")
    keys.tap("ret")
    capture("dirty")
    publication(lambda: keys.tap("s","ctrl"),116)  # ESTALE: the shell won.
    capture("conflict")
    publication(lambda: keys.tap("ret"),17)  # EEXIST: Save As cannot overwrite.
    capture("exists")
    keys.tap("a","ctrl")
    publication(lambda: keys.line("copy.txt"),0)
    expect(layout%(2,2))
    capture("copied")
    keys.line("unsaved",False)
    display.click(283,196)
    capture("prompt")
    keys.tap("esc")
    capture("cancelled")
    display.click(283,196)
    capture("again")
    click(602,543,reaped)
    capture("discarded")
    click(126,227,layout%(3,2))
    capture("refreshed")
    display.click(407,119)
    action(lambda: keys.line(SHELL[3]),cat)
    capture("final")
    action(lambda: keys.line(SHELL[4]),layout%(4,3))
    capture("shell")
    click(89,225,rb"^\[FileBrowser\] layout generation=5 path=/home/guest/Desktop icons=3 error=0")
    capture("parent")
    menu(186,"quit")


def readback(uart,wait,serial):
    # This is the original console Bash, not Terminal's shell. No GUI client
    # is still alive, and read is a builtin (no extra helper processes).
    for name,lines in (("demo.txt",["external"]),
                       ("copy.txt",["Notes from XNU","Syllable Desktop","Bash and AEdit"]),
                       ("shell.txt",["Ready"])):
        mark=len(serial)
        command=f'while IFS= read -r l; do echo "XNU_LINE $l"; done <{WORK}/{name}\n'
        uart.sendall(command.encode())
        end=wait(rb"bash-5\.3\$ ",mark,12)
        found=re.findall(rb"^XNU_LINE ([^\r\n]*)\r?$",serial[mark:end.start()],re.M)
        if found!=[line.encode() for line in lines]:
            raise RuntimeError("incorrect console readback: "+name)


def check_scanouts(frames,expected):
    pixels={name:entry["rgb"] for name,entry in frames.items()}
    if pixels!=expected or len(pixels)!=27:
        raise RuntimeError("unexpected Work scanouts")
    if pixels["desktop"]!=pixels["dismissed"] or pixels["prompt"]!=pixels["again"]:
        raise RuntimeError("window or prompt not restored")
    if len(set(pixels.values()))!=len(pixels)-2:
        raise RuntimeError("unchanged Work screen")


def check_accounting(before,after,live,*,expected_bytes=62,expected_nodes=3):
    def work(snapshot):
        return tuple(snapshot.get(k) for k in ("work_nodes","work_open","work_bytes"))
    if (work(before)!=(0,0,0) or after.get("work_open")!=0 or
            (not live and work(after)!=(expected_nodes,0,expected_bytes))):
        raise RuntimeError("Work node, byte or open-file mismatch")
    for key in ("fd_refs","ofds","pipes","process_live","zombies","memfds","memfd_views","memfd_pages"):
        if before[key]!=after[key]:
            raise RuntimeError("unbalanced resource: "+key)
    def delta(key): return after[key]-before[key]
    if (delta("ofd_alloc")!=delta("ofd_free") or
            delta("ofd_retain")+delta("ofd_alloc")!=delta("ofd_release") or
            delta("pmap_created")!=delta("pmap_destroyed") or
            len({delta("process_"+key) for key in ("created","removed","exited","reaped")})!=1):
        raise RuntimeError("unbalanced process, descriptor or address space")


def receipts(trace,editors,shells):
    if [(e["path"],e["bytes"]) for e in editors]!=[("(new)",0),(WORK+"/demo.txt",31)]:
        raise RuntimeError("AEdit did not reopen the published document")
    first,second=(e["pid"] for e in editors)
    expected=[(first,"demo.txt",31,0,0),(second,"demo.txt",46,1,0),
              (second,"demo.txt",47,1,116),(second,"demo.txt",47,0,17),(second,"copy.txt",47,0,0)]
    saved=[f"[AEdit] publish pid={pid} name={name} bytes={size} replace={replace} error={error}"
           for pid,name,size,replace,error in expected]
    lines=trace.splitlines()
    if [line for line in lines if line.startswith("[AEdit] publish")]!=saved:
        raise RuntimeError("unexpected document publication sequence")
    def snapshot(gen,names,folder=WORK,kind="f"):
        return [*(f"[FileBrowser] entry generation={gen} type={kind} name={name}" for name in names),
                f"[FileBrowser] layout generation={gen} path={folder} icons={len(names)} error=0"]
    pair=["copy.txt","demo.txt"]
    files=["[FileBrowser] watch armed generation=1",*snapshot(1,["demo.txt"]),
           "[FileBrowser] watch changed generation=1 records=1 overflow=0",*snapshot(2,pair),
           *snapshot(3,pair),  # Explicit reload while already up to date.
           "[FileBrowser] watch changed generation=3 records=1 overflow=0",*snapshot(4,[*pair,"shell.txt"]),
           "[FileBrowser] watch detached generation=4",
           *snapshot(5,["CaribeOS","Documents","Work"],WORK.rsplit("/",1)[0],"d")]
    if [line for line in lines if line.startswith(("[FileBrowser] watch","[FileBrowser] entry",
                                                  "[FileBrowser] layout"))]!=files:
        raise RuntimeError("FileBrowser notification or snapshot mismatch")
    if (len(shells)!=1 or shells[0]["keys"]!=sum(len(cmd)+1 for cmd in SHELL) or shells[0]["signal"]!=1 or
            trace.count("[linux-exec] execve path=/bin/cat transactional commit")!=3):
        raise RuntimeError("incomplete PTY round trip")
    verify_menu_actions(trace,("43534544","43534c47"))
    return [dict(pid=p,name=n,bytes=s,replace=bool(r),error=e) for p,n,s,r,e in expected]


def session(disk,dest,smp,bios,live=False):
    result,trace=drive_session(disk,dest,smp,bios,live,"Writer (Work is RAM only)",ORACLE,exercise,
                               check_scanouts,work=True,post_session=readback)
    verify_session(trace,result,live=True)
    check_accounting(result["baseline"],result["final"],live)
    if not live:
        result["publications"]=receipts(trace,result["editors"],result["shells"])
    return result
