# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Drag a real Work reference between two native Syllable applications."""
from functools import partial
import re
import time

from syllable_compose import verify_buffers
from syllable_dock import verify_menu_actions
from syllable_spaces import menu
from syllable_studio import verify_session
from syllable_terminal import Keyboard,drive_session
from syllable_writer import ORACLE as MAIN,WORK,check_accounting

ORACLE=MAIN.with_name("drop.json")
RACE=MAIN.with_name("drop-race.json")
SETUP=("cd Desktop/Work","echo Alpha >one.txt","echo Beta >two.txt")
READ="cat one.txt two.txt"
CHANGE="sleep 9; echo Later >one.txt"


def exercise(display,expect,capture,serial,*,race):
    keys=Keyboard(display)
    def action(trigger,pattern):
        mark=len(serial)
        trigger()
        expect(pattern,mark)

    def button(on):
        display.qmp.call("input-send-event",events=[
            {"type":"btn","data":{"down":on,"button":"left"}}])
        time.sleep(.2)

    def drag(x,name,dest=(660,394),*,cancel=False,hold=False):
        display.pointer(x,275)
        mark=len(serial)
        button(True)
        try:
            display.pointer(x+22,281)
            display.pointer(x+48,284)
            expect(rb"^\[drop\] source=\d+ valid=1 started=1",mark)
            display.pointer(*dest)
            if hold:
                capture("waiting")
                expect(rb"^\[FileBrowser\] version generation=1 inode=\d+ bytes=6",mark)
                capture("held")
            else: capture("drag"+name)
            if cancel: keys.tap("esc")
        finally:
            button(False)
        display.pointer(0,0)
        capture(name)

    display.pointer(0,0)
    capture("desktop")
    for cmd in SETUP: keys.line(cmd)
    capture("seed")
    action(lambda:display.click(42,220,2),rb"^\[FileBrowser\] layout generation=1 .*Work icons=2 error=0")
    capture("folder")
    menu(display,expect,capture,serial,109,"menu")
    expect(rb"^\[AEdit\] controller=\d+ .*path=\(new\)")
    capture("ready")
    if race:
        display.click(400,113)
        action(lambda:keys.line(CHANGE),rb"^\[linux-exec\] execve path=/bin/sleep transactional commit")
        drag(62,"stale",(660,486),hold=True)
        drag(62,"newer")
        keys.line("Now ",False)
        action(lambda:keys.tap("s","ctrl"),rb"^\[FileBrowser\] version generation=1 inode=\d+ bytes=10")
        capture("changed")
        drag(62,"reopen")
    else:
        drag(62,"cancel",cancel=True)
        drag(62,"outside",(722,137))
        drag(62,"first")
        keys.line("From ",False)
        capture("dirty")
        drag(107,"kept")
        action(lambda:keys.tap("s","ctrl"),rb"^\[FileBrowser\] version generation=1 inode=\d+ bytes=11")
        capture("saved")
        drag(107,"second")
        keys.tap("z","ctrl")
        capture("undo")
        keys.line("New ",False)
        action(lambda:keys.tap("s","ctrl"),rb"^\[FileBrowser\] version generation=1 inode=\d+ bytes=9")
        capture("next")
        display.click(405,115)
        action(lambda:keys.line(READ),rb"^\[linux-exec\] execve path=/bin/cat transactional commit")
        capture("cat")
    menu(display,expect,capture,serial,186,"quit")

def readback(uart,wait,serial,*,race):
    mark=len(serial)
    uart.sendall((f"IFS= read -r a <{WORK}/one.txt; IFS= read -r b <{WORK}/two.txt; "
                  'echo "DROPPED=$a:$b"\n').encode())
    end=wait(rb"bash-5\.3\$ ",mark,15)
    expected=b"Now Later:Beta" if race else b"From Alpha:New Beta"
    if re.findall(rb"^DROPPED=([^\r\n]*)\r?$",serial[mark:end.start()],re.M)!=[expected]:
        raise RuntimeError("wrong Work contents after drag")


def verify_route(trace,pids,race):
    if set(pids)!={"AppServer","SyllableSession","Dock","Desktop","FileBrowser","AEdit","Terminal"}:
        raise RuntimeError("unexpected clients during drag")
    controller,browser,editor=pids["SyllableSession"],pids["FileBrowser"],pids["AEdit"]
    start=f"[drop] source={browser} valid=1 started=1"
    end=f"[drop] release target={editor}"
    bindings=[f"[drop] bind session={controller} browser={browser}",
              f"[drop] bind session={controller} editor={editor}"]
    reads=re.findall(rf"^\[drop\] read editor={editor} inode=([1-9]\d*) bytes=\d+ error=\d+\r?$",trace,re.M)
    if len(reads)!=(3 if race else 2): raise RuntimeError("wrong number of reads")
    def read(i,n,error=0):
        return f"[drop] read editor={editor} inode={reads[i]} bytes={n} error={error}"
    def save(name,n):
        return f"[AEdit] publish pid={editor} name={name}.txt bytes={n} replace=1 error=0"
    if race:
        route=[start,end,read(0,6,116),start,end,read(1,6),save("one",10),start,end,read(2,10)]
        if reads[0]!=reads[1] or reads[2]==reads[1]:
            raise RuntimeError("expected same-inode write then atomic replacement")
    else:
        route=[start,"[drop] cancelled by Escape",start,start,end,read(0,6),start,end,
               save("one",11),start,end,read(1,5),save("two",9)]
        if reads[0]==reads[1]: raise RuntimeError("second file not opened")
    if ([s for s in trace.splitlines() if s.startswith(("[drop] ","[AEdit] publish "))]!=bindings+route or
            "[AEdit] drop completion delivery failed" in trace or
            trace.count("[FileBrowser] layout generation=")!=1):
        raise RuntimeError("wrong file, delivery, publication or unintended directory reload")
    versions=re.findall(r"^\[FileBrowser\] version generation=1 inode=(\d+) bytes=(\d+)\r?$",trace,re.M)
    if race:
        marker=f"[FileBrowser] version generation=1 inode={reads[0]} bytes=6"
        if ((reads[0],"6") not in versions or versions[-1]!=(reads[2],"10") or
                not trace.index(start)<trace.index(marker)<trace.index(end)):
            raise RuntimeError("the file did not change during the drag")
    elif ([int(n) for _,n in versions]!=[11,9] or len(set(reads+[i for i,_ in versions]))!=4 or
          trace.count("execve path=/bin/cat transactional commit")!=1):
        raise RuntimeError("missing per-file version update or external reader")
    return {"reads":list(map(int,reads)),"versions":versions,"events":route}

def check_scanouts(frames,expected,*,race):
    pixels={k:v["rgb"] for k,v in frames.items()}
    pairs=() if race else (("dragcancel","dragfirst"),("outside","cancel"),("second","undo"))
    if (pixels!=expected or len(pixels)!=(15 if race else 22) or
            len(set(pixels.values()))!=(15 if race else 19) or
            any(pixels[a]!=pixels[b] for a,b in pairs)):
        raise RuntimeError("unexpected drag, cancellation, editor or undo state")


def session(disk,dest,smp,bios,live=False,*,race=False):
    if live: raise ValueError("use graphical or compose to drag files interactively")
    dest.mkdir(exist_ok=True)
    result,trace=drive_session(disk,dest,smp,bios,False,"Work drag",RACE if race else ORACLE,
                                partial(exercise,race=race),partial(check_scanouts,race=race),
                                work=True,post_session=partial(readback,race=race),
                                switcher=True,compose=True)
    verify_session(trace,result,live=True)
    pids=result["pids"]
    verify_menu_actions(trace,("43534544","43534c47"))
    result["drop"]=verify_route(trace,pids,race)
    result["privateBuffers"]=verify_buffers(trace,pids)
    check_accounting(result["baseline"],result["final"],False,expected_nodes=2,expected_bytes=15 if race else 20)
    if ([(s["keys"],s["signal"]) for s in result["shells"]]!=[(84 if race else 75,1)] or
            [e["path"] for e in result["editors"]]!=["(new)"] or
            result["privateBuffers"]["pages"]!=629):
        raise RuntimeError("wrong editor, PTY or backing state during drag")
    return result
