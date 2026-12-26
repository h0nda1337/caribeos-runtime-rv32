# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Pinned scalar PNG dependencies and Syllable translation providers for RV32."""
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import zlib

PINS = {
    "zlib": ("madler/zlib", "v1.4", "99623ef7097352da7993ba614161fd6a311e046e"),
    "libpng": ("pnggroup/libpng", "v1.6.59", "cd952f49f95bb27154ae77dbb103032d95f6e580"),
}
C_UNITS = {"zlib": "adler32 crc32 compress deflate inffast inflate inftrees trees uncompr zutil",
           "libpng": "png pngerror pngget pngmem pngpread pngread pngrio pngrtran pngrutil pngset pngtrans pngwio pngwrite pngwtran pngwutil"}
LIB = "system/sys/appserver/libsyllable/"
SOURCES = {"factory": LIB+"translation/translator.cpp", "buffer": LIB+"util/circularbuffer.cpp",
           "reader": "system/sys/translators/png/pngtrans.cpp", "image": LIB+"gui/image.cpp"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def libraries(root, out):
    dirs = {}
    for key,(repo,tag,rev) in PINS.items():
        path = root/"third_party"/(key+"-"+tag[1:])
        if not path.exists():
            subprocess.run(["git","-c","core.autocrlf=false","clone","--depth","1","--branch",tag,
                            "https://github.com/"+repo+".git",path],check=True)
        git=["git","-C",path]
        if subprocess.check_output([*git,"rev-parse","HEAD"],text=True).strip()!=rev or subprocess.check_output(
                [*git,"status","--porcelain","--untracked-files=all","--ignored=traditional"]):
            raise RuntimeError("expected pristine pinned "+key)
        dirs[key]=path
    out.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(dirs["libpng"]/"scripts/pnglibconf.h.prebuilt",out/"pnglibconf.h")
    cc="riscv64-unknown-elf-gcc"
    include=subprocess.check_output([cc,"-print-file-name=include"],text=True).strip()
    flags=["-march=rv32imac_zicsr_zifencei","-mabi=ilp32","-msmall-data-limit=0","-Os",
           "-ffunction-sections","-fdata-sections","-nostdinc","-isystem",str(root/"build/musl-heap-rv32-sysroot/usr/include"),
           "-idirafter",include,"-DHAVE_UNISTD_H","-DPNG_RISCV_RVV_OPT=0","-I"+str(out),"-I"+str(dirs["zlib"])]
    archives={}
    for key,units in C_UNITS.items():
        objects=[]
        for unit in units.split():
            obj=out/(key+"-"+unit+".o")
            subprocess.run([cc,*flags,"-c",dirs[key]/(unit+".c"),"-o",obj],check=True)
            objects.append(obj)
        archive=out/("lib"+key+"-rv32.a")
        archive.unlink(missing_ok=True)
        subprocess.run(["riscv64-unknown-elf-ar","rcsD",archive,*objects],check=True)
        archives[key]=archive
    return dirs,archives


def compile_png(out,root,original,compile_unit,cxx):
    deps=out/"png-libs"
    dirs,archives=libraries(root,deps)
    extra=["-I"+str(dirs["libpng"]),"-I"+str(dirs["zlib"]),"-I"+str(deps)]
    objects=[]
    records={}
    for name,path in SOURCES.items():
        src=out/"png"/Path(path).name
        original(path,src)
        pristine=sha(src)
        patch=root/f"ports/syllable/server-patches/png-{name}.patch"
        if patch.exists():
            subprocess.run(["git","apply","--directory="+src.parent.relative_to(root).as_posix(),patch],cwd=root,check=True)
        obj=src.with_name("syllable-"+name+".o")
        run=compile_unit([*cxx,*extra,"-c",str(src),"-o",str(obj)])
        obj.with_suffix(".log").write_bytes(run.stdout)
        run.check_returncode()
        objects.append(obj)
        records[path]={"sourceSha256":pristine,"compiledSha256":sha(src),"objectSha256":sha(obj)}
    return objects, [archives["libpng"],archives["zlib"]], {"units":records,
        "dependencies":{k:{"revision":PINS[k][2],"archiveSha256":sha(a)} for k,a in archives.items()}}


def pixel_oracles(root,out,revision,entries):
    from PIL import Image
    rows=[]
    for name,h in entries.items():
        if not name.endswith(".png"): continue
        data=subprocess.check_output(["git","-C",root/"build/syllable-upstream-audit","cat-file","blob",
                                      revision+":system/apps/desktop/file_browser/"+name])
        if hashlib.sha256(data).hexdigest()!=h: raise ValueError("wrong PNG blob")
        with Image.open(io.BytesIO(data)) as image:
            raw=image.convert("RGBA").tobytes("raw","BGRA")
            rows.append(dict(name=name,width=image.width,height=image.height,crc32=zlib.crc32(raw),
                             rawSha256=hashlib.sha256(raw).hexdigest()))
    if len(rows)!=8: raise ValueError("review changed upstream icon inventory")
    (out/"pixel-index.inc").write_text("".join(
        f'{{"{r["name"]}",{r["width"]},{r["height"]},0x{r["crc32"]:08x}u}},\n' for r in rows),encoding="ascii")
    return rows
