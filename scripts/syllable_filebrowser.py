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

PREFIX = "system/apps/desktop/file_browser/"
LIB = "system/sys/appserver/libsyllable/"
PROVIDERS = ("gui/layoutview.cpp", "storage/path.cpp", "storage/seekableio.cpp",
             "storage/streamableio.cpp", "util/catalog.cpp")


def undefined_symbols(output):
    return sorted(set(re.findall(r"undefined reference to [`']([^'\r\n]+)'", output.decode(errors="replace"))))


def catalog_ids(data):
    items, used, next_id = {}, set(), 0
    for line in data.decode("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        m = re.fullmatch(r"(MSG_[A-Z0-9_]+)(?:=(\d+))?\s+(.+)", line)
        if not m:
            raise ValueError("unsupported catalog declaration: "+line)
        name, explicit, _ = m.groups()
        key = int(explicit) if explicit else next_id
        if key in used or name in items or key>0x7fffffff:
            raise ValueError("duplicate or invalid catalog key")
        items[name]=key
        used.add(key)
        next_id=key+1
    return items


def compile_frontier(out, original, files, revision, cxx, compile_unit, nm, gui_objects, client_libs, env, root):
    for name in files:
        if name.startswith(PREFIX) and name.endswith((".h",".cpp",".cd","/Makefile")) and (
                "/" not in name[len(PREFIX):] or name.endswith("/resources/FileBrowser.cd")):
            original(name,out / name[len(PREFIX):])
    makefile=(out/"Makefile").read_text()
    objs=re.search(r"(?m)^OBJS\s*=\s*(.+)$",makefile)[1].split()
    if objs!=["main.o","application.o","mainwindow.o","toolbar.o"]:
        raise RuntimeError("review changed upstream FileBrowser inventory")
    ids=catalog_ids((out/"resources/FileBrowser.cd").read_bytes())
    # catcomp's two public interfaces: numeric ID_MSG_* and a deferred os::LString lookup.
    header=["#pragma once","#include <util/catalog.h>","#ifndef CATALOG_NO_IDS",
            *(f"#define ID_{n} {i}" for n,i in ids.items()),"#endif","#ifndef CATALOG_NO_LSTRINGS",
            *(f"#define {n} os::LString({i})" for n,i in ids.items()),"#endif"]
    (out/"resources/FileBrowser.h").write_text("\n".join(header)+"\n",encoding="ascii")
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
            obj=src.with_suffix(".o")
            if obj.name in {p.name for p in gui_objects}:
                raise RuntimeError("ambiguous GUI provider member: "+obj.name)
            built=compile_unit([*cxx,"-c",str(src),"-o",str(obj)])
            obj.with_suffix(".log").write_bytes(built.stdout)
            built.check_returncode()
            gui_objects.append(obj)
            additions.append({"source":LIB+name,"sourceSha256":sha(src),"objectSha256":sha(obj)})
        subprocess.run([ar,"rcsD",archive,*gui_objects[-len(additions):]],check=True,env=env,cwd=root)
        control=out/"about-from-archive.elf"
        positive=link([root/"userland/syllable_about.cpp"],control)
        (out/"about-control-link.txt").write_bytes(positive.stdout)
        positive.check_returncode()
        if subprocess.check_output([nm,"-u",control]).strip():
            raise RuntimeError("incomplete GUI archive control link")
        record["archive"]={"sha256":sha(archive),"members":[p.name for p in gui_objects],
                           "aboutControlElfSha256":sha(control),"controlRuntimeVerified":False}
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
