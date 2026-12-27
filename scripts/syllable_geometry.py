# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Real WndBorder resizing through virtio input, libsyllable and a live PTY."""
import re

from syllable_dock import verify_menu_actions
from syllable_spaces import menu
from syllable_studio import verify_session
from syllable_terminal import Keyboard,drive_session
from syllable_writer import ORACLE as MAIN,WORK,check_accounting

ORACLE=MAIN.with_name("geometry.json")
QUERY="echo $COLUMNS $LINES"
READ="cat Desktop/Work/tiny; echo"
FULL=(0,31,799,599)
TERM=(260,44,779,421)
SMALL=(260,44,619,313)
BROWSER=(20,185,528,595)
EDIT_MIN=(272,185,710,461)
EDIT_WIDE=(272,185,790,561)
BROWSER_MIN=(20,185,448,441)
BROWSER_WIDE=(20,185,528,591)


def exercise(v,expect,capture,serial):
    k=Keyboard(v)

    def action(fn,pattern):
        mark=len(serial)
        fn()
        expect(pattern,mark)

    def frame(fn,rect,name):
        coords=b",".join(str(x).encode() for x in rect)
        action(fn,rb"^\[AppServer\] frame acknowledged pid=\d+ border="+coords+rb"\r?\n")
        capture(name)

    def query(name):
        k.line(QUERY)
        capture(name)

    layout=rb"^\[FileBrowser\] layout generation=%d path=/home/guest/Desktop/Work icons=%d error=0"
    v.pointer(0,0)
    capture("desktop")
    query("columns")
    frame(lambda: v.click(730,55),FULL,"zoom")
    query("newsize")
    frame(lambda: v.click(750,42),TERM,"restore")
    query("after")
    frame(lambda: v.drag(778,420,-160,-108),SMALL,"small")
    query("changed")
    action(lambda: v.click(42,220,2),layout%(1,0))
    capture("work")
    frame(lambda: v.click(478,196),FULL,"workzoom")
    frame(lambda: v.click(750,42),BROWSER,"restored")
    menu(v,expect,capture,serial,109,"menu")
    expect(rb"^\[AEdit\] controller=\d+ .*path=\(new\)")
    capture("new")
    k.line("resized",False)
    capture("dirty")
    frame(lambda: v.drag(790,584,-200,-200),EDIT_MIN,"tiny")
    k.tap("s","ctrl")
    capture("narrow")
    action(lambda: k.line("test"),layout%(2,1))
    capture("saved")
    k.tap("s",("ctrl","shift"))
    capture("second")
    frame(lambda: v.drag(709,460,80,100),EDIT_WIDE,"wide")
    frame(lambda: v.drag(789,560,-80,-100),EDIT_MIN,"again")
    k.tap("esc")
    capture("cancel")
    action(lambda: v.click(282,197),rb"^\[AEdit\] window worker joined PASS")
    capture("closedEditor")
    frame(lambda: v.drag(527,594,-250,-250),BROWSER_MIN,"browserSmall")
    v.click(60,275)
    capture("selected")
    k.tap("f2")
    capture("rename")
    frame(lambda: v.drag(447,440,80,150),BROWSER_WIDE,"grown")
    frame(lambda: v.drag(527,590,-80,-150),BROWSER_MIN,"contract")
    action(lambda: k.line("tiny"),layout%(3,1))
    capture("moved")
    v.click(300,110)
    action(lambda: k.line(READ),rb"^\[linux-exec\] execve path=/bin/cat transactional commit")
    capture("cat")
    menu(v,expect,capture,serial,186,"quit")


def readback(uart,wait,serial):
    mark=len(serial)
    command=(f'if [[ ! -e {WORK}/test && -f {WORK}/tiny ]]; then '
             f'IFS= read -r line <{WORK}/tiny; echo "XNU_RESIZED=$line"; fi\n')
    uart.sendall(command.encode())
    end=wait(rb"bash-5\.3\$ ",mark,12)
    if re.findall(rb"^XNU_RESIZED=([^\r\n]*)\r?$",serial[mark:end.start()],re.M)!=[b"resized"]:
        raise RuntimeError("resized file contents or namespace changed")


def check_scanouts(frames,expected):
    pixels={name:obj["rgb"] for name,obj in frames.items()}
    if (pixels!=expected or len(pixels)!=31 or pixels["second"]!=pixels["again"] or
            pixels["work"]!=pixels["restored"] or len(set(pixels.values()))<28):
        raise RuntimeError("zoom, restored layout, live controls or shell scanout mismatch")


def ordered_steps(values,path):
    # InputNode may merge neighboring motion events, but cannot reverse or
    # skip the final drag point. A repeated endpoint is not a new size.
    index=0
    for value in values:
        while index<len(path) and path[index]!=value:
            index+=1
        if index==len(path): raise RuntimeError("invalid or out-of-order resize")
        index+=1
    if index!=len(path): raise RuntimeError("missing final resize")


def receipts(trace,pids,geometry):
    if set(pids)!={"SyllableSession","AppServer","Dock","Desktop","Terminal","FileBrowser","AEdit"}:
        raise RuntimeError("unexpected geometry clients")
    term,browser,editor=(pids[name] for name in ("Terminal","FileBrowser","AEdit"))
    def records(prefix):
        return [line for line in trace.splitlines() if line.startswith(prefix)]
    if (records(("[AppServer] rejected","[AppServer] border timeout")) or records("[AppServer] size limits ")!=[
            f"[AppServer] size limits pid={pid} min={minimum} max=800x600"
            for pid,minimum in ((term,"240x100"),(browser,"420x230"),(editor,"430x250"))]):
        raise RuntimeError("missing window limits or rejected window operation")
    if (records(("[AEdit] publish ","[FileBrowser] move "))!=[
            f"[AEdit] publish pid={editor} name=test bytes=7 replace=0 error=0",
            "[FileBrowser] move source=test target=tiny error=0"]):
        raise RuntimeError("lost resized Save or Rename")
    events=[]
    for line in records("[AppServer] frame acknowledged "):
        hit=re.fullmatch(r"\[AppServer\] frame acknowledged pid=(\d+) border=(\d+),(\d+),(\d+),(\d+)",line)
        if not hit: raise RuntimeError("malformed frame receipt")
        pid,*rect=map(int,hit.groups())
        events.append((pid,tuple(rect)))
    def step(pid,target,points=()):
        values=[]
        while events:
            owner,rect=events.pop(0)
            if owner!=pid: raise RuntimeError("wrong frame owner")
            values.append(rect)
            if rect==target: break
        path=[(*target[:2],*point) for point in points]+[target]
        ordered_steps(values,path)
    step(term,FULL)
    step(term,TERM)
    step(term,SMALL,[(739,394),(699,367),(659,340)])
    step(browser,FULL)
    step(browser,BROWSER)
    step(editor,EDIT_MIN,[(741,536),(710,486)])
    edit=[(730,486),(750,511),(770,536)]
    step(editor,EDIT_WIDE,edit)
    step(editor,EDIT_MIN,reversed(edit))
    step(browser,BROWSER_MIN,[(465,532),(448,470)])
    browse=[(468,478),(488,516),(508,553)]
    step(browser,BROWSER_WIDE,browse)
    step(browser,BROWSER_MIN,reversed(browse))
    if events: raise RuntimeError("extra border operations")
    initial=(64,20,512,352)
    if geometry[:3]!=[initial,(99,31,792,543),initial]:
        raise RuntimeError("initial, zoom or restored PTY size mismatch")
    ordered_steps(geometry[3:],[(59,19,472,325),(54,17,432,298),(49,15,392,271),(44,14,352,244)])


def session(disk,dest,smp,bios,live=False,*,compose=False):
    if live: raise ValueError("use --spaces --live")
    result,trace=drive_session(disk,dest,smp,bios,False,"Geometry",ORACLE,exercise,check_scanouts,
                               work=True,switcher=True,compose=compose,post_session=readback)
    verify_session(trace,result,live=True)
    verify_menu_actions(trace,("43534544","43534c47"))
    if ([(s["keys"],s["signal"]) for s in result["shells"]]!=[(len((QUERY+"\n")*4+READ+"\n"),1)] or
            [e["path"] for e in result["editors"]]!=["(new)"]):
        raise RuntimeError("unexpected shell input or editor")
    receipts(trace,result["pids"],result["shells"][0]["geometry"])
    check_accounting(result["baseline"],result["final"],False,expected_nodes=1,expected_bytes=7)
    if compose:
        from syllable_compose import verify_buffers
        result["privateBuffers"]=verify_buffers(trace,result["pids"],resize=True)
    return result
