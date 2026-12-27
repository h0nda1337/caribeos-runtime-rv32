# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Build the pinned Syllable desktop session, separate from the browser controls."""
import argparse
import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from syllable_apps import BASE, FB, GIT, OUT, PATCHES, REV, ROOT, Build, browser_headers, check, sha
from syllable_editor import AEDIT, editor as build_editor
from syllable_filebrowser import catalog_header, catalog_ids, encode_catalog, resource_bytes, undefined_symbols

DESK=OUT/"session"
SRC="system/apps/desktop/"
SWITCHER=SRC+"dock_plugins/Switcher/"
SWITCHER_INPUTS={
    "Switcher.cpp":"3829bf18ed09a6fcfb6818f49f4e9e183474658dd98f62be2a60ceb6b5cbf7a0",
    "images/back.png":"5841709df9c907602207d25fb80e8b6efdc4147caebc433e6d9dbecadd739fcf",
    "images/forward.png":"538b23179fd6194450db023f3096ace51f05a1ef7a7519caa49397e45c5f699c"}
ATERM="system/apps/utils/aterm"
PARTS=("services","desktop","supervisor","dock","keymap","editor","terminal","entries")
KEYMAP={"system/apps/utils/keymapconv/keymapconv.cpp":"keymapconv.cpp",
        "system/sys/include/appserver/keymap.h":"appserver/keymap.h",
        "system/other/keymaps/American.map":"American.map"}


def session_receipt(serial,smp,secure,live=False,*,dock=False):
    trace=serial.decode(errors="replace")
    banner=re.search(r"^OpenSBI v[^\r\n]+",trace,re.M)
    if not banner or ("securesbi" in banner[0].lower())!=secure:
        raise RuntimeError("wrong firmware")
    if smp==2 and "dual-processor kernel scheduler and RV32A locks PASS" not in trace:
        raise RuntimeError("SMP proof missing")
    if any(marker in trace for marker in ("[AppServer] rejected ","forgot to delete","failed to send",
                                           "failed to load keymap","input event loss","unexpected trap","fatal user signal",
                                           "fork setup FAIL","Window::Sync: render not acknowledged","[Terminal] failure",
                                           "IconView: label measurement failed","Error: Looper::_Loop()","panic(cpu)",
                                           "bar close delivery failed","save completion delivery failed",
                                           "[FileBrowser] watch read error=","[FileBrowser] watch unavailable",
                                           "directory delivery failed","operation delivery failed")):
        raise RuntimeError("guest fault, rendering or cleanup failure")
    for marker in ("HFS+ native boot via virtio-blk","MMU Sv32","[Desktop] window worker joined PASS",
                   "[session] all clients reaped, shared areas back to baseline PASS",
                   "[AppServer] request port closed","Bash exited status=0 and PID1 reaped PID2 PASS"):
        if marker not in trace: raise RuntimeError("missing receipt: "+marker)
    images={}
    for name,pid,generation in re.findall(
            r"^\[linux-exec\] execve path=/bin/(\S+) transactional commit pid=(\d+) generation=(\d+) .* PASS\r?$",
            trace,re.M):
        images.setdefault(name,[]).append((int(pid),int(generation)))
    selector=images.get("caribe-session",[])
    if len(selector)!=1 or selector[0][1]!=1 or images.get("SyllableSession")!=[(selector[0][0],2)]:
        raise RuntimeError("session image replacement not verified")
    owner=selector[0][0]
    ports=re.findall(r"^\[AppServer\] native request port ([1-9]\d*) ready\r?$",trace,re.M)
    if len(ports)!=1 or not re.search(rf"config=read-only-initrd; pid={owner}\r?$",trace,re.M):
        raise RuntimeError("wrong session configuration")
    pids={"SyllableSession":owner}
    children=["AppServer","Desktop"]
    if dock: children.insert(1,"Dock")
    if dock and not live: children.extend(["FileBrowser","About"])
    elif not dock: children.append("FileBrowser")
    else:
        children.extend(re.findall(r"^\[session\] started (FileBrowser|About|Terminal|AEdit) pid=\d+\r?$",trace,re.M))
    starts=re.findall(r"^\[session\] started (\S+) pid=(\d+)\r?$",trace,re.M)
    exits=re.findall(r"^\[session\] reaped (\S+) pid=(\d+) exit=0\r?$",trace,re.M)
    if [name for name,_ in starts]!=children or sorted(starts)!=sorted(exits):
        raise RuntimeError("unexpected clients or incomplete teardown")
    for app,pid_text in starts:
        pid=int(pid_text)
        image="appserver" if app=="AppServer" else app
        committed=images.get(image,[])
        if not committed or committed.pop(0)!=(pid,1): raise RuntimeError("missing exec: "+app)
        if pid in pids.values(): raise RuntimeError("duplicate client pid")
        pids[app if app not in pids else f"{app}:{pid}"]=pid
        if trace.count(f"[gui-heap] pid={pid} musl locks enabled before first worker")!=1:
            raise RuntimeError("missing allocator guard: "+app)
        markers=[f"child pid={pid} parent={owner} affinity=cpu0",f"fork child pid={pid} entered U-mode cpu=0"]
        if app=="AppServer":
            markers.append(f"[session] verified AppServer pid={pid} port={ports[0]}")
        else:
            markers.append(f"[AppServer] joined app worker owner={pid}")
        if app in ("Dock","Desktop","Terminal","AEdit"): markers.append(f"[session] registered {app} pid={pid}")
        if not all(re.search(re.escape(m)+r"\r?$",trace,re.M) for m in markers):
            raise RuntimeError("bad process lifecycle: "+app)
    if any(images.get(name) for name in ("appserver","Desktop","Dock","FileBrowser","About","Terminal","AEdit")):
        raise RuntimeError("unaccounted image")
    if trace.count("[FileBrowser] window worker joined and shared areas released PASS")!=children.count("FileBrowser"):
        raise RuntimeError("missing FileBrowser teardown")
    if trace.count("[AEdit] window worker joined PASS")!=children.count("AEdit"):
        raise RuntimeError("missing AEdit teardown")
    if not live:
        expected=["d:bin","d:lib"] if dock else ["f:caribe-release","f:os-release"]
        for client,names in (("Desktop",["d:CaribeOS","d:Documents"]),("FileBrowser",expected)):
            entries=re.findall(r"^\["+client+r"\] entry generation=1 type=(\w) name=([^\r\n]+)",trace,re.M)
            if sorted(t+":"+n for t,n in entries)!=names: raise RuntimeError("unexpected "+client+" entries")
    return {"pids":pids,"firmware":banner[0],"smp":smp}



class SessionBuild(Build):
    def __init__(self):
        super().__init__()
        DESK.mkdir(exist_ok=True)
        self.compiler+=["-DCARIBE_SYLLABLE_DESKTOP"]
        self.base=json.loads((OUT/"result.json").read_text())
        if not self.base.get("linked") or self.base.get("revision")!=REV: raise ValueError("need browser build")
        check(OUT/"FileBrowser-session.elf",self.base["imageSha256"])
        check(FB/"libsyllable.a",self.base["librarySha256"])
        for entry in subprocess.check_output([*GIT,"ls-tree","-rz",REV,SRC+"desktop",SRC+"dock",
                                              SRC+"dock_plugins/clock/Clock.cpp",SRC+"dock_plugins/Switcher",
                                              ATERM,AEDIT,*KEYMAP]).split(b"\0"):
            if entry:
                fields,path=entry.split(b"\t",1)
                self.blobs[path.decode()]=fields.split()[2].decode()

    def apply(self,name):
        patch=PATCHES/("desktop-"+name+".patch")
        subprocess.run(["git","apply","--directory="+DESK.relative_to(ROOT).as_posix(),patch],cwd=ROOT,check=True)
        self.record["patches"][patch.name]=sha(patch)

    def fetch(self,unit,name):
        return self.source(SRC+unit+"/"+name,"session/"+unit+"/"+name)

    def resources(self,unit,name):
        # Fetch this pinned component in a batch. source() still checks every
        # blob against its recorded Git identity before writing it.
        prefix=SRC+unit+"/"
        self.prefetch(path for path in self.blobs if path.startswith(prefix) and
                      (path==prefix+"Makefile" or path.endswith((".cpp",".h",".png",".cd"))))
        make=self.fetch(unit,"Makefile").read_text()
        images=re.search(r"@rescopy \w+ -r ([^\n]+)",make)[1].split()
        locales=re.search(r"(?m)^CATALOGS = (.+)$",make)[1].split()
        items={}
        if unit=="dock":
            for arrow in ("back.png","forward.png"):
                icon=self.fetch("dock_plugins/Switcher","images/"+arrow).read_bytes()
                if icon[:8]!=b"\x89PNG\r\n\x1a\n" or not all(
                        0<n<=32 for n in struct.unpack_from(">II",icon,16)):
                    raise ValueError("invalid Switcher arrow")
                items[arrow]=icon
            for key,source in (("terminal",ATERM+"/icon48x48.png"),("editor",AEDIT+"pixmaps/icon48x48.png")):
                icon=self.source(source,"session/dock/"+key+".png").read_bytes()
                if icon[:8]!=b"\x89PNG\r\n\x1a\n" or struct.unpack_from(">II",icon,16)!=(48,48):
                    raise ValueError("invalid upstream "+key+" icon")
                items[key+".png"]=icon
        for image in images:
            data=self.fetch(unit,image).read_bytes()
            if not data.startswith(b"\x89PNG\r\n\x1a\n"): raise ValueError(image)
            items[image]=data
        ids=catalog_ids(self.fetch(unit,"resources/"+name+".cd").read_bytes())
        for prefix in ["",*(n+"/" for n in locales)]:
            source=self.fetch(unit,"resources/"+prefix+name+".cd").read_bytes()
            # In the pinned tree this translation uses the single-byte Central
            # European encoding (0x9a for s with caron), including the attribution.
            if prefix=="sl/":
                source=source.decode("cp1250").encode("utf-8")
            if unit=="dock" and prefix=="es/":
                # Three isolated Latin-1 o-acute bytes in otherwise UTF-8 text.
                source=source.decode("utf-8","surrogateescape").replace("\udcf3","\u00f3").encode()
            items[prefix+name+".catalog"]=encode_catalog(source,ids)
        (DESK/unit/"resources"/(name+".h")).write_text(catalog_header(ids),encoding="ascii")
        archive=DESK/(name+".aresources")
        archive.write_bytes(resource_bytes(items))
        self.record.setdefault("resources",{})[name]={"names":list(items),"sha256":sha(archive)}
        return archive

    def compile(self,path):
        obj=self.unit(path)
        if not obj: raise ValueError("unit failed: "+path.name)
        return obj

    def link(self,name,objects,resources=None):
        target=DESK/(name+".elf")
        p=self.run([*objects,*self.libs],target)
        if p.returncode:
            print(name,undefined_symbols(p.stdout)[:18],flush=True)
            raise ValueError("link failed: "+name)
        if resources:
            packed=DESK/(name+"-session.elf")
            subprocess.run(["riscv64-unknown-elf-objcopy","--add-section",".aresources="+str(resources),
                            "--set-section-flags",".aresources=readonly,contents",target,packed],check=True)
            target=packed
        elf=target.read_bytes()
        if (elf[:6]!=b"\x7fELF\x01\x01" or struct.unpack_from("<HH",elf,16)!=(2,243) or
                subprocess.check_output(["riscv64-unknown-elf-nm","-u",target])):
            raise RuntimeError("invalid static RV32 executable")
        self.record.setdefault("images",{})[target.name]=sha(target)
        print(name,"linked",len(elf),flush=True)

    def desktop(self):
        archive=self.resources("desktop","desktop")
        names=("main.cpp","application.cpp","desktop.cpp")
        for name in (*names,"desktop.h","application.h","messages.h"):
            self.fetch("desktop",name)
        self.apply("application")
        objects=[self.compile(DESK/"desktop"/name) for name in names]
        for src in ("font.cpp","gui/iconview.cpp","gui/icondirview.cpp","storage/memfile.cpp"):
            obj=(OUT/src).with_suffix(".o")
            check(obj,self.base["units"][src]["objectSha256"])
            objects.append(obj)
        source=ROOT/"ports/syllable/server-native/caribe_directory.cpp"
        shutil.copyfile(source,DESK/source.name)
        objects.append(self.compile(DESK/source.name))
        self.link("Desktop",objects,archive)

    def services(self):
        units=("server","swindow","fontnode","input","toplayer","winselect")
        for name in units:
            shutil.copyfile(BASE/(name+".cpp"),DESK/(name+".cpp"))
        for item in ("sapplication.cpp","layer.cpp"):
            check(OUT/item,self.base["units"][item]["sourceSha256"])
            shutil.copyfile(OUT/item,DESK/item)
        self.apply("protocol")
        self.apply("flow")
        self.apply("paint")
        self.apply("spaces")
        self.apply("grip")
        self.apply("backbuffer")
        self.apply("winselect")
        native=ROOT/"ports/syllable/server-native"
        self.record["composition"]={p.name:sha(p) for p in (
            native/"caribe_backbuffer.h",native/"caribe_session.h",native/"caribe_surface.h",
            ROOT/"include/uapi/caribe_area.h")}
        adapters=[]
        for name in ("caribe_tasks","caribe_clipboard"):
            source=ROOT/"ports/syllable/server-native"/(name+".cpp")
            shutil.copyfile(source,DESK/source.name)
            adapters.append(self.compile(DESK/source.name))
            key="taskAdapter" if name=="caribe_tasks" else "clipboardAdapter"
            self.record[key]={p.name:sha(p) for p in (source,source.with_suffix(".h"))}
        display=ROOT/"ports/syllable/server-native/caribe_display.cpp"
        overrides={name+".o":DESK/(name+".cpp") for name in ("sapplication","layer",*units)}
        overrides["caribe_display.o"]=display
        self.record["displayAdapter"]={p.name:sha(p) for p in (display,display.with_suffix(".h"))}
        self.server(DESK,overrides,adapters)
        self.record.setdefault("images",{})["appserver.elf"]=sha(DESK/"appserver.elf")

    def supervisor(self):
        self.link("session",[self.compile(ROOT/"userland/syllable_session.cpp")])

    def dock(self):
        self.prefetch([ATERM+"/icon48x48.png",AEDIT+"pixmaps/icon48x48.png",
                       SRC+"dock_plugins/clock/Clock.cpp",SRC+"dock_plugins/Switcher/Switcher.cpp",
                       SRC+"dock_plugins/Switcher/images/back.png",SRC+"dock_plugins/Switcher/images/forward.png"])
        archive=self.resources("dock","Dock")
        for name in ("Dock.cpp","DockMenu.cpp","Dock.h","DockMenu.h"):
            self.fetch("dock",name)
        self.apply("dock")
        switcher=self.fetch("dock_plugins/Switcher","Switcher.cpp")
        self.apply("switcher")
        # Insertions only: no upstream Switcher source or artwork is vendored.
        # No context lines means the exact normalized input is mandatory.
        for name,digest in SWITCHER_INPUTS.items():
            check(switcher.parent/name,digest)
        local=PATCHES/"desktop-switcher-local.patch"
        subprocess.run(["git","apply","--unidiff-zero","--directory="+DESK.relative_to(ROOT).as_posix(),
                        local],cwd=ROOT,check=True)
        self.record["patches"][local.name]=sha(local)
        objects=[self.compile(DESK/"dock"/name) for name in ("Dock.cpp","DockMenu.cpp")]
        clock=self.fetch("dock_plugins/clock","Clock.cpp")
        self.apply("clock")
        objects.append(self.compile(clock))
        objects.append(self.compile(switcher))
        check(OUT/"menu.o",self.base["units"]["menu.cpp"]["objectSha256"])
        objects.append(OUT/"menu.o")
        check(OUT/"font.o",self.base["units"]["font.cpp"]["objectSha256"])
        self.link("Dock",[*objects,OUT/"font.o"],archive)
        self.link("About",[self.compile(ROOT/"userland/syllable_about.cpp"),OUT/"font.o"])

    def terminal(self):
        names=("settings.cpp","tview.cpp")
        self.prefetch(ATERM+"/"+name for name in (*names,"settings.h","tview.h"))
        for name in (*names,"settings.h","tview.h"):
            self.source(ATERM+"/"+name,"session/aterm/"+name)
        self.apply("terminal")
        self.apply("selection")
        self.apply("geometry")
        # Use AEdit's adapted libsyllable Clipboard, including CommitChecked.
        shared=OUT/"session/editor"
        clipboard=shared/"util/clipboard.o"
        check(clipboard,self.record["units"]["session/editor/util/clipboard.cpp"]["objectSha256"])
        flags=list(self.compiler)
        try:
            self.compiler[2:2]=["-I"+str(shared/"include"),"-I"+str(DESK/"aterm")]
            objects=[self.compile(DESK/"aterm"/name) for name in names]
            objects.append(self.compile(ROOT/"userland/syllable_terminal.cpp"))
        finally:
            self.compiler=flags
        check(OUT/"font.o",self.base["units"]["font.cpp"]["objectSha256"])
        self.link("Terminal",[*objects,clipboard,OUT/"font.o"])
        self.record["terminalClipboard"]=sha(clipboard)

    def editor(self):
        build_editor(self)
        self.record["saveBar"]=sha(ROOT/"ports/syllable/server-native/caribe_save_bar.h")

    def entries(self):
        # Keep standalone FileBrowser and all read-only regression images
        # on their smaller provider set. Writer shares AEdit's real widgets.
        folder=DESK/"workbrowser"
        folder.mkdir(exist_ok=True)
        if self.base.get("browserHeaders")!=browser_headers():
            raise ValueError("stale adapted FileBrowser headers; rebuild syllable_apps.py")
        for item in ("main.cpp","application.cpp","application.h","mainwindow.cpp","mainwindow.h",
                     "messages.h","toolbar.h"):
            src=OUT/"filebrowser"/item
            if item.endswith(".cpp"):
                check(src,self.base["units"]["filebrowser/"+item]["sourceSha256"])
            shutil.copyfile(src,folder/item)
        check(OUT/"gui/icondirview.cpp",self.base["units"]["gui/icondirview.cpp"]["sourceSha256"])
        shutil.copyfile(OUT/"gui/icondirview.cpp",folder/"icondirview.cpp")
        shutil.copyfile(ROOT/"ports/syllable/server-native/caribe_directory.cpp",folder/"caribe_directory.cpp")
        self.apply("entries")
        self.apply("browser-limits")
        self.record["entryBar"]=sha(ROOT/"ports/syllable/server-native/caribe_entry_bar.h")
        compiler=list(self.compiler)
        try:
            self.compiler[2:2]=["-I"+str(DESK/"editor/include"),"-I"+str(OUT/"filebrowser"),
                                "-I"+str(OUT/"gui"),"-DCARIBE_SYLLABLE_ENTRIES"]
            objects=[self.compile(folder/(name+".cpp")) for name in
                     ("main","application","mainwindow","icondirview","caribe_directory")]
            for name in ("font","gui/imagebutton","gui/popupmenu","gui/iconview","storage/memfile",
                         "filebrowser/toolbar","session/editor/gui/textview","session/editor/gui/scrollbar",
                         "session/editor/gui/stdbitmaps","session/editor/gui/button","session/editor/util/clipboard",
                         "session/editor/window","session/editor/menu"):
                obj=OUT/(name+".o")
                record=self.record if name.startswith("session/") else self.base
                check(obj,record["units"][name+".cpp"]["objectSha256"])
                objects.append(obj)
            self.link("WorkBrowser",objects,FB/"FileBrowser.aresources")
        finally:
            self.compiler=compiler

    def keymap(self):
        folder=DESK/"keymap"
        for origin,relative in KEYMAP.items():
            self.source(origin,"session/keymap/"+relative)
        self.apply("keymap")
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            tool=Path(tmp)/"keymapconv.exe"
            binary=Path(tmp)/"American"
            subprocess.run(["g++","-std=gnu++17","-I.", "keymapconv.cpp","-o",tool],cwd=folder,check=True)
            subprocess.run([tool,"American.map",binary],cwd=folder,check=True,stdin=subprocess.DEVNULL)
            data=binary.read_bytes()
            # The pinned US map has no dead keys. Check its RV32 layout and
            # normal, shift and control columns independently of keymapconv.
            if (len(data)!=12+4640 or struct.unpack_from("<III",data)!=(0x4d7f98c5,2,4640)
                or struct.unpack_from("<I",data,len(data)-4)[0]!=0
                or struct.unpack_from("<III",data,12+28+0x3e*36)!=(ord("d"),ord("D"),4)):
                raise ValueError("unexpected American keymap layout")
            target=DESK/"American"
            target.write_bytes(data)
            self.record.setdefault("images",{})["American"]=sha(target)
            print("American keymap",len(data),"bytes",flush=True)

    def make(self,part):
        result=DESK/"result.json"
        browser=sha(OUT/"result.json")
        if part:
            self.record=json.loads(result.read_text())
            if (self.record.get("browserBuild")!=browser or
                    not self.record.get("linked") and self.record.get("inProgress")!=part):
                raise ValueError("run the full session build after changing the base or another failed part")
        self.record["browserBuild"]=browser
        self.record["linked"]=False
        pending=list(PARTS) if part is None else self.record.get("pending",[part])
        for i,name in enumerate(pending):
            self.record["inProgress"]=name
            self.record["pending"]=pending[i:]
            result.write_text(json.dumps(self.record,indent=2)+"\n")
            getattr(self,name)()
        self.record["linked"]=True
        del self.record["inProgress"]
        del self.record["pending"]
        result.write_text(json.dumps(self.record,indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--part",choices=PARTS)
    SessionBuild().make(parser.parse_args().part)
