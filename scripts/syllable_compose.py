# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Syllable WinSelect and retained window bitmaps on a real XNU session."""
import re
import time

from syllable_dock import verify_menu_actions
from syllable_spaces import menu
from syllable_studio import verify_session
from syllable_terminal import Keyboard,drive_session
from syllable_writer import ORACLE as MAIN,check_accounting

ORACLE=MAIN.with_name("selector.json")
FIRST="echo CaribeOS"
SECOND="echo focus"


def verify_buffers(trace,pids,*,resize=False,live=False):
    records=[line for line in trace.splitlines() if line.startswith("[buffer]")]
    if not records or "[AppServer] rejected" in trace or "[AppServer] border timeout" in trace:
        raise RuntimeError("missing backbuffer accounting or rejected geometry")
    total=0
    rasters=[]
    for line in records[:-1]:
        match=re.fullmatch(r"\[buffer\] private owner=(\d+) size=(\d+)x(\d+) pages=(\d+)",line)
        if not match: raise RuntimeError("invalid or direct rendering fallback: "+line)
        owner,width,height,pages=map(int,match.groups())
        if not (0<owner and 0<width<=820 and 0<height<=640 and 0<pages<=512 and
                pages==(width*height*4+4095)//4096):
            raise RuntimeError("invalid RGB32 allocation: "+line)
        rasters.append((owner,width,height))
        total+=pages
    if not total or records[-1]!=f"[buffer] allocated={total} released={total} objects=0 views=0 pages=0":
        raise RuntimeError("unbalanced private raster pool")
    if not live:
        initial={pids["Terminal"]:(530,388),pids["FileBrowser"]:(519,421),pids["AEdit"]:(530,412)}
        if len(initial)!=3 or {r[0] for r in rasters}!=initial.keys():
            raise RuntimeError("unexpected bitmap owners")
        # TopLayer adds a ten-pixel margin to each inclusive WndBorder rectangle.
        frames=re.findall(r"^\[AppServer\] frame acknowledged pid=(\d+) border=(\d+),(\d+),(\d+),(\d+)\r?$",
                          trace,re.M)
        if bool(frames)!=resize:
            raise RuntimeError("missing or unexpected buffer replacement")
        for pid,size in initial.items():
            expected=[size]
            for who,left,top,right,bottom in frames:
                if int(who)==pid:
                    expected.append((int(right)-int(left)+11,int(bottom)-int(top)+11))
            if [r[1:] for r in rasters if r[0]==pid]!=expected:
                raise RuntimeError(f"frame/raster mismatch for pid {pid}")
    return {"pages":total,"rasters":len(rasters),"peakRasterPages":max((w*h+1023)//1024 for _,w,h in rasters)}


def exercise(display,expect,capture,serial):
    keys=Keyboard(display)

    def alt(down):
        display.qmp.call("input-send-event",events=[
            {"type":"key","data":{"key":{"type":"qcode","data":"alt"},"down":down}}])
        time.sleep(.1)

    def action(fn,pattern):
        mark=len(serial)
        fn()
        expect(pattern,mark)

    def cycle(prefix,walk=False):
        alt(True)
        action(lambda:keys.tap("tab"),rb"^\[selector\] open count=3 ")
        capture(prefix+"first")
        if walk:
            action(lambda:keys.tap("tab"),rb"^\[selector\] step ")
            capture(prefix+"next")
            action(lambda:keys.tap("tab","shift"),rb"^\[selector\] step ")
            capture(prefix+"previous")
            action(lambda:keys.tap("esc"),rb"^\[selector\] cancel ")
            capture(prefix+"cancel")
            alt(False)
        else:
            action(lambda:alt(False),rb"^\[selector\] commit ")
        capture(prefix+"after")

    capture("desktop")
    keys.line(FIRST)
    capture("terminal")
    action(lambda:display.click(42,220,2),
           rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0")
    capture("work")
    menu(display,expect,capture,serial,109,"menu")
    expect(rb"^\[AEdit\] controller=\d+ .*path=\(new\)")
    capture("new")
    cycle("one",True)
    cycle("two")
    action(lambda:keys.tap("tab","alt"),rb"^\[selector\] commit ")
    capture("editorFront")
    action(lambda:display.click(706,196),rb"^\[tasks\] update target=\d+ visible=0 minimized=1")
    capture("minimized")
    alt(True)
    action(lambda:keys.tap("tab","shift"),rb"^\[selector\] open count=3 ")
    capture("reverse")
    action(lambda:keys.tap("esc"),rb"^\[selector\] cancel ")
    alt(False)
    capture("cancel")
    alt(True)
    action(lambda:keys.tap("tab"),rb"^\[selector\] open count=3 ")
    capture("focus")
    action(lambda:display.click(42,220),rb"^\[selector\] cancel ")
    alt(False)
    capture("out")
    action(lambda:keys.tap("tab","alt"),rb"^\[selector\] commit ")
    capture("terminal2")
    keys.line(SECOND)
    capture("typed")
    mark=len(serial)
    cycle("restore")
    expect(rb"^\[tasks\] update target=\d+ visible=1 minimized=0",mark)
    capture("shown")
    action(lambda:keys.tap("f2","alt"),rb"^\[selector\] workspace from=0 to=1")
    capture("blank")
    action(lambda:keys.tap("tab","alt"),rb"^\[selector\] empty desktop")
    capture("empty")
    action(lambda:keys.tap("f1","alt"),rb"^\[selector\] workspace from=1 to=0")
    capture("home")
    menu(display,expect,capture,serial,186,"quit")


def check_scanouts(frames,expected):
    pixels={name:obj["rgb"] for name,obj in frames.items()}
    if (pixels!=expected or len(pixels)!=28 or len(set(pixels.values()))!=18 or
            not pixels["new"]==pixels["onecancel"]==pixels["oneafter"]==pixels["editorFront"] or
            not pixels["onefirst"]==pixels["oneprevious"]==pixels["twofirst"] or
            not pixels["minimized"]==pixels["cancel"]==pixels["out"] or
            not pixels["shown"]==pixels["restoreafter"]==pixels["home"] or
            pixels["blank"]!=pixels["empty"] or pixels["typed"]==pixels["terminal2"]):
        raise RuntimeError("selector preview, focus, cancellation or workspace mismatch")


def verify_selector(trace,pids):
    terminal,browser,editor=(pids[name] for name in ("Terminal","FileBrowser","AEdit"))
    def opening(pid,reverse=0,mini=0):
        return f"open count=3 owner={pid} reverse={reverse} minimized={mini} preview=1"
    def commit(pid,restore=0):
        return f"commit owner={pid} restore={restore} active=1"
    expected=[
        opening(browser),f"step owner={terminal} reverse=0 minimized=0 preview=1",
        f"step owner={browser} reverse=1 minimized=0 preview=1",f"cancel owner={editor}",
        opening(browser),commit(browser),opening(editor),commit(editor),
        f"minimize owner={editor} next={browser}",
        opening(editor,1,1),f"cancel owner={browser}",opening(terminal),f"cancel owner={browser}",
        opening(terminal),commit(terminal),opening(editor,0,1),commit(editor,1),
        "workspace from=0 to=1","empty desktop","workspace from=1 to=0"]
    observed=[line for line in trace.splitlines() if line.startswith("[selector]")]
    if observed!=["[selector] "+text for text in expected]:
        raise RuntimeError("unexpected selector sequence: "+repr(observed))
    targets=re.findall(r"^\[tasks\] add target=(\d+) visible=1 minimized=0\r?$",trace,re.M)
    removed=re.findall(r"^\[tasks\] remove target=(\d+) visible=0 minimized=0\r?$",trace,re.M)
    if len(targets)!=3 or len(set(targets))!=3 or sorted(targets)!=sorted(removed):
        raise RuntimeError("missing or leaked application window")
    updates=[line for line in trace.splitlines() if line.startswith("[tasks] update ")]
    if updates!=[f"[tasks] update target={targets[-1]} visible={1-mini} minimized={mini}" for mini in (1,0)]:
        raise RuntimeError("selector restored a window early or lost its task")
    return observed


def session(disk,dest,smp,bios,live=False):
    result,trace=drive_session(disk,dest,smp,bios,live,"Compose (Work is RAM only)",ORACLE,
                               exercise,check_scanouts,work=True,switcher=True,compose=True)
    verify_session(trace,result,live=True)
    check_accounting(result["baseline"],result["final"],live,expected_nodes=0,expected_bytes=0)
    result["privateBuffers"]=verify_buffers(trace,result["pids"],live=live)
    if not live:
        verify_menu_actions(trace,("43534544","43534c47"))
        if (set(result["pids"])!={"SyllableSession","AppServer","Dock","Desktop","Terminal","FileBrowser","AEdit"} or
                [(s["keys"],s["signal"]) for s in result["shells"]]!=[(len(FIRST+"\n"+SECOND+"\n"),1)] or
                [e["path"] for e in result["editors"]]!=["(new)"]):
            raise RuntimeError("unexpected clients or keyboard input leaked into a client")
        result["selector"]=verify_selector(trace,result["pids"])
    return result
