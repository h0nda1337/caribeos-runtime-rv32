# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Verify the original BitmapImage draw path at the QEMU display, outside the guest."""
import hashlib
import io
from functools import partial
from pathlib import Path
import runpy
import subprocess
import time
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]

def blend(rgb,a,bg):
    # The scalar DisplayDriver combines red and blue in one unsigned RV32 word.
    if a==255: return tuple(rgb)
    if not a: return bg
    dst=(bg[0]<<16)|(bg[1]<<8)|bg[2]
    src=(rgb[0]<<16)|(rgb[1]<<8)|rgb[2]
    def pair(mask):
        delta=((src&mask)-(dst&mask))*a
        return ((dst&mask)+((delta&0xffffffff)>>8))&mask
    color=pair(0xff00ff)|pair(0xff00)
    return (color>>16,(color>>8)&255,color&255)

def reference(root,revision,icons):
    bg=(226,237,239)
    surface=Image.new("RGB",(352,144),bg)
    for i,row in enumerate(icons):
        blob=subprocess.check_output(["git","-C",root/"build/syllable-upstream-audit","cat-file","blob",
                                    revision+":system/apps/desktop/file_browser/"+row["name"]])
        with Image.open(io.BytesIO(blob)) as src:
            rgba=src.convert("RGBA")
        if rgba.size!=(row["width"],row["height"]) or hashlib.sha256(rgba.tobytes("raw","BGRA")).hexdigest()!=row["rawSha256"]:
            raise ValueError("unexpected source image: "+row["name"])
        x0=44+88*(i%4)-rgba.width//2
        y0=36+72*(i//4)-rgba.height//2
        for y in range(rgba.height):
            for x in range(rgba.width):
                *rgb,a=rgba.getpixel((x,y))
                pixel=blend(rgb,a,bg)
                surface.putpixel((x0+x,y0+y),pixel)
    return surface

class Display:
    def __init__(self,dest):
        api=runpy.run_path(str(ROOT/"scripts/test-graphics.py"))
        self.dest=dest
        self.port=api["free_port"]()
        self.open=api["Qmp"]
        # Parallel suites share case names and labels (e.g. opensbi-smp1/menu).
        # Keep each QEMU instance's short PPM path separate until PIL closes it.
        self.path=partial(api["qmp_capture_path"],f"{dest.resolve()}:{self.port}")
        self.qmp=None
    def options(self):
        return ["-qmp",f"tcp:127.0.0.1:{self.port},server=on,wait=off","-device","virtio-gpu-device",
                "-device","virtio-keyboard-device","-device","virtio-tablet-device"]
    def pointer(self,x,y):
        events=[{"type":"abs","data":{"axis":ax,"value":pos*32767//limit}}
                for ax,pos,limit in (("x",x,799),("y",y,599))]
        self.qmp.call("input-send-event",events=events)
        time.sleep(.25)
    def click(self,x,y,count=1,*,button="left"):
        self.pointer(x,y)
        for down in (True,False)*count:
            self.qmp.call("input-send-event",events=[{"type":"btn","data":{"down":down,"button":button}}])
            time.sleep(.085)
        self.pointer(0,0)
    def key(self,name):
        for down in (True,False):
            self.qmp.call("input-send-event",events=[{"type":"key","data":{
                "down":down,"key":{"type":"qcode","data":name}}}])
            time.sleep(.085)
    def drag(self,x,y,dx,dy,steps=4):
        self.pointer(x,y)
        self.qmp.call("input-send-event",events=[{"type":"btn","data":{"down":True,"button":"left"}}])
        try:
            time.sleep(.15)
            for i in range(1,steps+1):
                self.pointer(x+dx*i//steps,y+dy*i//steps)
        finally:
            self.qmp.call("input-send-event",events=[{"type":"btn","data":{"down":False,"button":"left"}}])
        time.sleep(.15)
        self.pointer(0,0)
    def capture(self,name):
        time.sleep(.65)
        path=self.path(name)
        try:
            self.qmp.call("screendump",filename=str(path))
            with Image.open(path) as frame: img=frame.convert("RGB")
        finally:
            for attempt in range(4):
                try:
                    path.unlink(missing_ok=True)
                    break
                except PermissionError:
                    if attempt==3: raise
                    time.sleep(.05*(attempt+1))
        if img.size!=(800,600): raise RuntimeError("incorrect scanout geometry")
        img.save(self.dest/(name+".png"))
        return img
    def stable(self,name,expected,box=None):
        # M_PAINT can precede the final virtio-gpu flush. Verify two consecutive
        # scanouts, retaining the last one for diagnosis on failure.
        deadline=time.monotonic()+7
        matches=0
        while True:
            image=self.capture(name)
            region=image if box is None else image.crop(tuple(box))
            digest=hashlib.sha256(region.tobytes()).hexdigest()
            matches=matches+1 if digest==expected else 0
            if matches==2: return image,digest
            if time.monotonic()>=deadline: raise RuntimeError("unstable "+name+" scanout "+digest)
    def begin(self):
        self.qmp=self.open(self.port)
        self.pointer(0,0)
        self.baseline=self.capture("idle")
    def painted(self,model):
        surface=self.capture("icons").crop((144,128,496,272))
        if surface.tobytes()!=model.tobytes():
            bad=[(x,y) for y in range(surface.height) for x in range(surface.width)
                 if surface.getpixel((x,y))!=model.getpixel((x,y))]
            first=bad[0]
            raise RuntimeError(f"{len(bad)} pixels differ, first {first}: got {surface.getpixel(first)}, "
                               f"expected {model.getpixel(first)} in {self.dest}")
        self.pointer(150,116)
        for down in (True,False):
            self.qmp.call("input-send-event",events=[{"type":"btn","data":{"down":down,"button":"left"}}])
            time.sleep(.25)
        self.pointer(0,0)
    def verify_closed(self):
        if self.capture("closed").tobytes()!=self.baseline.tobytes(): raise RuntimeError("desktop not restored")
        return {n:hashlib.sha256((self.dest/(n+".png")).read_bytes()).hexdigest() for n in ("idle","icons","closed")}
    def close(self):
        if self.qmp: self.qmp.close()
