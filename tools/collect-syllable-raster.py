#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Collect compact evidence from three real boots. Never synthesizes a guest run."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def collect(profile="raster"):
    SERVER = BUILD / f"syllable-server-{profile}"
    OUT = ROOT / f"docs/evidence/syllable-server-{profile}-20261128"
    audit = load(SERVER / "audit.json")
    require(audit["sourcesModified"] and not audit["linked"] and not audit["appServerRunning"], "wrong server profile")
    units = audit["units"]
    require(len(units) == 27 and [r["unit"] for r in units] == audit["inventory"], "incomplete inventory")
    failed = [r["unit"] for r in units if r["exitCode"]]
    require(failed == ["vesadrv", "server"], "frontier changed; review the new compiler results")
    for row in units:
        if not row["exitCode"]:
            require(digest(SERVER / (row["unit"] + ".o")) == row["objectSha256"], "stale " + row["unit"])
    dd = next(row for row in units if row["unit"] == "ddriver")
    require(digest(ROOT / "ports/syllable/server-patches/ddriver-raster-rv32.patch") == dd["patchSha256"], "stale patch")
    require(digest(SERVER / "ddriver.cpp") == dd["sourceSha256"], "stale prepared driver")
    probe = digest(SERVER / f"syllable-{profile}-probe.elf")
    detail = audit["displayProbe" if profile == "display" else "probe"]
    require(probe == detail["sha256"], "stale probe")
    display_inputs = {}
    if profile == "display":
        desktop = next(r for r in units if r["unit"] == "desktop")
        require(desktop["patchSha256"] == digest(ROOT / "ports/syllable/server-patches/desktop-display-rv32.patch"), "stale desktop patch")
        display_inputs = {"desktopPatchSha256": desktop["patchSha256"], "sources": detail["sources"]}
        for file, sha in detail["sources"].items():
            directory = ROOT / ("userland" if file == "syllable_display_probe.cpp" else "ports/syllable/server-native")
            require(digest(directory / file) == sha, "stale display source " + file)
        bitmap = next(s for s in audit["sources"] if s["path"].endswith("/libsyllable/gui/bitmap.cpp"))
        require(digest(SERVER / "client-bitmap.cpp") == bitmap["normalizedSha256"], "stale client Bitmap")
        display_inputs["clientBitmap"] = bitmap
    kernel = ROOT.parent.parent / "xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-full-stage0.elf"
    old = {}
    for name in ("syllable-heap-v0.15", "syllable-dispatch-v0.16", "syllable-variant-v0.17"):
        after = load(ROOT / "docs/evidence" / name / "rebuild.json")["after"]
        for record in after:
            path = record["path"]
            require(digest(kernel if path == "xnu" else ROOT / path) == record["sha256"], "changed baseline " + path)
        old[name] = len(after)
    validate = runpy.run_path(str(ROOT / "scripts/test-graphics.py"))[f"validate_{profile}_tile"]
    cases = []
    files = []
    for name, smp in (("opensbi", 1), ("opensbi", 2), ("securesbi", 2)):
        case = f"{name}-smp{smp}-imacsu-{profile}"
        src = BUILD / "graphics-tests" / case
        report = load(src / "result.json")
        require(report["result"] == "PASS" and report["baseIsa"] == "rv32imac" and report["smp"] == smp and
                (report["bios"] == "default") == (name == "opensbi"), "wrong guest " + case)
        for key, want in ((profile+"Probe", probe), ("xnu", digest(kernel)), ("cbx", digest(BUILD / "caribe_rv32.elf")),
                          ("initrd", digest(BUILD / f"initrd-{profile}.img"))):
            require(report["artifactSha256"][key] == want, "stale guest input " + key)
        frame = src / ("00-native-display.png" if profile == "display" else "00-server-raster.png")
        require(digest(frame) == report["screenshots"][frame.name], "stale scanout")
        with Image.open(frame) as img:
            validate(img)
        uart = (src / "serial.txt").read_bytes()
        lines = uart.decode(errors="replace").splitlines()
        markers = ["[CaribeBootX] HFS+ native boot via virtio-blk", "[XNU-CaribeOS] riscv32_kernel_entry",
                   f"[linux-exec] execve path=/bin/syllable-{profile}-probe transactional commit"]
        if profile == "display":
            markers.extend(["[syllable-display] clone ENOSPC: backing allocation reclaimed, no published bitmap PASS",
                            "[syllable-display] SrvBitmap registered; object=1 views=2 fill/line/overlap=3 offscreen=0 released PASS"])
        else:
            markers.append("[syllable-raster] overlap=7168 padded-rgb565=ok clip=ok blit=1 present=1 PASS")
        markers.extend([profile.upper()+"_STATUS=0", "[process-gate-11] Bash exited status=0 and PID1 reaped PID2 PASS"])
        if smp == 2:
            markers.append("[smp-gate-f] dual-processor kernel scheduler and RV32A locks PASS")
        excerpt = []
        for marker in markers:
            hits = [line for line in lines if line.startswith(marker)]
            require(len(hits) == 1, "missing/ambiguous UART: " + marker)
            excerpt.append(hits[0])
        cases.append({"case": case, "uartSha256": hashlib.sha256(uart).hexdigest(), "uartLines": excerpt,
                      "graphicsGates": report["gates"], "inputHashes": report["artifactSha256"],
                      "captureSha256": digest(frame)})
        files.append((frame, case + ".png"))
    OUT.mkdir(parents=True, exist_ok=True)
    for src, dst in files:
        shutil.copyfile(src, OUT / dst)
    summary = {"upstreamRevision": audit["upstreamRevision"],
               "compiledObjects": [{"unit": r["unit"], "elfSha256": r["objectSha256"]} for r in units if not r["exitCode"]],
               "unported": failed, "driver": {k: v for k, v in dd.items() if k.endswith("Sha256")},
               **({"display": display_inputs} if display_inputs else {}),
               "baselineRecordsRechecked": old, "cases": cases, "appServerRunning": False}
    (OUT / "verification.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("PASS: 25 compiled units; three QMP captures, UART and baseline records verified")


def about_receipts(lines,server_pid,about):
    pid,tid=str(about["client"]),str(about["worker"])
    require(pid!=server_pid and tid not in (pid,server_pid,"0") and about["machine"]=="riscv32" and
            about["epochs"]==[0,1,2] and about["decorationClose"] is True, "wrong About identity or state")
    expected=[f"[syllable-label] client={pid} server={server_pid} worker={tid} machine=riscv32",
              *(f"[syllable-label] paint={tid} epoch={n}" for n in range(3)),
              "[syllable-label] decoration-close=1 detached=1 joined=1 PASS","LABEL_STATUS=0"]
    require([l for l in lines if l.startswith(("[syllable-label]", "LABEL_STATUS="))]==expected,
            "missing or unordered About events")
    return expected


def verified_workers(lines, server_pid, application=False, metrics=None, window=False, widget=None, about=None):
    lines = [line.removeprefix("bash-5.3$ ") for line in lines]
    pattern = re.compile(r"\[syllable-peer\] client=([1-9]\d*) server=([1-9]\d*) channel=([1-9]\d*) qualifiers=0 close=(quit|abandon) PASS")
    clients = [m for line in lines if (m := pattern.fullmatch(line))]
    require([m[4] for m in clients] == ["quit", "abandon"] and len({m[1] for m in clients}) == 2 and
            len({m[3] for m in clients}) == 2 and all(m[2] == server_pid != m[1] for m in clients),
            "expected distinct live authenticated client/server channels")
    expected = [f"[AppServer] joined app worker owner={m[1]}" for m in clients]
    app_lines = []
    if application:
        pat = re.compile(r"\[syllable-app\] client=([1-9]\d*) server=([1-9]\d*) channel=([1-9]\d*) locale=es shift=1 callbacks=1/1/1 singleton=cleared PASS")
        actual = [m for line in lines if (m := pat.fullmatch(line))]
        client_pids = {m[1] for m in clients}
        require(len(actual) == 1 and actual[0][1] not in client_pids and actual[0][1] != server_pid and
                actual[0][2] == server_pid and [l for l in lines if l.startswith("APP_STATUS=")] == ["APP_STATUS=0"],
                "wrong original Application lifecycle")
        expected.append(f"[AppServer] joined app worker owner={actual[0][1]}")
        app_lines = [actual[0][0], "APP_STATUS=0", "Preferred Language: es (prio 0)", "Preferred Language: en (prio 1)"]
        require(all(lines.count(l) == 1 for l in app_lines), "missing original preferred language/callback evidence")
        if metrics is not None:
            font = re.compile(r"\[syllable-type\] client=([1-9]\d*) server=([1-9]\d*) i=(\d+) W=(\d+) W20=(\d+) accent=(\d+) mono=(\d+) asc=(\d+) asc20=(\d+) rollback=1 stale=1 malformed=1 PASS")
            found = [m for line in lines if (m := font.fullmatch(line))]
            require(len(found) == 1 and found[0][1] not in {*client_pids, actual[0][1], server_pid} and
                    found[0][2] == server_pid and [l for l in lines if l.startswith("TYPE_STATUS=")] == ["TYPE_STATUS=0"],
                    "wrong View/Font client or exit")
            values = tuple(map(int, found[0].groups()[2:]))
            i, w, w20, accent, mono, asc, asc20 = values
            require(0 < i < w < w20 and min(accent, mono) > 0 and 0 < asc < asc20 and
                    dict(zip(("i","W","W20","accent","mono","asc","asc20"), values)) == metrics, "wrong native font metrics")
            expected.append(f"[AppServer] joined app worker owner={found[0][1]}")
            app_lines.extend((found[0][0], "TYPE_STATUS=0"))
            if window:
                pat = re.compile(r"\[syllable-window\] client=([1-9]\d*) server=([1-9]\d*) channel=([1-9]\d*) layer=(\d+) paint=1 malformed=1 ready")
                draws = [m for line in lines if (m := pat.fullmatch(line))]
                others = {*client_pids,actual[0][1],found[0][1],server_pid}
                close = "[syllable-window] close acknowledged; channel revoked PASS"
                require(len(draws)==2 and len({m[1] for m in draws})==len({m[3] for m in draws})==2 and
                        all(m[2]==server_pid and m[1] not in others for m in draws) and
                        lines.count(close)==1 and [l for l in lines if l.startswith("WINDOW_STATUS=")]==["WINDOW_STATUS=0"]*2,
                        "missing separate window paints, closes or owner identities")
                expected.extend(f"[AppServer] joined app worker owner={m[1]}" for m in draws)
                app_lines.extend([m[0] for m in draws]+[close,"WINDOW_STATUS=0"])
                if widget is not None:
                    pattern_widget = re.compile(r"\[syllable-widget\] client=([1-9]\d*) server=([1-9]\d*) worker=([1-9]\d*) paint=([1-9]\d*) rollback=1 ready")
                    ready = [m for line in lines if (m := pattern_widget.fullmatch(line))]
                    require(len(ready)==1, "missing/duplicate widget ready")
                    m = ready[0]
                    require(m[1] not in others | {d[1] for d in draws} and m[2]==server_pid and
                            m[3]==m[4] and m[3] not in (m[1],m[2]) and
                            widget=={"client":int(m[1]),"paintThread":int(m[3]),"clickThread":int(m[3]),
                                     "detached":1,"eventsRevoked":True}, "unexpected widget/worker identity")
                    callbacks = [m[0], "[syllable-widget] click="+m[3],
                                 "[syllable-widget] detached=1 joined=1 events=revoked PASS","WIDGET_STATUS=0"]
                    require([l for l in lines if l.startswith(("[syllable-widget]", "WIDGET_STATUS="))]==callbacks and
                            not any("render not acknowledged" in l or "Window::_Cleanup() failed" in l for l in lines),
                            "missing or unordered widget repaint/input/close")
                    expected.append(f"[AppServer] joined app worker owner={m[1]}")
                    app_lines.extend(callbacks)
    if about is not None:
        join=f"[AppServer] joined app worker owner={about['client']}"
        require(widget is not None and join not in expected, "About reused a client identity")
        app_lines.extend(about_receipts(lines,server_pid,about))
        expected.append(join)
    require([line for line in lines if line.startswith("[AppServer] joined app worker ")] == expected and
            [line for line in lines if line.startswith("PEER_STATUS=")] == ["PEER_STATUS=0"] * 2,
            "missing/duplicated worker join or client exit")
    return [line for line in lines if pattern.fullmatch(line) or line in expected or line in app_lines or line == "PEER_STATUS=0"]


def collect_session(profile="session"):
    label = profile == "label"
    widget = label or profile == "widget"
    window = widget or profile == "window"
    typography = profile == "type" or window
    app = profile == "app" or typography
    peer = profile == "peer" or app
    stage = BUILD / f"syllable-server-{profile}"
    entry = load(stage / "entry-summary.json")
    require(entry["unportedOriginalUnits"] == ["vesadrv"] and len(entry["compiledOriginalUnits"]) == 26,
            "unexpected session compiler inventory")
    link = entry["link"]
    require(not link["exitCode"] and not link["undefined"] and digest(stage / "appserver.elf") == link["elfSha256"],
            "missing verified server executable")
    for obj in link["inputs"]:
        require(digest(ROOT / obj["path"]) == obj["sha256"], "changed link input " + obj["path"])
    if window:
        nm = ROOT.parent.parent / "msys64/ucrt64/bin/riscv64-unknown-elf-nm.exe"
        required = ("SrvWindow::SrvWindow(char const*", "SrvWindow::R_Render(", "WndBorder::Paint(",
                    "DefaultDecorator::Render(", "Layer::Paint(", "TopLayer::UpdateRegions(", "SrvApplication::OpenNativeWindow(")
        elf = stage / "appserver.elf"
        symbols = subprocess.check_output([nm, "-C", elf], text=True)
        require(all(" T "+s in symbols for s in required) and not subprocess.check_output([nm,"-u",elf]).strip(),
                "missing native window server symbols")
        entry["windowServerSymbols"] = required
    for name, value in entry["sessionPatches"].items():
        require(digest(ROOT / "ports/syllable/server-patches" / name) == value, "changed session patch " + name)
    entry["sessionPatches"] = [{"path": p, "sha256": v} for p, v in entry["sessionPatches"].items()]
    graphics = runpy.run_path(str(ROOT / "scripts/test-graphics.py"))
    dest = ROOT / "docs/evidence" / f"syllable-server-{profile}-{'20261129' if peer else '20261128'}"
    files, runs = [], []
    for firmware, smp in (("opensbi", 1), ("opensbi", 2), ("securesbi", 2)):
        case = f"{firmware}-smp{smp}-imacsu-{profile}"
        src = BUILD / "graphics-tests" / case
        report = load(src / "result.json")
        require(report["result"] == "PASS" and report["baseIsa"] == "rv32imac" and report["smp"] == smp and
                (report["bios"] == "default") == (firmware == "opensbi") and report["originalAppServer"]["keyboardReload"],
                "wrong guest or incomplete input gate " + case)
        images = [src / (p + ".png") for p in ("00-server-cursor", "01-server-pointer")]
        if window:
            images.extend(src / (p+".png") for p in ("02-native-window","03-window-closed","04-window-abandoned"))
        if widget:
            images.extend(src / (p+".png") for p in ("05-widget-paint","06-widget-click","07-widget-closed"))
        if label:
            images.extend(src / (p+".png") for p in ("08-about-version","09-about-cpu","10-about-restored","11-about-closed"))
        for im in images:
            require(digest(im) == report["screenshots"][im.name], "changed capture")
            files.append((im, case + "-" + im.name))
        with Image.open(images[0]) as before, Image.open(images[1]) as after:
            graphics["validate_server_pointer"](before, after)
            if window:
                with Image.open(images[2]) as opened:
                    for path in images[3:5]:
                        with Image.open(path) as closed:
                            graphics["validate_server_window"](before, opened, closed)
            if widget:
                with Image.open(images[5]) as painted, Image.open(images[6]) as clicked, Image.open(images[7]) as closed:
                    graphics["validate_server_window"](before,painted,closed)
                    graphics["validate_server_window"](before,clicked,closed,(92,219,161))
            if label:
                with Image.open(images[8]) as version, Image.open(images[9]) as cpu, Image.open(images[10]) as again, Image.open(images[11]) as closed:
                    widths=graphics["validate_about"](before,version,cpu,again,closed)
                    require(widths==report["originalAppServer"]["about"]["inkWidths"],"changed About glyph extents")
        kernel_dir = ROOT.parent.parent / "xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE"
        kernel = kernel_dir / ("xnu-caribeos-rv32-ipc-peer.elf" if peer else "xnu-caribeos-rv32-full-stage0.elf")
        exe="syllable-about.elf" if label else f"syllable-{profile}-probe.elf"
        for key, expected in (("appServer", stage / "appserver.elf"), (profile+"Probe", stage / exe),
                              ("initrd", BUILD / f"initrd-{profile}.img"), ("cbx", BUILD / "caribe_rv32.elf"), ("xnu", kernel)):
            require(digest(expected) == report["artifactSha256"][key], "stale guest input " + key)
        if typography:
            client = entry["typeClient"]
            require(client["elfSha256"] == report["artifactSha256"]["typeProbe"] and
                    digest(ROOT / "userland/syllable_type_probe.cpp") == client["sourceSha256"] and
                    digest(stage / "syllable-app-probe.elf") == report["artifactSha256"]["appProbe"] and
                    report["originalAppServer"]["windowDisplayed"] is window, "stale View/Font inputs or window claim")
        if window:
            client = entry["windowClient"]
            require(client["elfSha256"] == report["artifactSha256"]["windowProbe"] and
                    digest(ROOT / "userland/syllable_window_probe.cpp") == client["sourceSha256"] and
                    digest(ROOT / "ports/syllable/server-native/caribe_window_service.cpp") == client["serviceSha256"] and
                    digest(stage / "syllable-type-probe.elf") == report["artifactSha256"]["typeProbe"], "stale window sources")
        if app:
            require(report["originalAppServer"]["applicationRun"] and entry["applicationClient"]["elfSha256"] ==
                    report["artifactSha256"]["appProbe"] and digest(stage / "syllable-peer-probe.elf") ==
                    report["artifactSha256"]["peerProbe"], "stale app clients")
            for obj, expected in entry["applicationClient"]["objects"].items():
                directory = BUILD / "syllable-client-native" if obj == "view.o" else stage
                require(digest(directory / obj) == expected, "changed application object: " + obj)
        if widget:
            client = entry["widgetClient"]
            require(client["elfSha256"]==report["artifactSha256"]["widgetProbe"] and
                    client["sourceSha256"]==digest(ROOT / "userland/syllable_widget_probe.cpp"), "stale widget probe")
        if label:
            client=entry["about"]
            require(client["elfSha256"]==report["artifactSha256"]["labelProbe"] and
                    client["sourceSha256"]==digest(ROOT / "userland/syllable_about.cpp") and
                    client["stringView"]["normalizedSha256"]==digest(stage / "stringview.cpp") and
                    client["stringView"]["objectSha256"]==digest(stage / "stringview.o"), "changed StringView or About inputs")
        lines = (src / "serial.txt").read_bytes().decode(errors="replace").splitlines()
        markers = ["[CaribeBootX] HFS+ native boot via virtio-blk", "[XNU-CaribeOS] riscv32_kernel_entry",
                   "[linux-exec] execve path=/bin/appserver transactional commit", "Directory '/system/fonts/' scanned 3 fonts found",
                   "[AppServer] title and tool glyphs ready", "[AppServer] native request port ",
                   *([] if peer else ["[syllable-session] client=", "SESSION_STATUS=0"]),
                   "[AppServer] request port closed", "SERVER_REAP=0",
                   "[process-gate-11] Bash exited status=0 and PID1 reaped PID2 PASS"]
        if smp == 2:
            markers.append("[smp-gate-f] dual-processor kernel scheduler and RV32A locks PASS")
        excerpt = []
        for marker in markers:
            hits = [line for line in lines if line.startswith(marker)]
            require(len(hits) == 1, "missing/ambiguous guest evidence " + marker)
            excerpt.append(hits[0])
        closed = next(line for line in excerpt if line.startswith("[AppServer] request port closed"))
        live = lines[lines.index(excerpt[5])+1:lines.index(closed)]
        if peer:
            pid = re.search(r"\bpid=(\d+)\b", excerpt[2])
            require(pid and report["originalAppServer"]["workersJoined"] == 2 + int(app) + int(typography) + 2*int(window) + int(widget)+int(label), "missing live server")
            excerpt[6:6] = verified_workers(live, pid[1], app, report["originalAppServer"]["nativeViewFont"] if typography else None,
                                            window, report["originalAppServer"]["widgetCallbacks"] if widget else None,
                                            report["originalAppServer"]["about"] if label else None)
            if app:
                early = lines[:lines.index(excerpt[2])]
                rollback = "[syllable-app] absent server: construction rolled back PASS"
                require(early.count(rollback) == 1 and early.count("ABSENT_STATUS=0") == 1, "missing constructor rollback")
                excerpt[2:2] = [rollback, "ABSENT_STATUS=0"]
        else:
            peers = re.fullmatch(r"\[syllable-session\] client=(\d+) server=(\d+) typed settings and registration rejection PASS", excerpt[6])
            require(peers and peers[1] != peers[2], "client and server must be separate processes")
        require(sum(line.removeprefix("bash-5.3$ ") == "Load configuration" for line in live) == 1,
                "missing single keyboard reload")
        runs.append({"case": case, "uartSha256": digest(src / "serial.txt"), "uart": excerpt, "reloadCountAfterStartup": 1,
                     "artifacts": report["artifactSha256"], "scanouts": {i.name: digest(i) for i in images}})
    dest.mkdir(parents=True, exist_ok=True)
    for source, name in files:
        shutil.copyfile(source, dest / name)
    (dest / "verification.json").write_text(json.dumps({"compile": entry, "runs": runs, "originalServerExecuted": True,
                                                       "desktopRunning": False}, indent=2) + "\n")
    print(f"PASS: {profile} server/client evidence from three boots and {len(files)} QMP frames verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("raster", "display", "session", "peer", "app", "type", "window", "widget", "label"), default="raster")
    profile = parser.parse_args().profile
    if profile in ("session", "peer", "app", "type", "window", "widget", "label"):
        collect_session(profile)
    else:
        collect(profile)
