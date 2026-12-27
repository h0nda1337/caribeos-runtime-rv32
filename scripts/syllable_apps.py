# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Link the pinned Syllable applications against the native RV32 image library."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import shutil
import struct
from syllable_filebrowser import LIB, PREFIX, catalog_ids, undefined_symbols

ROOT=Path(__file__).resolve().parents[1]
WS=ROOT.parent.parent
BASE=ROOT/"build/syllable-png-frontier"
FB=BASE/"filebrowser"
OUT=ROOT/"build/syllable-apps"
AUDIT=runpy.run_path(str(ROOT/"scripts/audit-syllable-server-compile.py"))
REV=AUDIT["REV"]
GIT=["git","-C",AUDIT["REPO"]]
PATCHES=ROOT/"ports/syllable/server-patches"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def browser_adapter():
    base=ROOT/"ports/syllable/server-native"
    return {name:sha(base/name) for name in (
        "caribe_watch.h","caribe_directory.h","caribe_directory.cpp","caribe_icons.h",
        "caribe_session.h","caribe_workfile.h")}

def browser_headers():
    return {name:sha(OUT/"filebrowser"/name) for name in (
        "application.h","mainwindow.h","messages.h","toolbar.h","resources/FileBrowser.h")}

def check(path,digest):
    if sha(path)!=digest:
        raise ValueError("stale input: "+str(path))

def prepare():
    for var in ("TEMP","TMP","TMPDIR"): os.environ[var]=str(WS/"tmp")
    os.environ["PATH"]=os.pathsep.join([str(WS/"msys64/ucrt64/bin"),str(WS/"msys64/usr/bin"),os.environ["PATH"]])
    os.environ["CARIBE_MUSL_SYSROOT"]=str(ROOT/"build/musl-heap-rv32-sysroot")
    OUT.mkdir(exist_ok=True)
    if subprocess.check_output([*GIT,"rev-parse","HEAD"],text=True).strip()!=REV:
        raise ValueError("wrong Syllable revision")
    audit=json.loads((BASE/"entry-summary.json").read_text())
    frontier=json.loads((FB/"frontier.json").read_text())
    if audit["upstreamRevision"]!=REV or frontier["revision"]!=REV:
        raise ValueError("need matching PNG profile")
    check(BASE/"appserver.elf",audit["link"]["elfSha256"])
    check(FB/"libsyllable.a",frontier["png"]["librarySha256"])
    check(FB/"FileBrowser.aresources",frontier["resources"]["archiveSha256"])
    archives=[]
    for lib in ("libpng","zlib"):
        archive=FB/"png-libs"/("lib"+lib+"-rv32.a")
        check(archive,frontier["png"]["dependencies"][lib]["archiveSha256"])
        archives.append(archive)
    runtime=[BASE/n for n in ("peer-caribe_peer.o","peer-messenger.o","peer-message.o","dbprintf.o",
                              "caribe_gui_threads.o")]
    runtime+=[ROOT/"build"/n for n in ("native-cxx-context/eh_globals.o","native-cxx-context/eh_alloc.o",
                                       "syllable_cxx_context.o","syllable_heap_runtime.o")]
    native=[ROOT/"build"/("libcaribe-syllable-"+u+".a") for u in
            ("variant","messenger","looper","queue","thread","string","locker","native")]
    native.append(ROOT/"build/freetype-rv32-sysroot/usr/lib/libfreetype.a")
    hashes={r["path"]:r["sha256"] for r in audit["link"]["inputs"]}
    for path in [*runtime,*native]:
        check(path,hashes[path.relative_to(ROOT).as_posix()])
    return [*runtime,"-Wl,--gc-sections",AUDIT["GUI_LINK_GUARDS"],"-Wl,--start-group",FB/"libsyllable.a",*native,
            "-Lbuild/cxx-rv32-sysroot/usr/lib/rv32imac/ilp32","-lstdc++",*archives,"-lm","-Wl,--end-group"]


def git_blob_id(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


class Build:
    def __init__(self):
        self.libs=prepare()
        self.record={"revision":REV,"librarySha256":sha(FB/"libsyllable.a"),"sources":{},"patches":{},"units":{}}
        self.compiler=[str(WS/"msys64/usr/bin/bash.exe"),"scripts/riscv32-musl-cxx.sh",
                       "-I"+str(OUT/"include"),"-I"+str(OUT),*AUDIT["gui_flags"](BASE,True,True,True),
                       "-DO_NOTRAVERSE=O_NOFOLLOW","-DCARIBE_SYLLABLE_READONLY"]
        self.blobs={}
        self.prefetched={}
        for entry in subprocess.check_output([*GIT,"ls-tree","-rz",REV,"system/sys/include",LIB,PREFIX]).split(b"\0"):
            if entry:
                fields,path=entry.split(b"\t",1)
                self.blobs[path.decode()]=fields.split()[2].decode()

    def prefetch(self,names):
        # A single Git process avoids repeated cold starts on the Windows host.
        oids=sorted({self.blobs[name] for name in names}-self.prefetched.keys())
        if not oids: return
        data=subprocess.check_output([*GIT,"cat-file","--batch"],input=("\n".join(oids)+"\n").encode())
        batch=io.BytesIO(data)
        verified={}
        for oid in oids:
            got,kind,size=batch.readline().split()
            if got.decode()!=oid or kind!=b"blob" or not size.isdigit() or int(size)>len(data):
                raise ValueError("wrong Git object "+oid)
            blob=batch.read(int(size))
            if len(blob)!=int(size) or batch.read(1)!=b"\n":
                raise ValueError("short Git object "+oid)
            if git_blob_id(blob)!=oid: raise ValueError("changed Git blob "+oid)
            verified[oid]=blob
        if batch.read(1): raise ValueError("extra Git object")
        self.prefetched.update(verified)

    def source(self,name,local):
        if name not in self.blobs: raise ValueError("unrecognized source "+name)
        path=OUT/local
        if not path.resolve().is_relative_to(OUT.resolve()): raise ValueError("wrong destination")
        data=self.prefetched.get(self.blobs[name])
        if data is None: data=subprocess.check_output([*GIT,"cat-file","blob",REV+":"+name])
        if git_blob_id(data)!=self.blobs[name]:
            raise ValueError("changed source "+name)
        if not name.endswith(".png"):
            data=data.replace(b"\r\n",b"\n")
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        self.record["sources"][name]=sha(path)
        return path

    def patch(self,name,prefix="browser"):
        patch=PATCHES/(prefix+"-"+name+".patch")
        subprocess.run(["git","apply","--directory="+OUT.relative_to(ROOT).as_posix(),patch],cwd=ROOT,check=True)
        self.record["patches"][patch.name]=sha(patch)

    def run(self,inputs,output):
        p=subprocess.run([*self.compiler,*inputs,"-o",output],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        output.with_suffix(".log").write_bytes(p.stdout)
        if not p.returncode and output.suffix==".elf" and output.stem!="session":
            AUDIT["check_gui_heap"](subprocess.check_output(["riscv64-unknown-elf-nm",output],text=True))
        return p

    def unit(self,src):
        local=src.relative_to(OUT) if src.is_relative_to(OUT) else Path("native")/src.name
        obj=OUT/local.with_suffix(".o")
        obj.parent.mkdir(parents=True,exist_ok=True)
        run=self.run(["-c",src],obj)
        result={"sourceSha256":sha(src),"exitCode":run.returncode}
        self.record["units"][local.as_posix()]=result
        if run.returncode:
            diag=re.findall(r"(?:fatal )?error: ([^\r\n]+)",run.stdout.decode(errors="replace"))
            result["diagnostic"]=diag[:4]
            print(src.name,"failed:",diag[:3],flush=True)
            return None
        result["objectSha256"]=sha(obj)
        print(src.name,"compiled",flush=True)
        return obj

    def metrics(self):
        for unit in ("font.cpp","sapplication.cpp"):
            shutil.copyfile(BASE/unit,OUT/unit)
        self.patch("metrics")
        self.patch("font-query")
        self.patch("display")

    def server(self,folder=None,overrides=None,extra=()):
        if folder is None: folder=OUT
        # Reuse audited objects except the explicitly rebuilt protocol units.
        overrides=overrides or {"sapplication.o":OUT/"sapplication.cpp"}
        if "layer.o" not in overrides:
            shutil.copyfile(BASE/"layer.cpp",OUT/"layer.cpp")
            self.patch("layer-lifetime")
            overrides["layer.o"]=OUT/"layer.cpp"
        inputs=json.loads((BASE/"entry-summary.json").read_text())["link"]["inputs"]
        objects=[]
        archives=[]
        original=BASE/"caribe_window_service.o"
        service=ROOT/"ports/syllable/server-native/caribe_window_service.cpp"
        for item in inputs:
            path=ROOT/item["path"]
            if not path.resolve().is_relative_to((ROOT/"build").resolve()):
                raise ValueError("non-build input")
            check(path,item["sha256"])
            if path==original:
                obj=folder/"caribe_window_service.o"
                self.run(["-DCARIBE_SYLLABLE_APPS","-c",service],obj).check_returncode()
                objects.append(obj)
            elif path.parent==BASE and path.name in overrides:
                obj=self.unit(overrides[path.name])
                if not obj: raise ValueError("service compilation failed: "+path.name)
                objects.append(obj)
            elif path.suffix==".o": objects.append(path)
            elif path.suffix==".a": archives.append(path)
            else: raise ValueError("unexpected input")
        if objects.count(folder/"caribe_window_service.o")!=1: raise ValueError("wrong service inventory")
        server=folder/"appserver.elf"
        self.run([*objects,*extra,"-Wl,--gc-sections",AUDIT["GUI_LINK_GUARDS"],"-Wl,--start-group",*archives,
                  "-Lbuild/cxx-rv32-sysroot/usr/lib/rv32imac/ilp32","-lstdc++","-Wl,--end-group"],server).check_returncode()
        self.record["server"]={"elfSha256":sha(server),"adapterSha256":sha(service),
                               "inputsSha256":sha(BASE/"entry-summary.json")}

    def build(self,server_only=False):
        if server_only:
            self.record=json.loads((OUT/"result.json").read_text())
            check(OUT/"FileBrowser-session.elf",self.record["imageSha256"])
            self.metrics()
            self.server()
            (OUT/"result.json").write_text(json.dumps(self.record,indent=2)+"\n")
            return 0
        (OUT/"result.json").write_text('{"linked":false}\n')
        headers=("nodemonitor.h","operations.h","registrar.h","volumes.h")
        menu=("menu.cpp","pixmaps/submenu.hex")
        gui=("button","imagebutton","popupmenu","iconview","icondirview")
        files=[*("gui/"+n+".cpp" for n in gui),"storage/memfile.cpp"]
        images=["gui/pixmaps/"+n for n in ("cd.h","disk.h","file.h","floppy.h","folder.h","arrow.hex")]
        app=["main.cpp","application.cpp","mainwindow.cpp","toolbar.cpp"]
        browser=app+["application.h","mainwindow.h","toolbar.h","messages.h","resources/FileBrowser.cd"]
        self.prefetch([*("system/sys/include/storage/"+name for name in headers),
                       *(LIB+"gui/"+name for name in menu),
                       *(LIB+name for name in (*files,*images,"catalogs/libsyllable.cd")),
                       *(PREFIX+name for name in browser)])
        for name in headers:
            self.source("system/sys/include/storage/"+name,"include/storage/"+name)
        for name in menu:
            self.source(LIB+"gui/"+name,name)
        self.patch("menu","desktop")
        for name in files+images:
            self.source(LIB+name,name)
        catalog=self.source(LIB+"catalogs/libsyllable.cd","catalogs/libsyllable.cd")
        # Only IDs are needed here. The library has escaped newlines in its fallback strings.
        ids=catalog_ids(catalog.read_bytes().replace(b"\\n",b" "))
        catalog.with_suffix(".h").write_text("#pragma once\n#include <util/catalog.h>\n"+
            "".join(f"#define ID_{name} {key}\n" for name,key in ids.items()))
        self.patch("iconview")
        self.patch("directory")
        for name in browser:
            self.source(PREFIX+name,"filebrowser/"+name)
        shutil.copyfile(FB/"resources/FileBrowser.h",OUT/"filebrowser/resources/FileBrowser.h")
        self.patch("application")
        self.patch("watch")
        self.record["browserAdapter"]=browser_adapter()
        self.record["browserHeaders"]=browser_headers()
        self.metrics()
        inputs=[OUT/"font.cpp",OUT/"menu.cpp",*(OUT/name for name in files),ROOT/"ports/syllable/server-native/caribe_directory.cpp",
                *(OUT/"filebrowser"/n for n in app)]
        objs=[self.unit(src) for src in inputs]
        target=OUT/"FileBrowser.elf"
        if None not in objs:
            result=self.run([*objs,*self.libs],target)
            missing=undefined_symbols(result.stdout)
            self.record.update(linked=not result.returncode,missing=missing)
            print("FileBrowser:",len(missing),"unresolved symbols",flush=True)
            if not result.returncode:
                packed=OUT/"FileBrowser-session.elf"
                subprocess.run(["riscv64-unknown-elf-objcopy","--add-section",".aresources="+str(FB/"FileBrowser.aresources"),
                                "--set-section-flags",".aresources=readonly,contents",target,packed],check=True)
                elf=packed.read_bytes()
                if (elf[:6]!=b"\x7fELF\x01\x01" or struct.unpack_from("<HH",elf,16)!=(2,243) or
                        subprocess.check_output(["riscv64-unknown-elf-nm","-u",packed])):
                    raise RuntimeError("bad RV32 executable")
                self.record["imageSha256"]=sha(packed)
                self.server()
        (OUT/"result.json").write_text(json.dumps(self.record,indent=2)+"\n")
        return int(not self.record.get("linked"))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--server-only",action="store_true")
    sys.exit(Build().build(p.parse_args().server_only))
