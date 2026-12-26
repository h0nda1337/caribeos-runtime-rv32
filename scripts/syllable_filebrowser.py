# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Cross-compile the upstream FileBrowser inventory, without inventing any missing library provider."""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zlib

PREFIX = "system/apps/desktop/file_browser/"
LIB = "system/sys/appserver/libsyllable/"
PROVIDERS = ("gui/layoutview.cpp", "storage/path.cpp", "storage/seekableio.cpp",
             "storage/streamableio.cpp", "util/catalog.cpp", "storage/file.cpp", "storage/fsnode.cpp",
             "storage/filereference.cpp", "util/settings.cpp")


def undefined_symbols(output):
    return sorted(set(re.findall(r"undefined reference to [`']([^'\r\n]+)'", output.decode(errors="replace"))))


def catalog_items(data):
    items, used, next_id = {}, set(), 0
    for line in data.decode("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        m = re.fullmatch(r"(MSG_[A-Z0-9_]+)(?:=(\d+))?\s+(.+)", line)
        if not m:
            raise ValueError("unsupported catalog declaration: "+line)
        name, explicit, value = m.groups()
        key = int(explicit) if explicit else next_id
        if key in used or name in items or key>0x7fffffff:
            raise ValueError("duplicate or invalid catalog key")
        value = value.replace("\\n", "\n")
        if "\\" in value or "\x00" in value:
            raise ValueError("unsupported catalog escape")
        items[name]=(key,value)
        used.add(key)
        next_id=key+1
    return items


def catalog_ids(data):
    return {name:row[0] for name,row in catalog_items(data).items()}


def catalog_header(ids):
    # catcomp's two public interfaces: numeric ID_MSG_* and a deferred os::LString lookup.
    header=["#pragma once","#include <util/catalog.h>","#ifndef CATALOG_NO_IDS",
            *(f"#define ID_{n} {i}" for n,i in ids.items()),"#endif","#ifndef CATALOG_NO_LSTRINGS",
            *(f"#define {n} os::LString({i})" for n,i in ids.items()),"#endif"]
    return "\n".join(header)+"\n"


def resource_bytes(entries):
    body=bytearray()
    for name,data in entries.items():
        key=name.encode("ascii"); mime=b"application/octet-stream"
        if not key or len(key)>255 or b"\0" in key: raise ValueError("invalid resource name")
        body+=struct.pack("<iB",len(data),len(key))+key+bytes([len(mime)])+mime+data
    return struct.pack("<IIqI",0x3020c49b,1,20+len(body),len(entries))+body


def encode_catalog(source, ids):
    items=catalog_items(source)
    if {k:v[0] for k,v in items.items()}!=ids:
        raise ValueError("mismatched translation IDs")
    catalog=bytearray(struct.pack("<6I",0x0ca7a106,2,24,len(ids),0,0))
    for key,value in sorted(items.values()):
        data=value.encode()+b"\0"
        catalog+=struct.pack("<II",key,len(data))+data
    return bytes(catalog)


def resource_archive(out, files, revision, root):
    repo=root/"build/syllable-upstream-audit"
    def blob(rel):
        path=PREFIX+rel
        data=subprocess.check_output(["git","-C",repo,"cat-file","blob",revision+":"+path])
        if hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()!=files[path]:
            raise ValueError("changed resource "+rel)
        return data
    make=blob("Makefile").decode()
    images=re.search(r"@rescopy FileBrowser -r ([^\n]+)",make)[1].split()
    locales=re.search(r"(?m)^CATALOGS = (.+)$",make)[1].split()
    entries={}
    for name in images:
        data=blob(name)
        if not data.startswith(b"\x89PNG\r\n\x1a\n"): raise ValueError(name)
        entries[name]=data
    ids=catalog_ids(blob("resources/FileBrowser.cd"))
    for prefix in ["",*(n+"/" for n in locales)]:
        source=blob("resources/"+prefix+"FileBrowser.cd")
        entries[prefix+"FileBrowser.catalog"]=encode_catalog(source,ids)
    archive=resource_bytes(entries)
    (out/"FileBrowser.aresources").write_bytes(archive)
    rows=[]
    for name,data in entries.items():
        crc=zlib.crc32(data)
        rows.append(f'{{"{name}",{len(data)},0x{crc:08x}u}},')
    (out/"resource-index.inc").write_text("\n".join(rows)+"\n",encoding="ascii")
    return {name:hashlib.sha256(data).hexdigest() for name,data in entries.items()}


def compile_frontier(out, original, files, revision, cxx, compile_unit, nm, gui_objects, client_libs, env, root,png=False):
    for name in files:
        if name.startswith(PREFIX) and name.endswith((".h",".cpp",".cd","/Makefile")) and (
                "/" not in name[len(PREFIX):] or name.endswith("/resources/FileBrowser.cd")):
            original(name,out / name[len(PREFIX):])
    makefile=(out/"Makefile").read_text()
    objs=re.search(r"(?m)^OBJS\s*=\s*(.+)$",makefile)[1].split()
    if objs!=["main.o","application.o","mainwindow.o","toolbar.o"]:
        raise RuntimeError("review changed upstream FileBrowser inventory")
    ids=catalog_ids((out/"resources/FileBrowser.cd").read_bytes())
    (out/"resources/FileBrowser.h").write_text(catalog_header(ids),encoding="ascii")
    rows=[]
    sha=lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
    for name in objs:
        src=out/Path(name).with_suffix(".cpp")
        obj=out/name
        result=compile_unit([*cxx,"-c",str(src),"-o",str(obj)])
        (out/(src.stem+"-compile.txt")).write_bytes(result.stdout)
        row={"source":src.name,"sourceSha256":sha(src),"exitCode":result.returncode}
        if result.returncode:
            text=result.stdout.decode(errors="replace")
            row["errors"]=list(dict.fromkeys(re.findall(r"(?:fatal )?error: ([^\r\n]+)",text)))[:8]
        else:
            elf=obj.read_bytes()
            if elf[:6]!=b"\x7fELF\x01\x01" or struct.unpack_from("<HH",elf,16)!=(1,243):
                raise ValueError("not an RV32 relocatable object")
            row.update(objectSha256=sha(obj), imports=[l.split(" U ",1)[1] for l in
                subprocess.check_output([nm,"-C","-u",obj],text=True).splitlines() if " U " in l])
        rows.append(row)
        print(src.name, "COMPILED" if not result.returncode else row["errors"],flush=True)
    complete=all(r["exitCode"]==0 for r in rows)
    record={"revision":revision,"result":"OBJECTS_ONLY" if complete else "PARTIAL_COMPILATION",
            "linked":False,"installed":False,"runtimeVerified":False,"units":rows,"catalogIds":ids,
            "upstreamMakefileSha256":sha(out/"Makefile"),"catalogSourceSha256":sha(out/"resources/FileBrowser.cd")}
    if complete:
        ar=Path(nm).with_name("riscv64-unknown-elf-ar.exe")
        gui_objects=list(map(Path,gui_objects))
        if len({p.name for p in gui_objects})!=len(gui_objects):
            raise RuntimeError("ambiguous GUI archive member")
        archive=out/"libsyllable.a"
        with tempfile.TemporaryDirectory(dir=out) as temp:
            fresh=Path(temp)/archive.name
            subprocess.run([ar,"rcsD",fresh,*gui_objects],check=True,env=env,cwd=root)
            fresh.replace(archive)
        # Keep native allocator/exception overrides explicit, as on the verified About link.
        libs=client_libs.copy()
        at=libs.index("-Wl,--start-group")+1
        libs[at:at]=["-L"+str(out),"-lsyllable"]
        def link(inputs,target):
            return subprocess.run([*cxx,*map(str,inputs),*libs,"-o",str(target)],cwd=root,env=env,
                                  stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        inputs=[out/name for name in objs]
        baseline=link(inputs,out/"FileBrowser-core.elf")
        (out/"filebrowser-core-link.txt").write_bytes(baseline.stdout)
        before=set(undefined_symbols(baseline.stdout))
        additions=[]
        for name in PROVIDERS:
            src=out/"providers"/name
            original(LIB+name,src)
            pristine=sha(src)
            obj=src.with_suffix(".o")
            if obj.name in {p.name for p in gui_objects}:
                raise RuntimeError("ambiguous GUI provider member: "+obj.name)
            if name=="storage/fsnode.cpp":
                patch=root/"ports/syllable/server-patches/filebrowser-fsnode.patch"
                subprocess.run(["git","apply","--directory="+src.parent.relative_to(root).as_posix(),str(patch)],
                               cwd=root,check=True)
            built=compile_unit([*cxx,"-DO_NOTRAVERSE=O_NOFOLLOW","-c",str(src),"-o",str(obj)])
            obj.with_suffix(".log").write_bytes(built.stdout)
            built.check_returncode()
            gui_objects.append(obj)
            additions.append({"source":LIB+name,"sourceSha256":pristine,"compiledSourceSha256":sha(src),"objectSha256":sha(obj)})
        bridge=out/"caribe_image.o"
        built=compile_unit([*cxx,"-c",str(root/"ports/syllable/server-native/caribe_image.cpp"),"-o",str(bridge)])
        (out/"image-bridge.log").write_bytes(built.stdout)
        built.check_returncode()
        subprocess.run([ar,"rcsD",archive,*gui_objects[-len(additions):],bridge],check=True,env=env,cwd=root)
        gui_objects.append(bridge)
        control=out/"about-from-archive.elf"
        positive=link([root/"userland/syllable_about.cpp"],control)
        (out/"about-control-link.txt").write_bytes(positive.stdout)
        positive.check_returncode()
        if subprocess.check_output([nm,"-u",control]).strip():
            raise RuntimeError("incomplete GUI archive control link")
        record["archive"]={"sha256":sha(archive),"members":[p.name for p in gui_objects],
                           "aboutControlElfSha256":sha(control),"controlRuntimeVerified":False}
        resource_hashes=resource_archive(out,files,revision,root)
        probe=out/"resource-reader.elf"
        rr=link(["-I"+str(out),root/"userland/syllable_resource_reader.cpp"],probe)
        (out/"resource-reader-link.log").write_bytes(rr.stdout)
        rr.check_returncode()
        packed=out/"resource-session.elf"
        objcopy=ar.with_name("riscv64-unknown-elf-objcopy.exe")
        subprocess.run([objcopy,"--add-section",".aresources="+str(out/"FileBrowser.aresources"),
                        "--set-section-flags",".aresources=readonly,contents",probe,packed],check=True,env=env)
        record["resources"]={"entries":resource_hashes,"imageSha256":sha(packed),"archiveSha256":sha(out/"FileBrowser.aresources")}
        if png:
            from syllable_png import compile_png, pixel_oracles
            providers,codecs,proof=compile_png(out,root,original,compile_unit,cxx)
            subprocess.run([ar,"rcsD",archive,*providers],check=True,env=env)
            libs[libs.index("-Wl,--end-group"):libs.index("-Wl,--end-group")]=[*map(str,codecs),"-lm"]
            proof["pixels"]=pixel_oracles(root,out,revision,resource_hashes)
            reader=out/"png-reader.elf"
            rr=link(["-I"+str(out),root/"userland/syllable_png_reader.cpp"],reader)
            (out/"png-reader-link.log").write_bytes(rr.stdout)
            rr.check_returncode()
            if subprocess.check_output([nm,"-u",reader]).strip(): raise RuntimeError("incomplete PNG link")
            packed=out/"png-session.elf"
            subprocess.run([objcopy,"--add-section",".aresources="+str(out/"FileBrowser.aresources"),
                            "--set-section-flags",".aresources=readonly,contents",reader,packed],check=True,env=env)
            proof["elfSha256"]=sha(packed)
            gallery=out/"gallery.elf"
            built=link(["-I"+str(out),root/"userland/syllable_png_gallery.cpp"],gallery)
            (out/"gallery-link.log").write_bytes(built.stdout)
            built.check_returncode()
            if subprocess.check_output([nm,"-u",gallery]).strip(): raise RuntimeError("incomplete BitmapImage link")
            packed=out/"gallery-session.elf"
            subprocess.run([objcopy,"--add-section",".aresources="+str(out/"FileBrowser.aresources"),
                            "--set-section-flags",".aresources=readonly,contents",gallery,packed],check=True,env=env)
            proof["galleryElfSha256"]=sha(packed)
            proof["librarySha256"]=sha(archive)
            record["archive"].update(coreSha256=record["archive"]["sha256"],sha256=sha(archive),
                                     members=[p.name for p in [*gui_objects,*providers]])
            record["png"]=proof
        result=link(inputs,out/"FileBrowser.elf")
        (out/"filebrowser-link.txt").write_bytes(result.stdout)
        missing=undefined_symbols(result.stdout)
        if result.returncode and not missing:
            raise RuntimeError("unclassified FileBrowser link failure; inspect filebrowser-link.txt")
        record["providerPass"]={"units":additions,"baselineMissing":len(before),
                                "resolved":sorted(before-set(missing)),"introduced":sorted(set(missing)-before)}
        record.update(linked=result.returncode==0,linkExitCode=result.returncode,missingProviders=missing,
                      result="LINKED_NOT_RUN" if not result.returncode else "LINK_FAILED",
                      linkLogSha256=hashlib.sha256(result.stdout).hexdigest())
        print("FileBrowser:",record["result"],"missing providers:",len(missing),flush=True)
    (out/"frontier.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    return 0 if record["linked"] else 1
