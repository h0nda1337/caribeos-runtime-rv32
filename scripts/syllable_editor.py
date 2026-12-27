# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Build AEdit and its original TextView, StatusBar and Clipboard providers."""
import re
import shutil

from syllable_apps import BASE, LIB, OUT, ROOT, check, sha
from syllable_filebrowser import catalog_header, catalog_ids, encode_catalog, resource_bytes

DESK=OUT/"session"
AEDIT="system/apps/utils/aedit/"
WIDGETS=("gui/textview","gui/statusbar","util/clipboard","gui/scrollbar","gui/button")


def sources(build):
    build.prefetch(name for name in build.blobs if name.startswith(AEDIT) and
                   (name[len(AEDIT):] in ("Makefile","icons.cpp","icons.h","appwindow.cpp","appwindow.h",
                                          "buffer.cpp","buffer.h","editview.cpp","editview.h","messages.h",
                                          "version.h","resources/aedit.cd","resources/es/aedit.cd",
                                          "pixmaps/icon24x24.png","pixmaps/icon48x48.png") or
                    name.endswith("_16.png")))
    build.prefetch(["system/sys/include/"+name+".h" for name in WIDGETS]+
                   [LIB+name+".cpp" for name in WIDGETS])
    def source(relative):
        return build.source(AEDIT+relative,"session/aedit/"+relative)
    for name in ("appwindow","buffer","editview","icons"):
        for ext in (".h",".cpp"):
            source(name+ext)
    for name in ("messages.h","version.h"):
        source(name)
    for name in WIDGETS:
        build.source("system/sys/include/"+name+".h","session/editor/include/"+name+".h")
        build.source(LIB+name+".cpp","session/editor/"+name+".cpp")
    for name in ("stdbitmaps.h","stdbitmaps.cpp"):
        build.source(LIB+"gui/"+name,"session/editor/gui/"+name)
    items={}
    def catalog(locale):
        return source("resources/"+locale+"aedit.cd").read_bytes().replace(b'\\"',b'"')
    default=catalog("")
    ids=catalog_ids(default)
    for locale in ("","es/"):
        text=catalog(locale) if locale else default
        items[locale+"aedit.catalog"]=encode_catalog(text,ids)
    (DESK/"aedit/resources/aedit.h").write_text(catalog_header(ids),encoding="ascii")
    make=source("Makefile").read_text()
    for name,image in re.findall(r"rescopy -a \$\(EXE\) ([\w.]+)=(pixmaps/[\w.]+\.png)",make):
        if name.endswith("_16") or name in ("icon24x24.png","icon48x48.png"):
            data=source(image).read_bytes()
            if data[:8]!=b"\x89PNG\r\n\x1a\n": raise ValueError(image)
            items[name]=data
    archive=DESK/"aedit.aresources"
    archive.write_bytes(resource_bytes(items))
    build.record.setdefault("resources",{})["aedit"]={"names":list(items),"sha256":sha(archive)}
    return archive


def editor(build):
    archive=sources(build)
    # Reuse the already adapted native Window, not a second upstream revision.
    check(BASE/"window.cpp","afb563ee810962fad4449d4b0fa1285a7986ddd65145e89f87b2953e71fd373a")
    shutil.copyfile(BASE/"window.cpp",DESK/"editor/window.cpp")
    check(OUT/"menu.cpp",build.base["units"]["menu.cpp"]["sourceSha256"])
    shutil.copyfile(OUT/"menu.cpp",DESK/"editor/menu.cpp")
    build.apply("editor")
    build.apply("work")
    build.apply("logout")
    build.apply("layout")
    build.apply("drag-editor")
    flags=list(build.compiler)
    try:
        build.compiler[2:2]=["-I"+str(DESK/"editor/include"),"-I"+str(DESK/"aedit")]
        objects=[build.compile(DESK/"editor"/(name+".cpp"))
                 for name in (*WIDGETS,"gui/stdbitmaps","window","menu")]
        objects.extend(build.compile(DESK/"aedit"/(name+".cpp"))
                       for name in ("icons","editview","buffer","appwindow"))
        objects.append(build.compile(ROOT/"userland/syllable_editor.cpp"))
        for name in ("font","storage/memfile"):
            obj=OUT/(name+".o")
            check(obj,build.base["units"][name+".cpp"]["objectSha256"])
            objects.append(obj)
        build.link("AEdit",objects,archive)
    finally:
        build.compiler=flags
