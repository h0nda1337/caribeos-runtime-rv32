# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Drive the upstream Syllable aterm view exclusively through virtio input."""
import hashlib
import json
import re
import time
from syllable_apps import sha
from syllable_dock import ORACLE as DOCK_ORACLE, session_receipt, verify_menu_actions
from syllable_gallery import Display
from syllable_probe import resource_snapshot
from syllable_session import guest

ORACLE=DOCK_ORACLE.with_name("terminal-scanouts.json")


def terminal_sizes(trace,controllers):
    """Pair TermView notifications with the PTY readback of the same live owner."""
    sizes={}
    owner=pending=None
    for line in trace.splitlines():
        if not line.startswith("[Terminal] "): continue
        if line.startswith("[Terminal] controller="):
            current=int(line.split("=",1)[1].split()[0])
            if owner is not None or current in sizes:
                raise RuntimeError("overlapping Terminal controllers")
            owner=current
            sizes[owner]=[]
        elif line.startswith("[Terminal] TermView "):
            event=re.fullmatch(r"\[Terminal\] TermView columns=(\d+) rows=(\d+)",line)
            if not owner or pending or not event: raise RuntimeError("unpaired TermView")
            pending=tuple(map(int,event.groups()))
        elif line.startswith("[Terminal] PTY geometry "):
            event=re.fullmatch(r"\[Terminal\] PTY geometry owner=(\d+) cells=(\d+)x(\d+) "
                               r"pixels=(\d+)x(\d+) readback=1",line)
            if not event: raise RuntimeError("missing PTY readback")
            pid,cols,rows,w,h=map(int,event.groups())
            if (pid!=owner or (cols,rows)!=pending or not 10<=cols<=128 or not 2<=rows<=64 or
                    not 1<=w<=2048 or not 1<=h<=2048):
                raise RuntimeError("wrong PTY geometry or owner")
            sizes[owner].append((cols,rows,w,h))
            pending=None
        elif line.startswith("[Terminal] window worker joined"):
            if not owner or pending or sizes[owner][:1]!=[(64,20,512,352)]:
                raise RuntimeError("missing initial Terminal size or readback")
            owner=None
    if owner is not None or list(sizes)!=controllers:
        raise RuntimeError("unmatched PTY dimensions")
    return sizes


def verify_shells(trace,pids,live=False):
    def matches(pattern):
        return re.findall("^"+pattern+r"\r?$",trace,re.M)
    def once(pattern):
        if len(matches(pattern))!=1: raise RuntimeError("missing or duplicate: "+pattern)
    def child(pid,parent,image):
        once(rf"\[linux-clone\] real task/thread child pid={pid} parent={parent} affinity=cpu0")
        once(rf"\[linux-process\] fork child pid={pid} entered U-mode cpu=0")
        once(rf"\[linux-exec\] execve path=/bin/{image} transactional commit pid={pid} generation=1 .* PASS")
    controllers=[pid for name,pid in pids.items() if name.split(":")[0]=="Terminal"]
    bindings=matches(r"\[Terminal\] controller=(\d+) worker=(\d+) shell=(\d+)")
    master=matches(r"\[Terminal\] PTY master child=(\d+) sid=pgid=child")
    ends=matches(r"\[Terminal\] reaped Bash pid=(\d+) exit=(-?\d+) signal=(\d+)")
    joined=matches(r"\[Terminal\] window worker joined paints=(\d+) keys=(\d+) closed=([01]) PASS")
    if (not controllers or controllers!=[int(b[0]) for b in bindings] or
            master!=[b[2] for b in bindings] or master!=[end[0] for end in ends] or
            len(joined)!=len(bindings) or len(set(master))!=len(bindings) or
            len({b[1] for b in bindings})!=len(bindings)):
        raise RuntimeError("unmatched controllers, workers, PTYs or shells")
    sizes=terminal_sizes(trace,controllers)
    shells=[]
    for binding,end,stats in zip(bindings,ends,joined):
        owner,worker,pid=map(int,binding)
        paints,keys,closed=map(int,stats)
        if (not paints or pid<=2 or pid in pids.values() or not 0x40000000<=worker<0x80000000):
            raise RuntimeError("invalid terminal identity or paint count")
        child(pid,owner,"bash")
        shells.append(dict(pid=pid,owner=owner,worker=worker,keys=keys,paints=paints,
                           exit=int(end[1]),signal=int(end[2]),decoration=bool(closed),
                           geometry=sizes[owner]))
    if not live:
        # Each Ctrl+C contributes exactly one ETX. A modifier is not a NUL.
        if ([(s["exit"],s["signal"],s["decoration"],s["keys"]) for s in shells]!=
                [(0,0,False,90),(-1,1,True,54),(-1,1,False,143)]):
            raise RuntimeError("wrong input, exit, hangup or decoration")
        once(rf"\[session\] stop Terminal pid={controllers[-1]} via M_QUIT")
        commands=matches(r"\[linux-exec\] execve path=/bin/(tty|uname|ls|cat|wc|head|sleep|clear|caribectl)"
                         r" transactional commit pid=(\d+) generation=1 .* PASS")
        names=[name for name,_ in commands]
        if (names[:5]!=["tty","uname","ls","ls","cat"] or sorted(names[5:7])!=["cat","wc"] or
                names[7:]!=["head","sleep","clear","caribectl"]):
            raise RuntimeError("wrong tools, pipeline or execution order")
        seen=set(pids.values())|{s["pid"] for s in shells}
        for name,pid in commands:
            if int(pid) in seen: raise RuntimeError("reused command PID")
            seen.add(int(pid))
            child(int(pid),shells[-1]["pid"],name)
            once(rf"\[linux-process\] pid={pid} state=ZOMBIE .*")
        sleeper=commands[8][1]
        once(r"\[linux\] exit signal=2")
        if not re.search(rf"^\[linux-exec\] execve path=/bin/sleep transactional commit pid={sleeper} .* PASS\r?\n"
                         rf"\[linux\] exit signal=2\r?\n\[linux-process\] pid={sleeper} state=ZOMBIE ",trace,re.M):
            raise RuntimeError("SIGINT did not terminate sleep")
        if any(marker in trace for marker in ("5.3.5(1)-release","echo $BASH_VERSION","[stage1-caribectl] done",
                                              "CaribeOS:~$","/dev/pts/0","NAME=CaribeOS","cat caribe.note")):
            raise RuntimeError("terminal traffic leaked to serial")
    return shells


def verify_tasks(trace,shells):
    lines=[line for line in trace.splitlines() if line.startswith("[tasks] ")]
    ids=re.findall(r"^\[tasks\] add target=([1-9]\d*) visible=1 minimized=0\r?$",trace,re.M)
    if len(ids)!=5 or len(set(ids))!=5: raise RuntimeError("invalid terminal task targets")
    a,b,c,browser,about=ids
    def event(op,target,visible=1,mini=0):
        return f"[tasks] {op} target={target} visible={visible} minimized={mini}"
    def activate(target,shell,restore):
        return f"[tasks] activate target={target} owner={shell['owner']} restore={restore} visible=1"
    if lines[1:]!=[event("add",a),event("update",a,0,1),activate(a,shells[0],1),event("update",a),
                   event("remove",a,0),event("add",b),event("remove",b,0),
                   event("add",c),event("add",browser),event("add",about),activate(c,shells[-1],0),
                   event("remove",c,0),event("remove",browser,0),event("remove",about,0)]:
        raise RuntimeError("unexpected AppServer task lifecycle")
    def icon(target,title="Terminal",mini=0):
        return f"[Dock] task target={target} minimized={mini} title={title}"
    def remove(target): return f"[Dock] task removed target={target}"
    updates=[line for line in trace.splitlines() if line.startswith("[Dock] task ")]
    if updates!=[icon(a),icon(a,mini=1),icon(a),remove(a),icon(b),remove(b),icon(c),
                icon(browser,"/usr"),icon(about,"Acerca de CaribeOS"),remove(c),remove(browser),remove(about)]:
        raise RuntimeError("lost Dock notification")
    return list(map(int,ids))


def check_scanouts(frames,expected):
    if {k:v["rgb"] for k,v in frames.items()}!=expected:
        raise RuntimeError("unexpected terminal scanout")
    for first,second in (("shell","restored"),("empty","empty2"),("initial","start2"),
                         ("initial","start3"),("menu","menu2"),("initial","cleared")):
        if frames[first]["rgb"]!=frames[second]["rgb"]:
            raise RuntimeError("not restored: "+first)


class Keyboard:
    """Press real keys using QEMU's US layout; the guest owns all editing."""
    shifted={"$":"4","%":"5","(":"9",")":"0","*":"8","_":"minus","|":"backslash","!":"1",":":"semicolon",
             ">":"dot","<":"comma","?":"slash",'"':"apostrophe","+":"equal","{":"bracket_left","}":"bracket_right"}
    plain={" ":"spc","/":"slash",".":"dot","-":"minus","'":"apostrophe","[":"bracket_left",
           "]":"bracket_right","\\":"backslash",";":"semicolon","=":"equal",",":"comma"}

    def __init__(self,display):
        self.display=display

    def tap(self,name,mod=None):
        def key(n,d): return {"type":"key","data":{"key":{"type":"qcode","data":n},"down":d}}
        chord=([mod] if isinstance(mod,str) else list(mod or ()))+[name]
        for down in (True,False):
            ops=[key(n,down) for n in (chord if down else reversed(chord))]
            self.display.qmp.call("input-send-event",events=ops)
            time.sleep(.04)

    def line(self,value,submit=True):
        for c in value:
            name=self.shifted.get(c,self.plain.get(c,c.lower()))
            self.tap(name,"shift" if c.isupper() or c in self.shifted else None)
        if submit: self.tap("ret")


def exercise_tools(keys,expect,capture,serial):
    for command,frame in (("tty","tty"),("uname -m","machine"),("ls -F /usr","usr"),
                          ("cd /usr/lib","cwd"),("ls","library"),("cat caribe.note","note"),
                          ("cat caribe.note | wc -l","pipeline"),("head -n 1 /etc/os-release","system")):
        keys.line(command)
        capture(frame)
    mark=len(serial)
    keys.line("sleep 15")
    expect(rb"^\[linux-exec\] execve path=/bin/sleep transactional commit",mark)
    time.sleep(.5)
    keys.tap("c","ctrl")
    expect(rb"^\[linux\] exit signal=2",mark)
    time.sleep(.7)
    keys.line("echo $?")
    capture("sigint")
    keys.line("cd; clear")
    capture("cleared")



def exercise(display,expect,capture,serial):
    keys=Keyboard(display)
    def select(y,pattern,name=None):
        mark=len(serial)
        display.click(15,15)
        expect(rb"^\[menu\] opened by application controller",mark)
        if name: capture(name)
        display.click(45,y)
        expect(rb"^\[menu\] window worker joined PASS",mark)
        expect(pattern,mark)
    display.pointer(0,0)
    capture("initial")
    keys.line("echo $BASH_VERSION")
    keys.line("echo $((6*7))")
    keys.line("pwz",False)
    keys.tap("backspace")
    keys.line("d")
    keys.tap("up")
    keys.tap("ret")
    capture("editing")
    keys.line("cd /usr/lib")
    keys.line("echo *")
    keys.line("echo cancel",False)
    capture("cancel")
    keys.tap("c","ctrl")
    time.sleep(.45)
    keys.line("echo ready")
    capture("shell")
    mark=len(serial)
    display.click(573,108)
    expect(rb"^\[tasks\] update target=\d+ visible=0 minimized=1",mark)
    capture("minimized")
    display.click(45,15)
    expect(rb"^\[tasks\] activate target=\d+ owner=\d+ restore=1 visible=1",mark)
    capture("restored")
    keys.line("exit")
    expect(rb"^\[session\] reaped Terminal pid=\d+ exit=0",mark)
    capture("empty")
    select(77,rb"^\[Terminal\] PTY master child=\d+ sid=pgid=child","menu")
    capture("start2")
    keys.line("cancel",False)
    keys.tap("home")
    keys.line("echo ",False)
    keys.tap("end")
    capture("home")
    keys.tap("c","ctrl")
    time.sleep(.45)
    keys.line(r"printf '\033[1;33;44mCaribeOS\033[0m\n'")
    capture("ansi")
    mark=len(serial)
    display.click(150,109)
    expect(rb"^\[session\] reaped Terminal pid=\d+ exit=0",mark)
    capture("empty2")
    select(77,rb"^\[Terminal\] PTY master child=\d+ sid=pgid=child","menu2")
    capture("start3")
    exercise_tools(keys,expect,capture,serial)
    select(47,rb"^\[FileBrowser\] layout generation=1 path=/usr icons=2 error=0")
    capture("mix0")
    select(122,rb"^\[syllable-label\] paint=\d+ epoch=0")
    capture("mix1")
    mark=len(serial)
    display.click(45,15)
    expect(rb"^\[tasks\] activate target=\d+ owner=\d+ restore=0 visible=1",mark)
    keys.line("caribectl")
    expect(rb"^\[linux-exec\] execve path=/bin/caribectl transactional commit",mark)
    capture("mixed")
    select(150,rb"^\[session\] stop Terminal pid=\d+ via M_QUIT","quit")


def drive_session(disk,dest,smp,bios,live,label,oracle,exercise,check_scanouts,*,rtc_base=None,
                  work=False,post_session=None,switcher=False,compose=False,wallpaper=False):
    """Shared QEMU lifecycle for profiles with a native Terminal on a PTY."""
    display=Display(dest)
    expected={} if live else json.loads(oracle.read_text())["sha256"]
    frames={}
    def capture(name,*,dynamic=False):
        if dynamic:
            image=display.capture(name)
            digest=hashlib.sha256(image.tobytes()).hexdigest()
        else:
            image,digest=display.stable(name,expected[name])
        frames[name]={"png":sha(dest/(name+".png")),"rgb":digest}
        return image
    with guest(disk,smp,bios,dest,display,visible=live,native_pty=True,exec_pool=True,
               desktop_limits=True,rtc_base=rtc_base,work=work) as (uart,wait,serial):
        if b"[linux-exec] pooled image slots=16 frames=3840" not in serial:
            raise RuntimeError("wrong exec profile")
        display.qmp=display.open(display.port)
        before=resource_snapshot(uart,wait,serial,full=work)
        if work and before.get("work_nodes")!=0:
            raise RuntimeError("an empty native Work mount is required")
        start=len(serial)
        clock=b"CARIBE_DOCK_CLOCK=1 " if live or rtc_base is not None else b""
        spaces=b"CARIBE_DOCK_SWITCHER=1 " if switcher else b""
        buffers=b"CARIBE_COMPOSE=1 " if compose else b""
        picture=b"CARIBE_WALLPAPER=1 " if wallpaper else b""
        uart.sendall(clock+picture+spaces+buffers+b"/bin/caribe-session; echo SESSION_STATUS=$?\n")
        status=rb"^SESSION_STATUS=(\d+)\r?\n"
        def expect(pattern,mark=start):
            hit=wait(pattern+b"|"+status,mark,18)
            if hit[0].startswith(b"SESSION_STATUS"): raise RuntimeError("early session termination")
        try:
            expect(rb"^\[Terminal\] PTY master child=\d+ sid=pgid=child")
            if live:
                print(f"Syllable {label} ready. Use Quit in the Dock to finish.",flush=True)
            else:
                exercise(display,expect,capture,serial)
            end=wait(status,start,86400 if live else 30)
            if end[1]!=b"0": raise RuntimeError("session teardown failed")
            if not live:
                capture("closed")
                check_scanouts(frames,expected)
            wait(rb"bash-5\.3\$ ",end.end())
            if not live and post_session:
                post_session(uart,wait,serial)
            after=resource_snapshot(uart,wait,serial,full=work)
            if before["image_free"]!=after["image_free"] or (not live and not after["image_loans_peak"]):
                raise RuntimeError("image leak or missed memory pressure")
            uart.sendall(b"exit 0\n")
            wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",end.end())
        except Exception:
            if not live:
                try:
                    display.capture("failed")
                    regs=display.qmp.call("human-monitor-command",**{"command-line":"info registers"})
                    (dest/"registers.txt").write_text(regs)
                except Exception as exc: print("diagnostic:",exc,flush=True)
            print(serial[start:].decode(errors="replace")[-1100:],flush=True)
            raise
    result=session_receipt(serial,smp,bios!="default",live=True,tasks=True,expanded=True)
    trace=serial.decode(errors="replace")
    result.update(serialSha256=sha(dest/"serial.txt"),frames=frames,baseline=before,final=after)
    return result,trace


def session(disk,dest,smp,bios,live=False):
    result,trace=drive_session(disk,dest,smp,bios,live,"Terminal",ORACLE,exercise,check_scanouts)
    shells=verify_shells(trace,result["pids"],live)
    if not live:
        verify_menu_actions(trace,("4353544d","4353544d","43534f50","43534142","43534c47"))
        logout=f"[session] logout requested by Dock pid={result['pids']['Dock']}"
        if result["menus"]!=5 or trace.splitlines().count(logout)!=1:
            raise RuntimeError("incomplete menu sequence")
        result["taskTargets"]=verify_tasks(trace,shells)
    return dict(result,shells=shells)
