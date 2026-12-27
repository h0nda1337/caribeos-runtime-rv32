#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Boot Desktop and open the real FileBrowser via native Syllable input."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from syllable_apps import BASE, OUT, PATCHES, ROOT, WS, browser_adapter, check, prepare, sha
from syllable_desktop import DESK, session_receipt
from syllable_gallery import Display
from syllable_session import BUILD, guest

KERNEL=WS/"xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-self-image.elf"
SECURE=WS/"securesbi/build/platform/generic/firmware/fw_dynamic.bin"
ORACLE=ROOT/"docs/evidence/syllable-desktop-20261226/scanouts.json"


def session(disk,dest,smp,bios,live=False):
    display=Display(dest)
    oracle=json.loads(ORACLE.read_text())
    frames={}
    def capture(name):
        image=display.capture(name)
        pixels=hashlib.sha256(image.tobytes()).hexdigest()
        frames[name]={"png":sha(dest/(name+".png")),"rgb":pixels}
        if pixels!=oracle["sha256"][name]:
            raise RuntimeError("changed "+name+" scanout "+pixels)
        return image
    with guest(disk,smp,bios,dest,display,visible=live) as (uart,wait,serial):
        if not live:
            start=len(serial)
            uart.sendall(b"/tests/exec-banks; echo BANK_STATUS=$?\n")
            banks=wait(rb"^BANK_STATUS=(\d+)\r?\n",start,35)
            if banks[1]!=b"0" or (
                b"[exec-banks] static=8 pair-atomic rollback=4 interp=4 refill=8 PASS" not in serial[start:]
                or serial[start:].count(b"[interp-probe] main entry reached via ld-caribe")!=4):
                raise RuntimeError("exec bank pressure failed")
            wait(rb"bash-5\.3\$ ",banks.end())
        start=len(serial)
        display.qmp=display.open(display.port)
        uart.sendall(b"/bin/caribe-session; echo SESSION_STATUS=$?; exit 0\n")
        def expect(pattern,seconds=20):
            hit=wait(pattern+rb"|^SESSION_STATUS=(\d+)\r?\n",start,seconds)
            if hit[0].startswith(b"SESSION_STATUS"): raise RuntimeError("early session termination")
        try:
            expect(rb"\[Desktop\] layout generation=1 path=/home/guest/Desktop icons=2 error=0\r?\n")
            if live:
                print("Syllable Desktop ready. Open a folder, then close FileBrowser to end the session.",flush=True)
            else:
                display.pointer(0,0)
                time.sleep(1)
                desktop=capture("desktop")
                if desktop.getpixel((400,400))!=(58,110,170): raise RuntimeError("missing desktop background")
                print("Desktop painted",flush=True)
                display.click(46,29,2)
                expect(rb"\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/CaribeOS icons=2 error=0\r?\n")
                time.sleep(1)
                browser=capture("folder")
                if browser.getpixel((400,400))!=(255,255,255) or browser.getpixel((70,500))!=(58,110,170):
                    raise RuntimeError("unexpected window composition")
                display.click(155,96)
            if wait(rb"^SESSION_STATUS=(\d+)\r?\n",start,86400 if live else 25)[1]!=b"0":
                raise RuntimeError("session teardown failed")
            if not live: capture("closed")
            wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",start)
        except Exception:
            if live: raise
            try:
                registers=display.qmp.call("human-monitor-command",**{"command-line":"info registers"})
                (dest/"registers.txt").write_text(registers)
                display.capture("failed")
            except Exception as error:
                print("No diagnostic screen:",error,flush=True)
            print(serial[start:].decode(errors="replace")[-1200:],flush=True)
            raise
    return {"serialSha256":sha(dest/"serial.txt"),"frames":frames,
            **session_receipt(serial,smp,bios!="default",live)}



def build_receipt(record,profile,provider=None):
    if profile in ("drop","graphical"):
        from syllable_desktop import drop_inputs
        units=record.get("units",{})
        required=("desktop-drag-editor.patch","desktop-drag-source.patch","desktop-drag-server.patch")
        if (record.get("dropInputs")!={k:drop_inputs(k) for k in ("editor","entries","services")} or
                any(record.get("patches",{}).get(name)!=sha(PATCHES/name) for name in required) or
                units.get("native/syllable_editor.cpp",{}).get("sourceSha256")!=
                sha(ROOT/"userland/syllable_editor.cpp") or
                any(not units.get("session/"+name+".cpp",{}).get("objectSha256") for name in
                    ("workbrowser/icondirview","aedit/editview","aedit/appwindow","swindow","server"))):
            raise RuntimeError("unverified drag support: rebuild the desktop")
        if profile=="drop": profile="compose"
    if profile in ("preferences","graphical"):
        from syllable_desktop import BACKGROUNDS,WALLPAPERS,preferences_inputs
        units=record.get("units",{})
        required=("desktop-wallpaper.patch","desktop-stripes.patch","desktop-preferences.patch")
        inputs=("session/prefs/Prefs.cpp","session/prefs/window.cpp","session/desktop/desktop.cpp",
                "session/gui/checkbox.cpp","session/gui/listview.cpp","session/gui/button.cpp",
                "session/storage/directory.cpp","native/caribe_wallpaper.cpp","native/caribe_directory_fd.cpp")
        if (record.get("preferencesInputs")!=preferences_inputs() or
                not record.get("images",{}).get("DesktopPrefs-session.elf") or
                any(not units.get(name,{}).get("objectSha256") for name in inputs) or
                any(record.get("patches",{}).get(name)!=sha(PATCHES/name) for name in required) or
                any(record["images"].get(name)!=digest or record["sources"].get(WALLPAPERS+path)!=digest
                    for name,(path,digest) in BACKGROUNDS.items())):
            raise RuntimeError("unverified DesktopPrefs: run preferences-check")
        profile="compose"
    if profile=="compose":
        native=ROOT/"ports/syllable/server-native"
        paths=(native/"caribe_backbuffer.h",native/"caribe_session.h",native/"caribe_surface.h",
               ROOT/"include/uapi/caribe_area.h")
        required=("desktop-backbuffer.patch","desktop-winselect.patch")
        units=record.get("units",{})
        if (record.get("composition")!={p.name:sha(p) for p in paths} or
                any(record["patches"].get(name)!=sha(PATCHES/name) for name in required) or
                units.get("native/syllable_session.cpp",{}).get("sourceSha256")!=
                sha(ROOT/"userland/syllable_session.cpp") or
                any(not units.get("session/"+name+".cpp",{}).get("objectSha256")
                    for name in ("server","toplayer","winselect","swindow"))):
            raise RuntimeError("unverified AppServer composition: run compose-check")
        profile="geometry"
    if profile=="geometry":
        native=ROOT/"ports/syllable/server-native"
        required=("desktop-geometry.patch","desktop-grip.patch","desktop-layout.patch","desktop-browser-limits.patch")
        if (any(record["patches"].get(name)!=sha(PATCHES/name) for name in required) or
                record.get("server",{}).get("adapterSha256")!=sha(native/"caribe_window_service.cpp") or
                record.get("saveBar")!=sha(native/"caribe_save_bar.h") or
                record.get("entryBar")!=sha(native/"caribe_entry_bar.h")):
            raise RuntimeError("unverified window geometry: run geometry-check")
        profile="clipboard"
    if profile=="clipboard":
        required=("desktop-terminal.patch","desktop-editor.patch","desktop-selection.patch")
        units=record.get("units",{})
        if (any(record["patches"].get(name)!=sha(PATCHES/name) for name in required) or
                units.get("native/syllable_terminal.cpp",{}).get("sourceSha256")!=
                sha(ROOT/"userland/syllable_terminal.cpp") or
                any(not units.get(unit,{}).get("objectSha256") for unit in
                    ("session/editor/util/clipboard.cpp","session/aterm/tview.cpp")) or
                record.get("terminalClipboard")!=units["session/editor/util/clipboard.cpp"]["objectSha256"]):
            raise RuntimeError("unverified Terminal clipboard: run clipboard-check")
        profile="spaces"
    if profile=="spaces":
        from syllable_desktop import SWITCHER, SWITCHER_INPUTS
        required=("desktop-spaces.patch","desktop-switcher.patch","desktop-switcher-local.patch","desktop-clock.patch")
        if (not {"Dock-session.elf","appserver.elf"}<=record["images"].keys() or
                any(record["patches"].get(name)!=sha(PATCHES/name) for name in required) or
                any(record["sources"].get(SWITCHER+name)!=digest for name,digest in SWITCHER_INPUTS.items())):
            raise RuntimeError("unverified Switcher: run spaces-check")
        profile="writer"
    if profile in ("studio","panel","writer") and not {"AEdit-session.elf","Terminal.elf"}<=record["images"].keys():
        raise RuntimeError("unverified Studio applications: run studio-check")
    if profile=="writer" and not {"desktop-work.patch","desktop-flow.patch"}<=record["patches"].keys():
        raise RuntimeError("unverified Work profile: run writer-check")
    if profile=="writer":
        if ("WorkBrowser-session.elf" not in record["images"] or
                not {"desktop-entries.patch","desktop-paint.patch","desktop-logout.patch"}<=record["patches"].keys()):
            raise RuntimeError("unverified Work file commands: run writer-check")
        watch="browser-watch.patch"
        if (not provider or provider.get("patches",{}).get(watch)!=sha(PATCHES/watch) or
                provider.get("browserAdapter")!=browser_adapter()):
            raise RuntimeError("unverified FileBrowser notifications: run writer-check")
        record={**record,"watchPatch":provider["patches"][watch],"browserAdapter":provider["browserAdapter"]}
    if profile=="panel" and "desktop-clock.patch" not in record["patches"]:
        raise RuntimeError("unverified DockClock: run panel-check")
    if profile=="terminal" and "Terminal.elf" not in record["images"]:
        raise RuntimeError("unverified Terminal: run terminal-check")
    # Separate file names from their digests in the published inventory.
    return {**record,**{key:[{"path":name,"sha256":digest} for name,digest in record[key].items()]
                        for key in ("sources","patches")}}


def profile_name(argv):
    for option,profile in (("--drop","drop"),("--graphical","graphical"),("--preferences","preferences"),
                           ("--compose","compose"),("--geometry","geometry"),("--clipboard","clipboard"),("--spaces","spaces"),("--writer","writer"),
                           ("--panel","panel"),("--studio","studio"),("--terminal","terminal"),
                           ("--tasks","tasks"),("--stacked","workspace"),("--dock","dock")):
        if option in argv: return profile
    return "desktop"


def main():
    p=argparse.ArgumentParser(allow_abbrev=False)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--matrix",action="store_true")
    mode.add_argument("--live",action="store_true")
    p.add_argument("--smp",type=int,choices=(1,2),default=1)
    p.add_argument("--rebuild",action="store_true")
    suite=p.add_mutually_exclusive_group()
    suite.add_argument("--dock",action="store_true")
    suite.add_argument("--stacked",action="store_true")
    suite.add_argument("--tasks",action="store_true")
    suite.add_argument("--studio",action="store_true")
    suite.add_argument("--writer",action="store_true")
    suite.add_argument("--spaces",action="store_true")
    suite.add_argument("--clipboard",action="store_true")
    suite.add_argument("--graphical",action="store_true")
    suite.add_argument("--drop",action="store_true")
    suite.add_argument("--preferences",action="store_true")
    suite.add_argument("--compose",action="store_true")
    suite.add_argument("--geometry",action="store_true")
    suite.add_argument("--panel",action="store_true")
    suite.add_argument("--terminal",action="store_true")
    args=p.parse_args()
    if (args.stacked or args.tasks) and args.live: p.error("use --dock --live for an interactive session")
    if args.panel and args.live: p.error("use --studio --live for the host-clock session")
    if args.clipboard and args.live: p.error("use --spaces --live for the Clipboard session")
    if args.geometry and args.live: p.error("use --spaces --live for window resizing")
    if args.drop and args.live: p.error("use --graphical --live for file drag")
    profile=profile_name(sys.argv[1:])
    wallpaper=args.preferences or args.graphical
    work=args.writer or args.spaces or args.clipboard or args.geometry or args.compose or args.drop or wallpaper
    studio=args.studio or args.panel or work
    image=profile if wallpaper else "writer" if work else "studio" if studio else profile if profile in ("desktop","terminal") else "dock"
    initrd=BUILD/("initrd-"+image+".img")
    run_session=session
    if args.graphical:
        from syllable_graphical import session as run_session
    elif args.drop:
        from syllable_drop import session as run_session
    elif args.preferences:
        from syllable_preferences import session as run_session
    elif args.compose:
        from syllable_compose import session as run_session
    elif args.geometry:
        from syllable_geometry import session as run_session
    elif args.clipboard:
        from syllable_transfer import session as run_session
    elif args.spaces:
        from syllable_spaces import session as run_session
    elif args.writer:
        from syllable_writer import session as run_session
    elif args.panel:
        from syllable_panel import session as run_session
    elif args.studio:
        from syllable_studio import session as run_session
    elif args.terminal:
        from syllable_terminal import session as run_session
    elif profile!="desktop":
        from functools import partial
        from syllable_dock import session as run_dock
        run_session=partial(run_dock,stacked=args.stacked,tasks=args.tasks or args.live)
    report=BUILD/("syllable-"+profile+("-gates" if args.matrix else "-live" if args.live else "-dev"))
    report.mkdir(exist_ok=True)
    result=report/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    def run(cmd): subprocess.run(cmd,cwd=ROOT,check=True)
    base=args.rebuild or not (BASE/"entry-summary.json").exists()
    if base:
        run(["make","build/libcaribe-syllable-thread.a","PYTHON="+Path(sys.executable).as_posix()])
        run([sys.executable,"scripts/audit-syllable-server-compile.py","--filebrowser-png"])
    browser=base or not (OUT/"result.json").exists()
    if browser: run([sys.executable,"scripts/syllable_apps.py"])
    prepare()
    provider=json.loads((OUT/"result.json").read_text())
    if not provider["linked"] or provider["missing"]: raise RuntimeError("missing FileBrowser providers")
    check(OUT/"FileBrowser-session.elf",provider["imageSha256"])
    if (browser or not (DESK/"result.json").exists() or
            ((studio or args.terminal) and not (DESK/"Terminal.elf").exists()) or
            (studio and not (DESK/"AEdit-session.elf").exists()) or
            (wallpaper and not (DESK/"DesktopPrefs-session.elf").exists())):
        run([sys.executable,"scripts/syllable_desktop.py",*(["--preferences"] if wallpaper else [])])
    record=json.loads((DESK/"result.json").read_text())
    if not record.get("linked") or record.get("browserBuild")!=sha(OUT/"result.json"):
        raise RuntimeError("stale desktop providers: run desktop-check")
    for name,digest in record["images"].items(): check(DESK/name,digest)
    inventory=build_receipt(record,profile,provider)
    run(["make",initrd.relative_to(ROOT).as_posix(),"PYTHON="+Path(sys.executable).as_posix()])
    if initrd.stat().st_size>16*1024*1024: raise RuntimeError("CaribeBootX initrd limit")
    inputs={"kernel":KERNEL,"boot":BUILD/"caribe_rv32.elf","initrd":initrd}
    if args.graphical: inputs["baseHfs"]=ROOT/"hfsplus.img"
    if args.matrix: inputs["secureFirmware"]=SECURE
    digests={name:sha(path) for name,path in inputs.items()}
    runs=[]
    with tempfile.TemporaryDirectory(dir=BUILD) as t:
        disk=shutil.copyfile(ROOT/"hfsplus.img",Path(t)/"private.img")
        updater=[sys.executable,ROOT/"scripts/update-hfs-kernel.py",disk]
        run([*updater,KERNEL,"--allow-grow"])
        run([*updater,initrd,"--path","/initrd.img","--allow-grow"])
        if args.studio and args.matrix:
            from syllable_editor_edge import make_fixture, session as edge_session
            fixture=Path(t)/"editor-edge.img"
            make_fixture(initrd,fixture)
            digests["editorEdgeInitrd"]=sha(fixture)
        cases=[(1,"default"),(2,"default"),(2,str(SECURE))]
        for smp,bios in cases if args.matrix else [(args.smp,"default")]:
            name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"
            dest=report/name
            dest.mkdir(exist_ok=True)
            runs.append(dict(case=name,**run_session(disk,dest,smp,bios,args.live)))
            if args.studio and args.matrix:
                check(fixture,digests["editorEdgeInitrd"])
                runs[-1]["edge"]=edge_session(KERNEL,fixture,dest/"edge",smp,bios)
            if args.writer and args.matrix:
                from syllable_writer_edge import session as writer_edge
                from syllable_entries import session as entries
                from syllable_logout import session as logout
                runs[-1]["edge"]=writer_edge(disk,dest/"edge",smp,bios)
                runs[-1]["entries"]=entries(disk,dest/"entries",smp,bios)
                runs[-1]["logout"]=logout(disk,dest/"logout",smp,bios)
            if args.drop and args.matrix:
                runs[-1]["race"]=run_session(disk,dest/"race",smp,bios,race=True)
            if args.graphical and args.matrix:
                from syllable_graphical import recover
                workflow=run_session(disk,dest/"work",smp,bios,workflow=True)
                if workflow["diskSha256"]!=runs[-1]["diskSha256"]:
                    raise RuntimeError("Work was not tested on the graphical boot image")
                runs[-1]["work"]=workflow
                fallback={"opensbi-smp1":"console","opensbi-smp2":"invalid","securesbi-smp2":"missing"}[name]
                runs[-1]["recovery"]=recover(KERNEL,initrd,dest/"recovery",smp,bios,fallback)
            if args.preferences and args.matrix:
                from syllable_preferences import pressure
                runs[-1]["pressure"]=pressure(disk,dest/"pressure",smp,bios)
            if args.compose and args.matrix:
                from syllable_geometry import session as geometry
                (dest/"geometry").mkdir(exist_ok=True)
                runs[-1]["geometry"]=geometry(disk,dest/"geometry",smp,bios,compose=True)
            if args.spaces and args.matrix:
                from syllable_spaces import pressure
                from syllable_reveal import session as reveal
                runs[-1]["pressure"]=pressure(disk,dest/"pressure",smp,bios)
                runs[-1]["reveal"]=reveal(disk,dest/"reveal",smp,bios)
            if args.clipboard and args.matrix:
                from syllable_transfer import boundaries
                runs[-1]["boundaries"]=boundaries(disk,dest/"boundaries",smp,bios)
            print(name,"PASS",flush=True)
        for name,path in inputs.items(): check(path,digests[name])
        if args.graphical and not args.live:
            from syllable_graphical import keep_disk
            for item in runs:
                item["localImage"]=keep_disk(disk,item,KERNEL,initrd)
    result.write_text(json.dumps({"result":"PASS","runs":runs,"live":args.live,
                                  "secureFirmware":None,**digests,"build":inventory},indent=2)+"\n")


if __name__=="__main__":
    try: main()
    except Exception as exc:
        profile=profile_name(sys.argv[1:])
        report=BUILD/("syllable-"+profile+("-gates" if "--matrix" in sys.argv else "-live" if "--live" in sys.argv else "-dev"))
        if report.exists():
            (report/"verification.json").write_text(json.dumps({"result":"FAIL","errorType":type(exc).__name__})+"\n")
        raise
