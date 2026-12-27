# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Exercise the save field and crossing between MenuWindow and AEditWindow."""
import re

from syllable_dock import verify_menu_actions
from syllable_studio import verify_session
from syllable_terminal import Keyboard, drive_session
from syllable_writer import ORACLE, WORK, check_accounting

EDGE=ORACLE.with_name("writer-boundaries.json")
NAME="abc0123456789"*4+"first-p.txt"
TEXT=NAME+"x"


def exercise(display,expect,capture,serial):
    keys=Keyboard(display)

    def click(x,y,pattern,name):
        mark=len(serial)
        display.click(x,y)
        expect(pattern,mark)
        capture(name)

    opened=rb"^\[menu\] opened by application controller"
    display.pointer(0,0)
    capture("desktop")
    click(15,15,opened,"menu")
    click(45,109,rb"^\[AEdit\] controller=\d+ worker=\d+ bytes=0","new")
    keys.line(TEXT,False)
    capture("written")
    keys.tap("a","ctrl")
    keys.tap("c","ctrl")
    expect(rb"^\[clipboard\] set owner=\d+ bytes=64\r?\n")
    capture("selection")
    keys.tap("s",("ctrl","shift"))
    capture("saveas")
    keys.tap("v","ctrl")
    expect(rb"^\[clipboard\] get owner=\d+ message=135\r?\n")
    capture("paste")
    keys.tap("ret")
    capture("tooLong")
    keys.tap("backspace")
    capture("limit")
    keys.tap("ret")
    expect(rb"^\[AEdit\] publish .*bytes=64 replace=0 error=0")
    capture("saved")

    keys.tap("s",("ctrl","shift"))
    capture("again")
    keys.line("../escape")
    capture("invalid")
    display.click(750,542)
    capture("cancelled")
    click(378,217,opened,"file")
    click(406,265,rb"^\[menu\] window worker joined PASS","viaMenu")
    keys.line("two.txt")
    expect(rb"^\[AEdit\] publish .*name=two\.txt bytes=64 replace=0 error=0")
    capture("viaCopy")
    keys.tap("end","ctrl")
    keys.line("end",False)
    keys.tap("q","ctrl")
    capture("prompt")
    click(677,543,rb"^\[session\] reaped AEdit pid=\d+ exit=0","dismissed")
    display.click(42,220,2)
    expect(rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Work icons=2 error=0")
    capture("work")
    click(15,15,opened,"quit")
    display.click(45,186)


def readback(uart,wait,serial):
    for name,content in ((NAME,TEXT),("two.txt",TEXT+"end")):
        mark=len(serial)
        uart.sendall(f'IFS= read -r l <{WORK}/{name}; echo "XNU_LINE $l"\n'.encode())
        wait(rb"^XNU_LINE "+re.escape(content.encode())+rb"\r?\n",mark,12)
        wait(rb"bash-5\.3\$ ",mark,12)


def check_scanouts(frames,expected):
    pixels={name:entry["rgb"] for name,entry in frames.items()}
    if pixels!=expected or len(pixels)!=21:
        raise RuntimeError("unexpected save boundary scanouts")
    if pixels["viaMenu"]!=pixels["again"] or pixels["dismissed"]!=pixels["desktop"]:
        raise RuntimeError("menu and keyboard Save As disagree, or window did not close")
    if len({pixels[k] for k in ("tooLong","paste","limit","saved","invalid","prompt")})!=6:
        raise RuntimeError("expected distinct save states")


def session(disk,dest,smp,bios):
    dest.mkdir(exist_ok=True)
    result,trace=drive_session(disk,dest,smp,bios,False,"Writer boundaries",EDGE,exercise,
                               check_scanouts,work=True,post_session=readback)
    verify_session(trace,result,live=True)
    check_accounting(result["baseline"],result["final"],False,expected_bytes=131,expected_nodes=2)
    verify_menu_actions(trace,("43534544",None,"43534c47"))
    if len(result["editors"])!=1 or result["editors"][0]["path"]!="(new)":
        raise RuntimeError("expected a new editor")
    pid=result["editors"][0]["pid"]
    events=[f"[clipboard] set owner={pid} bytes=64",f"[clipboard] get owner={pid} message=135",
            f"[AEdit] publish pid={pid} name={NAME} bytes=64 replace=0 error=0",
            f"[AEdit] publish pid={pid} name=two.txt bytes=64 replace=0 error=0",
            f"[AEdit] publish pid={pid} name=two.txt bytes=67 replace=1 error=0",
            f"[session] reaped AEdit pid={pid} exit=0",
            f"[FileBrowser] entry generation=1 type=f name={NAME}",
            "[FileBrowser] entry generation=1 type=f name=two.txt",
            f"[FileBrowser] layout generation=1 path={WORK} icons=2 error=0"]
    if [line for line in trace.splitlines() if line.startswith(("[clipboard] ","[AEdit] publish",
            "[session] reaped AEdit ","[FileBrowser] entry","[FileBrowser] layout"))]!=events:
        raise RuntimeError("unexpected save boundary sequence")
    return result
