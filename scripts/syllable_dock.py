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


def verify_menu_actions(trace,actions):
    opened="[menu] opened by application controller"
    joined="[menu] window worker joined PASS"
    dispatch="[Dock] dispatched action="
    events=[line for line in trace.splitlines() if line.startswith((opened,joined,dispatch))]
    # A client popup joins its own worker without sending a Dock action.
    expected=[event for code in actions for event in
              ((opened,joined) if code is None else (opened,joined,dispatch+code+" after menu join"))]
    if events!=expected:
        raise RuntimeError("out-of-order menu join or action")


def verify_tasks(trace,pids,live):
    registered=f"[tasks] registered Dock pid={pids['Dock']} supervisor={pids['SyllableSession']}"
    server=[line for line in trace.splitlines() if line.startswith("[tasks] ")]
    if not server or server[0]!=registered or server.count(registered)!=1:
        raise RuntimeError("missing authenticated task sink")
    if live: return {}
    ids=re.findall(r"^\[tasks\] add target=([1-9]\d*) visible=1 minimized=0\r?$",trace,re.M)
    if len(ids)!=2 or len(set(ids))!=2: raise RuntimeError("wrong task targets")
    browser,about=ids
    def change(target,op="update",visible=1,mini=0):
        return f"[tasks] {op} target={target} visible={visible} minimized={mini}"
    def activate(target,restore=0):
        pid=pids["FileBrowser" if target==browser else "About"]
        return f"[tasks] activate target={target} owner={pid} restore={restore} visible=1"
    expected=[registered,change(browser,"add"),change(browser,"update",0,1),activate(browser,1),
              change(browser),change(about,"add"),activate(browser),activate(about),
              change(about,"update",0,1),activate(about,1),change(about),activate(browser),
              change(browser,"remove",0),change(about,"remove",0)]
    if server!=expected: raise RuntimeError("unexpected task ownership, activation or removal")
    # The Window worker buffers diagnostics because only the controller has FD access.
    updates=[line for line in trace.splitlines() if line.startswith("[Dock] task ")]
    client=[f"[Dock] task target={target} minimized={state} title={title}"
            for target,title in ((browser,"/usr"),(about,"Acerca de CaribeOS")) for state in (0,1,0)]
    client.extend(f"[Dock] task removed target={target}" for target in ids)
    if updates!=client: raise RuntimeError("Dock lost a window event")
    return dict(taskTargets={"FileBrowser":int(browser),"About":int(about)},activations=5,restores=2)


def session_receipt(serial,smp,secure,live=False,stacked=False,tasks=False,expanded=False,*,graphical=False,restarted=False):
    result=desktop_receipt(serial,smp,secure,live,dock=True,graphical=graphical,restarted=restarted)
    trace=serial.decode(errors="replace")
    for marker in ("[Dock] window worker joined PASS","[menu] opened by application controller"):
        if marker not in trace: raise RuntimeError("missing receipt: "+marker)
    menus=trace.count("[menu] opened by application controller")
    if menus!=trace.count("[menu] window worker joined PASS") or (not live and menus!=3):
        raise RuntimeError("wrong number of menu workers")
    if not live:
        verify_menu_actions(trace,("43534f50","43534142","43534c47"))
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
    limits=(56,192,63,126) if expanded else (32,112,32,64)
    capacity="[session] capacity ports=%u sync=%u objects=%u views=%u"%limits
    if [line for line in trace.splitlines() if line.startswith("[session] capacity ")]!=[capacity]:
        raise RuntimeError("unexpected desktop table limits")
    ports,sync,objects,views=limits
    samples=re.findall(rf"^\[session\] (baseline|sampled-high|final) ports=(\d+)/{ports} messages=(\d+)/64 "
                       rf"sync=(\d+)/{sync} objects=(\d+) views=(\d+)\r?$",trace,re.M)
    if len(samples)!=len(re.findall(r"^\[session\] (?:baseline|sampled-high|final) ",trace,re.M)):
        raise RuntimeError("inconsistent session limit")
    if len(samples)<3 or [s[0] for s in samples if s[0]!="sampled-high"]!=["baseline","final"]:
        raise RuntimeError("missing resource samples")
    if samples[0][0]!="baseline" or samples[-1][0]!="final" or samples[0][1:]!=samples[-1][1:]:
        raise RuntimeError("resource leak")
    peak={key:max(map(int,values)) for key,values in
          zip(("ports","messages","sync","objects","views"),list(zip(*samples))[1:])}
    capacity=dict(zip(peak,(ports,64,sync,objects,views)))
    if any(value>capacity[key] for key,value in peak.items()):
        raise RuntimeError("invalid resource counts")
    if tasks: result.update(verify_tasks(trace,result["pids"],live))
    return dict(result,menus=menus,sampledHigh=peak,capacity=capacity)


def session(disk,dest,smp,bios,live=False,stacked=False,tasks=False):
    display=Display(dest)
    reference=ORACLE.with_name("workspace-scanouts.json") if stacked else ORACLE
    if tasks: reference=ORACLE.with_name("tasks-scanouts.json")
    oracle=json.loads(reference.read_text())["sha256"]
    frames={}
    def capture(name):
        image,digest=display.stable(name,oracle[name])
        frames[name]={"png":sha(dest/(name+".png")),"rgb":digest}
        return image
    with guest(disk,smp,bios,dest,display,visible=live) as (uart,wait,serial):
        start=len(serial)
        display.qmp=display.open(display.port)
        prefix=b"" if tasks else b"CARIBE_DOCK_TASKS=0 "
        uart.sendall(prefix+b"/bin/caribe-session; echo SESSION_STATUS=$?; exit 0\n")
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
                if tasks:
                    expect(rb"\[tasks\] add target=\d+ visible=1 minimized=0",mark,6)
                    mark=len(serial)
                    display.click(568,96)
                    expect(rb"\[tasks\] update target=\d+ visible=0 minimized=1",mark,6)
                    capture("minimized")
                    mark=len(serial)
                    display.click(45,15)
                    expect(rb"\[tasks\] activate target=\d+ owner=\d+ restore=1 visible=1",mark,6)
                    capture("restored")
                elif not stacked:
                    display.click(155,96)
                    expect(rb"\[session\] reaped FileBrowser pid=\d+ exit=0",mark)
                mark=select("menu-about",None)
                expect(rb"\[session\] started About pid=\d+",mark)
                expect(rb"\[syllable-label\] paint=\d+ epoch=0\r?\n",mark)
                capture("about")
                if tasks:
                    expect(rb"\[tasks\] add target=\d+ visible=1 minimized=0",mark,6)
                    def activate(name,x,restore=0):
                        cursor=len(serial)
                        display.click(x,15)
                        expect(rb"\[tasks\] activate target=\d+ owner=\d+ restore="+str(restore).encode()+rb" visible=1",cursor,6)
                        capture(name)
                    activate("browser-front",45)
                    activate("about-front",75)
                    mark=len(serial)
                    display.click(409,116)
                    expect(rb"\[tasks\] update target=\d+ visible=0 minimized=1",mark,6)
                    capture("about-minimized")
                    activate("about-restored",75,1)
                    activate("browser-again",45)
                    for name,x,y in (("FileBrowser",155,96),("About",150,116)):
                        mark=len(serial)
                        display.click(x,y)
                        expect(rb"\[tasks\] remove target=\d+",mark,8)
                        expect(rb"\[session\] reaped "+name.encode()+rb" pid=\d+ exit=0",mark)
                        capture("closed-"+name)
                elif stacked:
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
    if not live and tasks:
        for original,restored in (("desktop","closed-About"),("browser","restored"),
                                  ("about-front","about-restored"),("browser-front","browser-again")):
            if frames[original]["rgb"]!=frames[restored]["rgb"]:
                raise RuntimeError("did not restore "+original+" pixels")
    return {"serialSha256":sha(dest/"serial.txt"),"frames":frames,
            **session_receipt(serial,smp,bios!="default",live,stacked,tasks)}
