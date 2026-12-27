# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Syllable Switcher, desktop-specific window lists and Dock bitmap pressure."""
import re

from syllable_dock import verify_menu_actions
from syllable_studio import verify_session
from syllable_terminal import Keyboard, drive_session
from syllable_writer import ORACLE as MAIN, WORK, check_accounting

ORACLE=MAIN.with_name("spaces-scanouts.json")
PRESSURE=MAIN.with_name("spaces-pressure.json")
ROUTE=((0,1,"Desktop"),(1,0,"Terminal"),(0,1,"FileBrowser"),
       (1,2,"Desktop"),(2,3,"Desktop"),(3,31,"Desktop"),(31,1,"AEdit"))


def menu(display,expect,capture,serial,y,name,hover=False):
    mark=len(serial)
    display.click(15,15)
    expect(rb"^\[menu\] opened by application controller",mark)
    capture(name)
    if hover:
        for row in (47,77,109,151,186):
            display.pointer(45,row)
            capture("hover"+str(row))
    display.click(45,y)
    expect(rb"^\[menu\] window worker joined PASS",mark)


def exercise(display,expect,capture,serial):
    keys=Keyboard(display)
    def desk(number,name):
        mark=len(serial)
        pos=(number-1)%4
        display.click(754+20*(pos%2),8+13*(pos//2))
        expect(rb"^\[spaces\] switch dock=\d+ from=\d+ to=%d focus=\d+"%(number-1),mark)
        capture(name)

    display.pointer(0,0)
    capture("desktop")
    keys.line("echo Hello",False)
    capture("typing")
    desk(2,"empty")
    display.click(42,220,2)
    expect(rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0")
    capture("browser")
    desk(1,"back")
    keys.line(" > Desktop/Work/page.txt")
    expect(rb"^\[FileBrowser\] layout generation=2 path=/home/guest/Desktop/Work icons=1 error=0")
    capture("written")
    desk(2,"seen")
    display.click(80,276,2)
    expect(rb"^\[AEdit\] controller=\d+ worker=\d+ bytes=6 path=.*/page.txt")
    capture("open")
    desk(3,"third")
    desk(4,"fourth")
    for i in range(7):
        display.click(789,15)
        capture("page"+str(i+1))
    desk(32,"last")
    menu(display,expect,capture,serial,151,"launch")
    expect(rb"^\[syllable-label\] paint=\d+ epoch=0")
    capture("about")
    for _ in range(7):
        display.click(738,15)
    capture("start")
    desk(2,"again")
    menu(display,expect,capture,serial,186,"menu")
    expect(rb"^\[session\] logout approved")


def minimize_all(display,expect,capture,serial):
    def minimize(x,y,name):
        mark=len(serial)
        display.click(x,y)
        expect(rb"^\[tasks\] update target=\d+ visible=0 minimized=1",mark)
        capture(name)

    display.pointer(0,0)
    capture("desktop")
    menu(display,expect,capture,serial,47,"menu",True)
    expect(rb"^\[FileBrowser\] layout generation=1 path=/usr icons=2 error=0")
    capture("browser")
    minimize(447,196,"tiny")
    minimize(695,55,"small")
    menu(display,expect,capture,serial,109,"applist")
    expect(rb"^\[AEdit\] controller=\d+ .*path=\(new\)")
    capture("editor")
    minimize(706,196,"hidden")
    menu(display,expect,capture,serial,151,"aboutMenu")
    expect(rb"^\[syllable-label\] paint=\d+ epoch=0")
    capture("about")
    minimize(409,116,"all")
    menu(display,expect,capture,serial,186,"quit")
    expect(rb"^\[session\] logout approved")


def readback(uart,wait,serial):
    mark=len(serial)
    uart.sendall(f'while IFS= read -r line; do echo XNU_FILE "$line"; done <{WORK}/page.txt\n'.encode())
    end=wait(rb"bash-5\.3\$ ",mark,12)
    if re.findall(rb"^XNU_FILE ([^\r\n]*)\r?$",serial[mark:end.start()],re.M)!=[b"Hello"]:
        raise RuntimeError("lost text between desktops")


def frames_ok(frames,expected,stress=False):
    rgb={name:info["rgb"] for name,info in frames.items()}
    if rgb!=expected or len(rgb)!=(18 if stress else 24):
        raise RuntimeError("incomplete Switcher scanouts")
    if stress:
        if len(set(rgb.values()))!=len(rgb):
            raise RuntimeError("missing icon or minimization")
    elif rgb["open"]!=rgb["again"] or len(set(rgb.values()))!=len(rgb)-1:
        raise RuntimeError("wrong workspace or window restoration")


def switches(trace,pids):
    lines=trace.splitlines()
    expected=[f"[spaces] switch dock={pids['Dock']} from={a} to={b} focus={pids[app]}" for a,b,app in ROUTE]
    changes=[f"[Dock] desktop={b} active" for _,b,_ in ROUTE]
    if ([l for l in lines if l.startswith("[spaces] switch ")]!=expected or
            [l for l in lines if l.startswith("[Dock] desktop=")]!=changes):
        raise RuntimeError("wrong desktop, focus or Dock notification")
    observed=["[FileBrowser] watch changed generation=1 records=1 overflow=0",
              "[FileBrowser] entry generation=2 type=f name=page.txt",
              f"[FileBrowser] layout generation=2 path={WORK} icons=1 error=0"]
    if [l for l in lines if l in observed+expected]!=expected[:2]+observed+expected[2:]:
        raise RuntimeError("inactive FileBrowser missed a change")
    return len(expected)


def icon_budget(trace,targets):
    sizes=["5x8" if n==18 else "24x24" for n in range(17,27)]
    expected=[f"[spaces] dock bitmap={n} size={size}" for n,size in enumerate(sizes,17)]
    minimized=re.findall(r"^\[tasks\] update target=(\d+) visible=0 minimized=1\r?$",trace,re.M)
    if ([l for l in trace.splitlines() if l.startswith("[spaces] dock bitmap=")]!=expected or
            len(targets)!=4 or minimized!=[targets[i] for i in (1,0,2,3)]):
        raise RuntimeError("incomplete panel bitmap pressure")
    return len(expected)


def run(disk,dest,smp,bios,*,live=False,stress=False):
    dest.mkdir(exist_ok=True)
    result,trace=drive_session(disk,dest,smp,bios,live,"Spaces (Work is RAM only)",
        PRESSURE if stress else ORACLE,minimize_all if stress else exercise,
        lambda frames,expected: frames_ok(frames,expected,stress),work=True,switcher=True,
        post_session=None if stress else readback)
    verify_session(trace,result,live=True)
    check_accounting(result["baseline"],result["final"],live,expected_bytes=0 if stress else 6,
                     expected_nodes=0 if stress else 1)
    if live:
        return result
    pids=result["pids"]
    if (set(pids)!={"SyllableSession","AppServer","Dock","Desktop","Terminal","FileBrowser","AEdit","About"} or
            [(s["keys"],s["signal"]) for s in result["shells"]]!=[(0 if stress else 35,1)] or
            [e["path"] for e in result["editors"]]!=["(new)" if stress else WORK+"/page.txt"]):
        raise RuntimeError("unexpected session clients, input or editor")
    targets=re.findall(r"^\[tasks\] add target=(\d+) visible=1 minimized=0\r?$",trace,re.M)
    removed=re.findall(r"^\[tasks\] remove target=(\d+) visible=0 minimized=0\r?$",trace,re.M)
    if (len(targets)!=4 or len(set(targets))!=4 or sorted(targets)!=sorted(removed) or
            trace.count(f"[session] logout approved editor={pids['AEdit']} ticket=1")!=1):
        raise RuntimeError("incomplete window lifecycle")
    if stress:
        verify_menu_actions(trace,("43534f50","43534544","43534142","43534c47"))
        result["extraIcons"]=icon_budget(trace,targets)
    else:
        verify_menu_actions(trace,("43534142","43534c47"))
        result["switches"]=switches(trace,pids)
    return result


def session(disk,dest,smp,bios,live=False):
    return run(disk,dest,smp,bios,live=live)


def pressure(disk,dest,smp,bios):
    return run(disk,dest,smp,bios,stress=True)
