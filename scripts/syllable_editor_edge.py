# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""AEdit byte/UTF-8 boundaries on an isolated, augmented newc image."""
import json
import re
import runpy
import stat
from syllable_apps import ROOT, sha
from syllable_probe import resource_snapshot
from syllable_session import guest, private_disk
from syllable_studio import ORACLE
from syllable_terminal import Display, Keyboard


def make_fixture(original,target):
    append=runpy.run_path(str(ROOT/"scripts/make-newc-initrd.py"))["append_entry"]
    # The first character that cannot fit a 512-byte draw request spans
    # bytes 511/512. The first tab follows another 483 bytes of text.
    data=b"A"*511+"\u00f1".encode()+b"B"*480+b"XNU\t456\n"+b"0123456789"*299
    data+=b"z"*(4096-len(data)-9)+b"CaribeOS\n"
    if len(data)!=4096: raise ValueError("wrong boundary fixture")
    extra=bytearray()
    for ino,(name,body) in enumerate((("stress.note",data),("overflow.note",data+b"x"),
                                     ("binary.note",b"ab\0cd"),("invalid.note",b"bad:\xc3!")),1001):
        append(extra,name,body,stat.S_IFREG|0o444,ino)
    if len(extra)+original.stat().st_size>16*1024*1024: raise ValueError("edge image exceeds CBX limit")
    target.write_bytes(extra+original.read_bytes())


def check_images(frames):
    for a,b in (("start","emptyCut"),("right","full"),("start","home")):
        if frames[a]["rgb"]!=frames[b]["rgb"]: raise RuntimeError("editor changed on "+b)
    if frames["start"]["body"]!=frames["restored"]["body"]:
        raise RuntimeError("full-capacity clipboard failed to round-trip")
    if len({frames[s]["body"] for s in ("start","cut","right","last","selection")})!=5:
        raise RuntimeError("incomplete edge exercise")


def exercise(display,expect,capture,serial):
    keys=Keyboard(display)
    def action(key,name,mod=None):
        keys.tap(key,mod)
        capture(name)
    display.pointer(0,0)
    capture("start")
    action("x","emptyCut","ctrl")
    action("end","right")
    action("x","full")
    keys.tap("down")
    action("end","last")
    action("home","home","ctrl")
    action("a","selection","ctrl")
    mark=len(serial)
    action("x","cut","ctrl")
    expect(rb"^\[clipboard\] set owner=\d+ bytes=4096\r?\n",mark)
    action("v","paste","ctrl")
    expect(rb"^\[clipboard\] get owner=\d+ message=4167\r?\n",mark)
    action("home","restored","ctrl")
    display.click(108,114)


def session(kernel,fixture,dest,smp,bios):
    import hashlib
    dest.mkdir(exist_ok=True)
    display=Display(dest)
    expected=json.loads(ORACLE.read_text())["edge"]
    frames={}
    def capture(name):
        img,digest=display.stable(name,expected[name])
        body=img.crop((101,125,613,501))
        frames[name]=dict(png=sha(dest/(name+".png")),rgb=digest,body=hashlib.sha256(body.tobytes()).hexdigest())
    with private_disk(kernel,fixture) as disk, guest(
            disk,smp,bios,dest,display,native_pty=True,exec_pool=True,desktop_limits=True) as (uart,wait,serial):
        display.qmp=display.open(display.port)
        before=resource_snapshot(uart,wait,serial)
        start=len(serial)
        try:
            for name in ("overflow","binary","invalid"):
                mark=len(serial)
                uart.sendall(f"/bin/AEdit /{name}.note; echo REJECT=$?\n".encode())
                wait(rb"^\[AEdit\] load failed\r?\n",mark,12)
                end=wait(rb"^REJECT=2\r?\n",mark,12)
                wait(rb"bash-5\.3\$ ",end.end())
            mark=len(serial)
            uart.sendall(b"/bin/appserver & s=$!; read a; /bin/AEdit /stress.note; echo EDIT_STATUS=$?; "
                         b"read a; kill -TERM $s; wait $s; echo SERVER_REAP=$?\n")
            wait(rb"^\[AppServer\] native request port \d+ ready",mark,15)
            uart.sendall(b"go\n")
            owner=wait(rb"^\[AEdit\] controller=(\d+) worker=(\d+) bytes=4096 path=/stress.note\r?\n",mark,22)
            exercise(display,wait,capture,serial)
            end=wait(rb"^EDIT_STATUS=0\r?\n",owner.end(),16)
            uart.sendall(b"go\n")
            server=wait(rb"^SERVER_REAP=0\r?\n",end.end(),16)
            wait(rb"bash-5\.3\$ ",server.end())
            after=resource_snapshot(uart,wait,serial)
            if after["image_free"]!=before["image_free"]: raise RuntimeError("editor image leak")
            uart.sendall(b"exit 0\n")
            wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",server.end())
        except Exception:
            try: display.capture("failed")
            except Exception as exc: print("edge diagnosis:",exc,flush=True)
            raise
    check_images(frames)
    if set(expected)!=set(frames): raise RuntimeError("incomplete editor scanouts")
    trace=serial[start:].decode(errors="replace")
    pid=int(owner[1])
    if (not 0x40000000<=int(owner[2])<0x80000000 or trace.count("[AEdit] load failed")!=3 or
            trace.count("[AEdit] controller=")!=1 or trace.count("[AEdit] window worker joined PASS")!=1 or
            trace.count(f"[AppServer] joined app worker owner={pid}")!=1 or
            re.findall(r"^\[clipboard\] ([^\r\n]+)",trace,re.M)!=[
                f"set owner={pid} bytes=4096",f"get owner={pid} message=4167"] or
            any(x in trace for x in ("[AppServer] rejected","Error:","failed to send","input event loss",
                                     "unexpected trap","fatal user signal","panic(cpu","render not acknowledged"))):
        raise RuntimeError("bad editor boundary receipt")
    return dict(frames=frames,serialSha256=sha(dest/"serial.txt"),baseline=before,final=after,
                rejected=3,roundTripBytes=4096,editor=pid,worker=int(owner[2]))
