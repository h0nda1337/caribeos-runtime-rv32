# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Build the pinned Syllable desktop session, separate from the browser controls."""
import argparse
import json
import re
import shutil
import struct
import subprocess
from syllable_apps import BASE, FB, GIT, OUT, PATCHES, REV, ROOT, Build, check, sha
from syllable_filebrowser import catalog_header, catalog_ids, encode_catalog, resource_bytes, undefined_symbols

DESK=OUT/"session"
SRC="system/apps/desktop/"


class SessionBuild(Build):
    def __init__(self):
        super().__init__()
        DESK.mkdir(exist_ok=True)
        self.compiler+=["-DCARIBE_SYLLABLE_DESKTOP"]
        self.base=json.loads((OUT/"result.json").read_text())
        if not self.base.get("linked") or self.base.get("revision")!=REV: raise ValueError("need browser build")
        check(OUT/"FileBrowser-session.elf",self.base["imageSha256"])
        check(FB/"libsyllable.a",self.base["librarySha256"])
        for entry in subprocess.check_output([*GIT,"ls-tree","-rz",REV,SRC+"desktop",SRC+"dock"]).split(b"\0"):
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
        make=self.fetch(unit,"Makefile").read_text()
        images=re.search(r"@rescopy \w+ -r ([^\n]+)",make)[1].split()
        locales=re.search(r"(?m)^CATALOGS = (.+)$",make)[1].split()
        items={}
        for image in images:
            data=self.fetch(unit,image).read_bytes()
            if not data.startswith(b"\x89PNG\r\n\x1a\n"): raise ValueError(image)
            items[image]=data
        ids=catalog_ids(self.fetch(unit,"resources/"+name+".cd").read_bytes())
        for prefix in ["",*(n+"/" for n in locales)]:
            source=self.fetch(unit,"resources/"+prefix+name+".cd").read_bytes()
            # In the pinned tree this translation uses the single-byte Central
            # European encoding (0x9a for s with caron), including the attribution.
            if unit=="desktop" and prefix=="sl/":
                source=source.decode("cp1250").encode("utf-8")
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
        shutil.copyfile(BASE/"server.cpp",DESK/"server.cpp")
        check(OUT/"sapplication.cpp",self.base["units"]["sapplication.cpp"]["sourceSha256"])
        shutil.copyfile(OUT/"sapplication.cpp",DESK/"sapplication.cpp")
        self.apply("protocol")
        self.server(DESK,{name+".o":DESK/(name+".cpp") for name in ("sapplication","server")})
        self.record.setdefault("images",{})["appserver.elf"]=sha(DESK/"appserver.elf")

    def supervisor(self):
        self.link("session",[self.compile(ROOT/"userland/syllable_session.cpp")])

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
        self.record["inProgress"]=part
        result.write_text(json.dumps(self.record,indent=2)+"\n")
        for name in ("services","desktop","supervisor"):
            if part is None or part==name:
                getattr(self,name)()
        self.record["linked"]=True
        del self.record["inProgress"]
        result.write_text(json.dumps(self.record,indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--part",choices=("services","desktop","supervisor"))
    SessionBuild().make(parser.parse_args().part)
