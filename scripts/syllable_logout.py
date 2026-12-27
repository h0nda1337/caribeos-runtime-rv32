# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Exercise a dirty Dock logout and a clean second attempt on real loopers."""
import re

from syllable_dock import verify_menu_actions
from syllable_studio import verify_session
from syllable_terminal import Keyboard, drive_session
from syllable_writer import ORACLE as MAIN, WORK, check_accounting

ORACLE=MAIN.with_name("writer-logout.json")


def exercise(display,expect,capture,serial):
    k=Keyboard(display)

    def dock(y,name):
        mark=len(serial)
        display.click(15,15)
        expect(rb"^\[menu\] opened by application controller",mark)
        capture(name)
        display.click(45,y)
        expect(rb"^\[menu\] window worker joined PASS",mark)

    display.pointer(0,0)
    capture("desktop")
    display.click(42,220,2)
    expect(rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0")
    capture("watch")
    dock(109,"menu")
    expect(rb"^\[AEdit\] controller=\d+ .*path=\(new\)")
    capture("new")
    k.line("Stay open",False)
    capture("dirty")
    dock(186,"attempt")
    expect(rb"^\[session\] logout cancelled editor=\d+ ticket=1")
    capture("held")
    k.tap("esc")
    capture("back")
    k.line("")
    k.line("Still here",False)
    capture("second")
    k.tap("s","ctrl")
    capture("save")
    k.line("story",False)
    capture("half")
    dock(186,"retry")
    expect(rb"^\[session\] logout cancelled editor=\d+ ticket=2")
    capture("retained")
    k.line(".txt")
    expect(rb"^\[AEdit\] publish .*error=0")
    expect(rb"^\[FileBrowser\] layout generation=2 path=/home/guest/Desktop/Work icons=1 error=0")
    capture("saved")
    dock(186,"quit")
    expect(rb"^\[session\] logout approved editor=\d+ ticket=3")


def readback(uart,wait,serial):
    mark=len(serial)
    # The last line deliberately has no trailing newline.
    command=(f'while IFS= read -r l || [[ -n "$l" ]]; do echo "XNU_LINE $l"; '
             f'done <{WORK}/story.txt\n')
    uart.sendall(command.encode())
    end=wait(rb"bash-5\.3\$ ",mark,12)
    if re.findall(rb"^XNU_LINE ([^\r\n]*)\r?$",serial[mark:end.start()],re.M)!=[b"Stay open",b"Still here"]:
        raise RuntimeError("lost text across the logout veto")


def check_scanouts(frames,expected):
    pixels={key:value["rgb"] for key,value in frames.items()}
    if (pixels!=expected or len(pixels)!=16 or len(set(pixels.values()))!=15 or
            pixels["dirty"]!=pixels["back"]):
        raise RuntimeError("failed to restore the dirty window")


def receipts(trace,pids):
    editor,dock=pids["AEdit"],pids["Dock"]
    ask=f"[session] logout requested by Dock pid={dock}"
    expected=[ask,f"[session] logout review editor={editor} ticket=1",
              f"[session] logout cancelled editor={editor} ticket=1",
              ask,f"[session] logout review editor={editor} ticket=2",
              f"[session] logout cancelled editor={editor} ticket=2",
              f"[AEdit] publish pid={editor} name=story.txt bytes=20 replace=0 error=0",
              ask,f"[session] logout review editor={editor} ticket=3",
              f"[session] logout approved editor={editor} ticket=3",
              f"[session] stop AEdit pid={editor} via M_QUIT",f"[session] reaped AEdit pid={editor} exit=0"]
    prefixes=("[session] logout ","[AEdit] publish ","[session] stop AEdit ","[session] reaped AEdit ")
    if [line for line in trace.splitlines() if line.startswith(prefixes)]!=expected:
        raise RuntimeError("lost, premature or stale logout decision")
    verify_menu_actions(trace,("43534544","43534c47","43534c47","43534c47"))


def session(disk,dest,smp,bios):
    dest.mkdir(exist_ok=True)
    result,trace=drive_session(disk,dest,smp,bios,False,"Work logout",ORACLE,exercise,
                               check_scanouts,work=True,post_session=readback)
    verify_session(trace,result,live=True)
    if len(result["editors"])!=1 or len(result["shells"])!=1:
        raise RuntimeError("editor or shell restarted during logout")
    check_accounting(result["baseline"],result["final"],False,expected_bytes=20,expected_nodes=1)
    receipts(trace,result["pids"])
    return result
