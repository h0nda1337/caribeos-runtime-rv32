# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Native Dock, Desktop and application lifecycle on the same Syllable server."""
import json
import re
import time
from syllable_apps import ROOT, sha
from syllable_desktop import session_receipt as desktop_receipt
from syllable_gallery import Display
from syllable_session import guest

ORACLE=ROOT/"docs/evidence/syllable-dock-20261226/scanouts.json"


def session_receipt(serial,smp,secure,live=False,stacked=False):
    result=desktop_receipt(serial,smp,secure,live,dock=True)
    trace=serial.decode(errors="replace")
    for marker in ("[Dock] window worker joined PASS","[menu] opened by application controller"):
        if marker not in trace: raise RuntimeError("missing receipt: "+marker)
    menus=trace.count("[menu] opened by application controller")
    if menus!=trace.count("[menu] window worker joined PASS") or (not live and menus!=3):
        raise RuntimeError("wrong number of menu workers")
    if not live:
        owner=result["pids"]["About"]
        server=result["pids"]["AppServer"]
        worker=re.search(rf"^\[syllable-label\] client={owner} server={server} worker=(\d+) machine=riscv32\r?$",trace,re.M)
        if (not worker or int(worker[1]) in (0,owner,server) or
                not re.search(rf"^\[syllable-label\] paint={worker[1]} epoch=0\r?$",trace[worker.end():],re.M)):
            raise RuntimeError("About paint not from its window worker")
    if stacked:
        events=[]
        for app in ("FileBrowser","About"):
            pid=result["pids"][app]
            events.append(f"[session] registered {app} pid={pid}")
        browser=result["pids"]["FileBrowser"]
        events.extend([f"[AppServer] frame acknowledged pid={browser} border=273,150,781,560",
                       f"[AppServer] frame acknowledged pid={owner} border=60,306,415,493",
                       f"[syllable-label] paint={worker[1]} epoch=1",
                       "[FileBrowser] layout generation=2 path=/usr/lib icons=3 error=0"])
        for app in ("FileBrowser","About"):
            pid=result["pids"][app]
            events.extend([f"[session] stop {app} pid={pid} via M_QUIT",
                           f"[session] reaped {app} pid={pid} exit=0"])
        cursor=0
        for event in events:
            hit=re.search("^"+re.escape(event)+r"\r?$",trace[cursor:],re.M)
            if not hit: raise RuntimeError("missing simultaneous session event: "+event)
            cursor+=hit.end()
        if "[syllable-label] decoration-close=0 detached=1 joined=1 PASS" not in trace:
            raise RuntimeError("missing managed About shutdown")
        entries=re.findall(r"^\[FileBrowser\] entry generation=2 type=f name=([^\r\n]+)",trace,re.M)
        if sorted(entries)!=["bash-smoke.sh","caribe.note","process-fd-fixture"]:
            raise RuntimeError("unexpected /usr/lib entries after drag")
    samples=re.findall(r"^\[session\] (baseline|sampled-high|final) ports=(\d+)/32 messages=(\d+)/64 "
                       r"sync=(\d+)/112 objects=(\d+) views=(\d+)\r?$",trace,re.M)
    if len(samples)<3 or [s[0] for s in samples if s[0]!="sampled-high"]!=["baseline","final"]:
        raise RuntimeError("missing resource samples")
    if samples[0][0]!="baseline" or samples[-1][0]!="final" or samples[0][1:]!=samples[-1][1:]:
        raise RuntimeError("resource leak")
    peak={key:max(map(int,values)) for key,values in
          zip(("ports","messages","sync","objects","views"),list(zip(*samples))[1:])}
    if any(a>b for a,b in zip(peak.values(),(32,64,112,32,64))):
        raise RuntimeError("invalid resource counts")
    return dict(result,menus=menus,sampledHigh=peak)


def session(disk,dest,smp,bios,live=False,stacked=False):
    display=Display(dest)
    reference=ORACLE.with_name("workspace-scanouts.json") if stacked else ORACLE
    oracle=json.loads(reference.read_text())["sha256"]
    frames={}
    def capture(name):
        image,digest=display.stable(name,oracle[name])
        frames[name]={"png":sha(dest/(name+".png")),"rgb":digest}
        return image
    with guest(disk,smp,bios,dest,display,visible=live) as (uart,wait,serial):
        start=len(serial)
        display.qmp=display.open(display.port)
        uart.sendall(b"/bin/caribe-session; echo SESSION_STATUS=$?; exit 0\n")
        def expect(pattern,mark=start,seconds=20):
            hit=wait(pattern+rb"|^SESSION_STATUS=(\d+)\r?\n",mark,seconds)
            if hit[0].startswith(b"SESSION_STATUS"): raise RuntimeError("early session termination")
            return hit
        try:
            expect(rb"\[session\] registered Dock pid=\d+\r?\n")
            expect(rb"\[Desktop\] layout generation=1 path=/home/guest/Desktop icons=2 error=0\r?\n")
            if live:
                print("Syllable Desktop and Dock ready. End the session with Quit in the Dock menu.",flush=True)
            else:
                time.sleep(.75)
                display.pointer(0,0)
                capture("desktop")
                print("Desktop and Dock painted",flush=True)
                def select(name,y):
                    mark=len(serial)
                    display.click(15,15)
                    expect(rb"\[menu\] opened by application controller",mark,6)
                    if y is None: display.key("down")
                    capture(name)
                    if y is None: display.key("ret")
                    else: display.click(45,y)
                    expect(rb"\[menu\] window worker joined PASS",mark,8)
                    return mark
                mark=select("menu",47)
                expect(rb"\[FileBrowser\] layout generation=1 path=/usr icons=2 error=0",mark)
                time.sleep(.75)
                capture("browser")
                if not stacked:
                    display.click(155,96)
                    expect(rb"\[session\] reaped FileBrowser pid=\d+ exit=0",mark)
                mark=select("menu-about",None)
                expect(rb"\[session\] started About pid=\d+",mark)
                expect(rb"\[syllable-label\] paint=\d+ epoch=0\r?\n",mark)
                capture("about")
                if stacked:
                    display.click(553,329)
                    capture("focus")
                    display.drag(330,96,128,64)
                    expect(rb"frame acknowledged pid=\d+ border=273,150,781,560\r?\n",mark)
                    capture("moved")
                    display.drag(230,116,-80,200)
                    expect(rb"frame acknowledged pid=\d+ border=60,306,415,493\r?\n",mark)
                    capture("raised")
                    display.click(222,453)
                    expect(rb"\[syllable-label\] paint=\d+ epoch=1\r?\n",mark)
                    capture("cpu")
                    display.click(358,243,2)
                    expect(rb"\[FileBrowser\] layout generation=2 path=/usr/lib icons=3 error=0",mark)
                    capture("lib")
                else:
                    display.click(150,116)
                    expect(rb"\[session\] reaped About pid=\d+ exit=0",mark)
                select("menu-quit",122)
            if wait(rb"^SESSION_STATUS=(\d+)\r?\n",start,86400 if live else 15)[1]!=b"0":
                raise RuntimeError("session teardown failed")
            if not live: capture("closed")
            wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",start)
        except Exception:
            if live: raise
            try:
                (dest/"registers.txt").write_text(display.qmp.call("human-monitor-command",**{"command-line":"info registers"}))
                display.capture("failed")
            except Exception as error:
                print("No diagnostic screen:",error,flush=True)
            print(serial[start:].decode(errors="replace")[-1100:],flush=True)
            raise
    if not live and frames.keys()!=oracle.keys(): raise RuntimeError("incomplete Dock scanouts")
    return {"serialSha256":sha(dest/"serial.txt"),"frames":frames,
            **session_receipt(serial,smp,bios!="default",live,stacked)}
