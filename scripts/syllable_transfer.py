# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Exercise Syllable aterm selection and the shared AppServer clipboard."""
import re

from syllable_dock import verify_menu_actions
from syllable_spaces import menu
from syllable_studio import verify_session
from syllable_terminal import Keyboard,drive_session
from syllable_writer import ORACLE as MAIN,WORK,check_accounting

ORACLE=MAIN.with_name("clipboard-transfer.json")
LIMIT=MAIN.with_name("clipboard-boundaries.json")
NORMAL=("journey.txt",[b"Island trip",b"Island"])
EDGE=("long.txt",[b"abcdefgh"*64+b"x"])
PRINTF=r"printf 'north\nsouth\n'"


def exercise(display,expect,capture,serial,edge):
    k=Keyboard(display)

    def choose(y,name):
        mark=len(serial)
        menu(display,expect,capture,serial,y,name)
        if name=="menu":
            expect(rb"^\[AEdit\] controller=\d+ .*path=\(new\)",mark)
        elif name=="quit":
            expect(rb"^\[session\] logout approved editor=\d+ ticket=1",mark)
        else:
            expect(rb"^\[spaces\] reveal session=\d+ owner=\d+ from=0 to=0 restore=0 active=1",mark)

    def copy_selection():
        mark=len(serial)
        if edge: k.tap("insert","ctrl")
        else: k.tap("c",["ctrl","shift"])
        expect(rb"^\[clipboard\] set owner=\d+ bytes=%d\r?$"%(11 if edge else 6),mark)

    def paste_line(allowed):
        mark=len(serial)
        if edge: k.tap("insert","shift")
        else: k.tap("v",["ctrl","shift"])
        result=b"queued bytes=" if allowed else b"rejected "
        expect(rb"^\[Terminal\] paste "+result,mark)

    display.pointer(0,0)
    capture("desktop")
    if edge:
        k.line(PRINTF)
        capture("output")
        display.drag(300,110,-33,-18)
        capture("reverse")
    else:
        k.line("echo Island")
        capture("out")
        display.drag(267,92,41,0)
        capture("select")
    copy_selection()
    capture("copy")
    display.click(42,220,2)
    expect(rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0")
    capture("watch")
    choose(109,"menu")
    capture("new")
    k.tap("v","ctrl")
    capture("pasted")
    if edge:
        k.tap("a","ctrl")
        k.line("abcdefgh",False)
        capture("seed")
        for i in range(6):
            k.tap("a","ctrl")
            k.tap("c","ctrl")
            k.tap("end")
            k.tap("v","ctrl")
            capture("double"+str(i+1))
    else:
        k.line(" trip",False)
    k.tap("a","ctrl")
    k.tap("c","ctrl")
    capture("limit" if edge else "copied")
    choose(77,"shellmenu")
    if edge:
        paste_line(True)
        capture("accepted")
        k.tap("u","ctrl")
        capture("clear")
    else:
        capture("shell")
        k.line("echo ",False)
        paste_line(True)
        capture("paste")
        k.tap("ret")
        capture("result")
        display.click(285,127,2)
        capture("word")
        copy_selection()
        capture("second")
    choose(109,"editmenu")
    k.tap("end")
    if edge:
        k.line("x",False)
    else:
        k.tap("ret")
        k.tap("v","ctrl")
        capture("wordpaste")
    k.tap("a","ctrl")
    k.tap("c","ctrl")
    if edge: capture("tooBig")
    k.tap("s","ctrl")
    capture("save")
    k.line((EDGE if edge else NORMAL)[0])
    expect(rb"^\[AEdit\] publish .*error=0")
    expect(rb"^\[FileBrowser\] layout generation=2 path=/home/guest/Desktop/Work icons=1 error=0")
    capture("saved" if edge else "named")
    choose(77,"returnmenu")
    paste_line(False)
    capture("refused" if edge else "reject")
    k.line("echo clean" if edge else "echo Done")
    capture("prompt" if edge else "final")
    choose(186,"quit")


def readback(uart,wait,serial,edge):
    mark=len(serial)
    filename,lines=EDGE if edge else NORMAL
    command=(f'while IFS= read -r l || [[ -n "$l" ]]; do echo "XNU_CLIP=$l"; '
             f'done <{WORK}/{filename}\n')
    uart.sendall(command.encode())
    end=wait(rb"bash-5\.3\$ ",mark,12)
    if re.findall(rb"^XNU_CLIP=([^\r\n]*)\r?$",serial[mark:end.start()],re.M)!=lines:
        raise RuntimeError("clipboard readback mismatch")


def frames_ok(frames,expected,edge):
    rgb={name:value["rgb"] for name,value in frames.items()}
    pairs=[("output","copy")] if edge else [("out","copy"),("result","second")]
    if (rgb!=expected or len(rgb)!=(28 if edge else 24) or
            len(set(rgb.values()))!=len(rgb)-len(pairs) or
            any(rgb[a]!=rgb[b] for a,b in pairs)):
        raise RuntimeError("missing clipboard state or incorrect selection cleanup")


def receipts(trace,pids,edge):
    if set(pids)!={"SyllableSession","AppServer","Dock","Desktop","Terminal","FileBrowser","AEdit"}:
        raise RuntimeError("unexpected replacement client")
    term,ed,owner=pids["Terminal"],pids["AEdit"],pids["SyllableSession"]
    def put(pid,n): return f"[clipboard] set owner={pid} bytes={n}"
    def get(pid,n): return f"[clipboard] get owner={pid} message={71+n}"
    def focus(pid): return f"[spaces] reveal session={owner} owner={pid} from=0 to=0 restore=0 active=1"
    path,lines=EDGE if edge else NORMAL
    start=11 if edge else 6
    end=len(b"\n".join(lines))
    accepted=512 if edge else 11
    expected=[put(term,start),get(ed,start)]
    if edge:
        for n in (8,16,32,64,128,256):
            expected.extend((put(ed,n),get(ed,n)))
    expected.extend((put(ed,accepted),focus(term),get(term,accepted),
                     f"[Terminal] paste queued bytes={accepted}"))
    if edge:
        expected.append(focus(ed))
    else:
        expected.extend((put(term,6),focus(ed),get(ed,6)))
    expected.extend((put(ed,end),f"[AEdit] publish pid={ed} name={path} bytes={end} replace=0 error=0",
                     focus(term),get(term,end),
                     "[Terminal] paste rejected "+("length=513" if edge else "non-printable")))
    prefixes=("[clipboard] ","[spaces] reveal ","[Terminal] paste ","[AEdit] publish ")
    if [line for line in trace.splitlines() if line.startswith(prefixes)]!=expected:
        raise RuntimeError("wrong clipboard order, size, peer, focus or paste result")
    return end


def run(disk,dest,smp,bios,edge):
    dest.mkdir(exist_ok=True)
    result,trace=drive_session(disk,dest,smp,bios,False,"Clipboard",LIMIT if edge else ORACLE,
        lambda *args: exercise(*args,edge),lambda *args: frames_ok(*args,edge),
        work=True,switcher=True,post_session=lambda *args: readback(*args,edge))
    verify_session(trace,result,live=True)
    verify_menu_actions(trace,("43534544","4353544d","43534544","4353544d","43534c47"))
    length=receipts(trace,result["pids"],edge)
    nkeys=len(PRINTF)+1+512+1+len("echo clean")+1 if edge else len("echo Island\necho Island trip\necho Done\n")
    if ([(s["keys"],s["signal"]) for s in result["shells"]]!=[(nkeys,1)] or
            [e["path"] for e in result["editors"]]!=["(new)"]):
        raise RuntimeError("unintended PTY input or wrong editor")
    check_accounting(result["baseline"],result["final"],False,expected_nodes=1,expected_bytes=length)
    return result


def session(disk,dest,smp,bios,live=False):
    if live: raise ValueError("use spaces for live Clipboard")
    return run(disk,dest,smp,bios,False)


def boundaries(disk,dest,smp,bios):
    return run(disk,dest,smp,bios,True)
