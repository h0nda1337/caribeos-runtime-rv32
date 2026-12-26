# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Syllable DockClock over the native thread ABI, with live PTY focus."""
import re
import time
from PIL import ImageChops

from syllable_dock import verify_menu_actions
from syllable_terminal import Keyboard, drive_session
from syllable_studio import ORACLE as STUDIO_ORACLE, verify_session

ORACLE=STUDIO_ORACLE.with_name("panel-scanouts.json")
BASE="2024-02-29T12:45:10"
SAMPLES=tuple("transition%d"%n for n in range(8))
DYNAMIC={"tick","tock","again","note",*SAMPLES}


def clock_change(first,second,*,seconds=False):
    box=ImageChops.difference(first,second).getbbox()
    if not box or box[0]<650 or box[2]>800 or box[1]<0 or box[3]>30:
        raise RuntimeError("missing clock update or focus changed: "+repr(box))
    if seconds and (box[0]<697 or box[2]>740):
        raise RuntimeError("unexpected change outside clock digits")


def exercise(display,expect,capture,serial):
    def toggle():
        display.click(737,15)
        display.pointer(0,0)

    def menu(y,name=None):
        mark=len(serial)
        display.click(15,15)
        expect(rb"^\[menu\] opened by application controller",mark)
        if name: capture(name)
        else: time.sleep(.8)
        display.click(45,y)
        expect(rb"^\[menu\] window worker joined PASS",mark)

    display.pointer(0,0)
    time.sleep(2)
    first=capture("tick",dynamic=True)
    for name in SAMPLES:
        time.sleep(.125)
        frame=capture(name,dynamic=True)
        if ImageChops.difference(first,frame).getbbox():
            clock_change(first,frame,seconds=True)
    second=capture("tock",dynamic=True)
    clock_change(first,second,seconds=True)
    toggle()
    clock_change(second,capture("day"))
    mark=len(serial)
    Keyboard(display).line("date -u +%F")
    expect(rb"^\[linux-exec\] execve path=/bin/date transactional commit",mark)
    terminal=capture("date")
    toggle()
    clock_change(terminal,capture("again",dynamic=True))
    menu(47)
    expect(rb"^\[FileBrowser\] layout generation=1 path=/usr icons=2 error=0")
    display.click(106,276,2)
    expect(rb"^\[FileBrowser\] layout generation=2 path=/usr/lib icons=3 error=0")
    display.click(209,277,2)
    expect(rb"^\[AEdit\] controller=\d+ worker=\d+ bytes=65 path=/usr/lib/caribe.note")
    time.sleep(2.2)
    note=capture("note",dynamic=True)
    toggle()
    clock_change(note,capture("stack"))
    menu(186,"quit")
    expect(rb"^\[session\] stop AEdit pid=\d+ via M_QUIT")


def check_scanouts(frames,expected):
    if (frames.keys()!=expected.keys()|DYNAMIC or
            any(frames[k]["rgb"]!=digest for k,digest in expected.items())):
        raise RuntimeError("incomplete clock frames")


def verify_clock(trace,result):
    verify_menu_actions(trace,("43534f50","43534c47"))
    def one(pattern):
        hits=re.findall("^"+pattern+r"\r?$",trace,re.M)
        if len(hits)!=1: raise RuntimeError("missing or duplicate: "+pattern)
        return hits[0]

    shells,editors=result["shells"],result["editors"]
    if (len(shells)!=1 or shells[0]["keys"]!=12 or shells[0]["signal"]!=1 or
            [(e["path"],e["bytes"]) for e in editors]!=[("/usr/lib/caribe.note",65)]):
        raise RuntimeError("missing Bash, lost keys or incorrect editor")
    pid=one(r"\[linux-exec\] execve path=/bin/date transactional commit pid=(\d+) generation=1 .* PASS")
    parent=shells[0]["pid"]
    one(rf"\[linux-clone\] real task/thread child pid={pid} parent={parent} affinity=cpu0")
    one(rf"\[linux-process\] fork child pid={pid} entered U-mode cpu=0")
    one(rf"\[linux-process\] pid={pid} state=ZOMBIE .*")
    blits=int(one(r"\[AppServer\] WR_RENDER blits=(\d+) presents=1"))
    if blits<8 or "native scanout failed" in trace:
        raise RuntimeError("missing batched render or failed scanout")
    mach=int(one(r"\[XNU-CaribeOS\] Mach calendar UTC seconds=(\d+)"))
    start=int(one(r"\[DockClock\] attached UTC=(\d+)"))
    ticks,changes,switches=map(int,one(r"\[DockClock\] detached ticks=(\d+) changes=(\d+) switches=(\d+)"))
    if (not 1709210709<=mach<=start<1709210770 or switches!=3 or
            ticks<8 or not switches+3<=changes<=ticks+switches+1):
        raise RuntimeError("wrong clock source or timer lifecycle")
    return dict(attachedUtc=start,ticks=ticks,changes=changes,switches=switches,datePid=int(pid),
                firstBatchBlits=blits)


def session(disk,dest,smp,bios,live=False):
    if live: raise ValueError("use studio for the interactive clock")
    result,trace=drive_session(disk,dest,smp,bios,False,"Panel",ORACLE,exercise,check_scanouts,
                               rtc_base=BASE)
    verify_session(trace,result,live=True)
    result.update(clock=verify_clock(trace,result),rtcBase=BASE)
    return result
