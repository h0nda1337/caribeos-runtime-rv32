# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Real Syllable file commands over the native Work directory ABI."""
import re

from syllable_dock import verify_menu_actions
from syllable_studio import verify_session
from syllable_terminal import Keyboard, drive_session
from syllable_writer import ORACLE as MAIN, WORK, check_accounting

ORACLE=MAIN.with_name("writer-entries.json")
SHELL=("cd Desktop/Work","echo Alpha > one.txt","echo Beta > two.txt",
       "echo FromBash > first.txt","cat first.txt")


def exercise(display,expect,capture,serial):
    k=Keyboard(display)
    opened=rb"^\[menu\] opened by application controller"
    joined=rb"^\[menu\] window worker joined PASS"
    layout=rb"^\[FileBrowser\] layout generation=%d path=/home/guest/Desktop/Work icons=%d error=0"

    def action(trigger,pattern):
        mark=len(serial)
        trigger()
        expect(pattern,mark)

    def context(x,name):
        action(lambda: display.click(x,275,button="right"),opened)
        capture(name)
        action(lambda: display.click(x+45,302),joined)

    display.pointer(0,0)
    capture("desktop")
    for command in SHELL[:3]:
        k.line(command)
    capture("seed")
    action(lambda: display.click(42,220,2),layout%(1,2))
    capture("folder")
    display.click(60,275)
    capture("select")
    k.tap("f2")
    capture("rename")
    k.line("../bad")
    capture("invalid")
    k.tap("a","ctrl")
    action(lambda: k.line("two.txt"),rb"^\[FileBrowser\] move .+ error=17")
    capture("taken")
    k.tap("a","ctrl")
    action(lambda: k.line("first.txt"),layout%(2,2))
    capture("moved")
    display.click(60,275)
    k.tap("delete")
    capture("remove")
    k.tap("ret")
    capture("readonly")
    k.tap("esc")
    capture("cancel")
    context(60,"context")
    capture("confirm")
    display.click(407,119)
    action(lambda: k.line(SHELL[3]),rb"^\[FileBrowser\] version generation=2 inode=[1-9]\d* bytes=9\r?$")
    capture("external")
    action(lambda: display.click(400,574),layout%(3,2))
    capture("stale")
    display.click(479,574)
    capture("dismiss")
    context(105,"other")
    capture("erase")
    action(lambda: display.click(400,574),layout%(4,1))
    capture("deleted")
    display.click(407,119)
    action(lambda: k.line(SHELL[4]),rb"^\[linux-exec\] execve path=/bin/cat transactional commit")
    capture("verified")
    action(lambda: display.click(15,15),opened)
    capture("quit")
    action(lambda: display.click(45,186),joined)


def readback(uart,wait,serial):
    mark=len(serial)
    command=(f'if [[ ! -e {WORK}/one.txt && ! -e {WORK}/two.txt ]] && '
             f'IFS= read -r l <{WORK}/first.txt; then echo "XNU_SURVIVOR $l"; fi\n')
    uart.sendall(command.encode())
    end=wait(rb"bash-5\.3\$ ",mark,12)
    if re.findall(rb"^XNU_SURVIVOR ([^\r\n]*)\r?$",serial[mark:end.start()],re.M)!=[b"FromBash"]:
        raise RuntimeError("stale remove or incorrect surviving namespace")


def check_scanouts(frames,expected):
    pixels={key:value["rgb"] for key,value in frames.items()}
    if pixels!=expected or len(pixels)!=22 or len(set(pixels.values()))!=20:
        raise RuntimeError("unexpected FileBrowser operation scanouts")
    if not pixels["remove"]==pixels["readonly"]==pixels["confirm"]:
        raise RuntimeError("delete confirmation changed or Enter committed deletion")


def receipts(trace,shells):
    def layout(gen,*names):
        return [*(f"[FileBrowser] entry generation={gen} type=f name={name}" for name in names),
                f"[FileBrowser] layout generation={gen} path={WORK} icons={len(names)} error=0"]
    moves=["[FileBrowser] move source=one.txt target=two.txt error=17",
           "[FileBrowser] move source=one.txt target=first.txt error=0"]
    stale="[FileBrowser] remove source=first.txt target=- error=116"
    delete="[FileBrowser] remove source=two.txt target=- error=0"
    changes=re.findall(r"^\[FileBrowser\] version generation=2 inode=([1-9]\d*) bytes=9\r?$",trace,re.M)
    if len(changes)!=1 or int(changes[0])>0xffffffff:
        raise RuntimeError("expected one in-place refresh during delete confirmation")
    refresh=f"[FileBrowser] version generation=2 inode={changes[0]} bytes=9"
    expected=["[FileBrowser] watch armed generation=1",*layout(1,"one.txt","two.txt"),*moves,
              "[FileBrowser] watch changed generation=1 records=2 overflow=0",
              *layout(2,"first.txt","two.txt"),refresh,stale,*layout(3,"first.txt","two.txt"),delete,
              "[FileBrowser] watch changed generation=3 records=1 overflow=0",*layout(4,"first.txt"),
              "[FileBrowser] watch detached generation=4",
              "[FileBrowser] window worker joined and shared areas released PASS"]
    if [line for line in trace.splitlines() if line.startswith("[FileBrowser]")]!=expected:
        raise RuntimeError("unexpected operation or directory events")
    if (len(shells)!=1 or shells[0]["keys"]!=sum(len(c)+1 for c in SHELL) or
            shells[0]["signal"]!=1 or trace.count("execve path=/bin/cat transactional commit")!=1):
        raise RuntimeError("missing independent Bash change or read")
    verify_menu_actions(trace,(None,None,"43534c47"))
    paints=re.findall(r"^\[AppServer\] paint credit=5 deferred=(\d+) retries=(\d+) passes=(\d+)\r?$",trace,re.M)
    if len(paints)!=1 or not int(paints[0][0]) or int(paints[0][1])<int(paints[0][2]):
        raise RuntimeError("paint backpressure not exercised")
    return dict(zip(("deferred","retries","passes"),map(int,paints[0])))


def session(disk,dest,smp,bios):
    dest.mkdir(exist_ok=True)
    result,trace=drive_session(disk,dest,smp,bios,False,"Work entries",ORACLE,exercise,
                               check_scanouts,work=True,post_session=readback)
    verify_session(trace,result,live=True)
    check_accounting(result["baseline"],result["final"],False,expected_bytes=9,expected_nodes=1)
    result["paint"]=receipts(trace,result["shells"])
    return result
