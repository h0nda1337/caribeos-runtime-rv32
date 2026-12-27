# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Recover a minimized dirty editor across workspaces, then reuse its Terminal."""
import re

from syllable_dock import verify_menu_actions
from syllable_spaces import menu
from syllable_studio import verify_session
from syllable_terminal import Keyboard,drive_session
from syllable_writer import ORACLE as MAIN,WORK,check_accounting

ORACLE=MAIN.with_name("spaces-reveal.json")


def exercise(display,expect,capture,serial):
    keys=Keyboard(display)
    def select(y,name,receipt):
        mark=len(serial)
        menu(display,expect,capture,serial,y,name)
        expect(receipt,mark)

    display.pointer(0,0)
    capture("desktop")
    display.click(42,220,2)
    expect(rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0")
    capture("watch")
    display.click(774,8)
    expect(rb"^\[spaces\] switch dock=\d+ from=0 to=1")
    capture("second")
    select(109,"app",rb"^\[AEdit\] controller=\d+ .*path=\(new\)")
    capture("new")
    keys.line("Across",False)
    capture("dirty")
    display.click(706,196)
    expect(rb"^\[tasks\] update target=\d+ visible=0 minimized=1")
    capture("min")
    display.click(754,8)
    expect(rb"^\[spaces\] switch dock=\d+ from=1 to=0")
    capture("first")
    select(186,"quit1",rb"^\[spaces\] reveal session=\d+ owner=\d+ from=0 to=1 restore=1 active=1")
    capture("held")
    keys.tap("esc")
    capture("back")
    keys.tap("s","ctrl")
    capture("save")
    keys.line("return.txt")
    expect(rb"^\[FileBrowser\] layout generation=2 path=/home/guest/Desktop/Work icons=1 error=0")
    capture("saved")
    select(77,"termMenu",rb"^\[spaces\] reveal session=\d+ owner=\d+ from=1 to=0 restore=0 active=1")
    capture("returned")
    keys.line("cat Desktop/Work/return.txt; echo")
    expect(rb"^\[linux-exec\] execve path=/bin/cat transactional commit")
    capture("cat")
    select(109,"appMenu",rb"^\[spaces\] reveal session=\d+ owner=\d+ from=0 to=1 restore=0 active=1")
    capture("edited")
    select(186,"end",rb"^\[session\] logout approved editor=\d+ ticket=2")


def readback(uart,wait,serial):
    mark=len(serial)
    uart.sendall(f'IFS= read -r line <{WORK}/return.txt; echo "XNU_SAVED=$line"\n'.encode())
    end=wait(rb"bash-5\.3\$ ",mark,12)
    if re.findall(rb"^XNU_SAVED=([^\r\n]*)\r?$",serial[mark:end.start()],re.M)!=[b"Across"]:
        raise RuntimeError("lost text after changing workspace")


def frames_ok(frames,expected):
    rgb={k:v["rgb"] for k,v in frames.items()}
    pairs=(("watch","first"),("dirty","back"),("saved","edited"),("termMenu","end"))
    if (rgb!=expected or len(rgb)!=20 or len(set(rgb.values()))!=16 or
            any(rgb[a]!=rgb[b] for a,b in pairs)):
        raise RuntimeError("lost window, document or menu state")


def transitions(trace,pids):
    if set(pids)!={"SyllableSession","AppServer","Dock","Desktop","Terminal","FileBrowser","AEdit"}:
        raise RuntimeError("unexpected client or second application instance")
    session,dock,editor=pids["SyllableSession"],pids["Dock"],pids["AEdit"]
    request=f"[session] logout requested by Dock pid={dock}"
    reveal=f"[spaces] reveal session={session} owner="
    expected=[
        f"[spaces] switch dock={dock} from=0 to=1 focus={pids['Desktop']}",
        f"[spaces] switch dock={dock} from=1 to=0 focus={pids['FileBrowser']}",
        request,f"[session] logout review editor={editor} ticket=1",
        f"[session] logout cancelled editor={editor} ticket=1",
        f"{reveal}{editor} from=0 to=1 restore=1 active=1",
        f"[AEdit] publish pid={editor} name=return.txt bytes=6 replace=0 error=0",
        f"{reveal}{pids['Terminal']} from=1 to=0 restore=0 active=1",
        f"{reveal}{editor} from=0 to=1 restore=0 active=1",
        request,f"[session] logout review editor={editor} ticket=2",
        f"[session] logout approved editor={editor} ticket=2"]
    lines=trace.splitlines()
    changes=[f"[Dock] desktop={index} active" for index in (1,0,1,0,1)]
    prefixes=("[spaces] switch ","[spaces] reveal ","[session] logout ","[AEdit] publish ")
    if ([line for line in lines if line.startswith(prefixes)]!=expected or
            [line for line in lines if line.startswith("[Dock] desktop=")]!=changes or
            "[session] reveal deferred" in trace):
        raise RuntimeError("wrong owner, focus, decision or window restoration")


def session(disk,dest,smp,bios):
    dest.mkdir(exist_ok=True)
    result,trace=drive_session(disk,dest,smp,bios,False,"Spaces reveal",ORACLE,exercise,
                               frames_ok,work=True,switcher=True,post_session=readback)
    verify_session(trace,result,live=True)
    transitions(trace,result["pids"])
    verify_menu_actions(trace,("43534544","43534c47","4353544d","43534544","43534c47"))
    if ([(s["keys"],s["signal"]) for s in result["shells"]]!=[(34,1)] or
            [e["path"] for e in result["editors"]]!=["(new)"]):
        raise RuntimeError("lost Terminal input or wrong document")
    check_accounting(result["baseline"],result["final"],False,expected_nodes=1,expected_bytes=6)
    return result
