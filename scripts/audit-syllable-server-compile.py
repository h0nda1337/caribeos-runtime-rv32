#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Compile the actual AppServer inventory, preserving unfinished work explicitly."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / "build/syllable-upstream-audit"
PREFIX = "system/sys/appserver/appserver/server/"
REV = "579e480a005321cc320e7e355e8dff398b689be8"


GUI_LINK_GUARDS=("-Wl,--wrap=spawn_thread,--wrap=malloc,--wrap=calloc,--wrap=realloc,--wrap=free,"
                 "--wrap=posix_memalign,--wrap=aligned_alloc,--wrap=_Unwind_Find_FDE,"
                 "--wrap=__cxa_guard_acquire,--wrap=__cxa_guard_release,--wrap=__cxa_guard_abort")


def check_gui_heap(symbols):
    defined={row.split()[-1] for row in symbols.splitlines() if " T " in row}
    missing={"caribe_heap_init","__wrap_spawn_thread","__wrap_malloc","__wrap_free"}-defined
    if missing: raise RuntimeError("missing GUI heap guards: "+", ".join(sorted(missing)))


def gui_flags(OUT,widget,label,png):
    cxx = ROOT / "build/cxx-rv32-sysroot/usr/include/c++/15.1.0"
    includes = [OUT, OUT / "include", ROOT / "ports/syllable/server-native", cxx, cxx / "riscv32-unknown-linux-musl", ROOT / "build/syllable-variant/include",
                ROOT / "ports/syllable/native", ROOT / "build/syllable-looper/native/include", ROOT / "build/syllable-looper/include"]
    includes += [ROOT / "build" / name / "include" for name in ("syllable-looper-runtime", "syllable-queue", "syllable-thread", "syllable-locker", "syllable-string", "syllable-native")]
    includes += [ROOT / "build/freetype-rv32-sysroot/usr/include/freetype2", ROOT / "third_party/syllable/system/sys/include"]
    flags = ["-O2", "-std=gnu++17", "-D_GNU_SOURCE", "-D__NO_SCREENSHOT_SUPPORT__=1", "-ffunction-sections", "-fdata-sections",
             "-msmall-data-limit=0", "-Wall", "-Wextra", "-DCARIBE_SYLLABLE_MESSAGE_CORE", "-DCARIBE_SYLLABLE_MESSAGE_DELIVERY",
             "-DCARIBE_SYLLABLE_MESSAGE_VARIANT", "-include", "third_party/syllable/system/sys/include/atheos/kdebug.h",
             "-include", "string.h", "-include", "limits.h", "-include", "ports/syllable/native/atheos/types.h",
             *["-I" + str(path) for path in includes]]
    if widget:
        flags.append("-DCARIBE_SYLLABLE_WIDGET")
    if label:
        flags.append("-DCARIBE_SYLLABLE_LABEL")
    if png: flags.extend(["-DCARIBE_SYLLABLE_PNG","-Iinclude"])
    return flags


def client_helpers():
    spec = importlib.util.spec_from_file_location("server_client_source_guards", ROOT / "scripts/audit-syllable-client-compile.py")
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def inventory(data):
    logical = data.decode().replace("\r\n", "\n").replace("\\\n", " ")
    match = re.search(r"(?m)^OBJS\s*=\s*(.*)$", logical)
    if match is None:
        raise RuntimeError("missing original AppServer object inventory")
    names = match[1].split()
    if len(names) != 27 or len(set(names)) != 27 or not all(re.fullmatch(r"[a-z0-9_]+\.o", name) for name in names):
        raise RuntimeError("unexpected original AppServer inventory; review instead of silently skipping units")
    return [name[:-2] for name in names]


def locale_fixture():
    # Independent fixture for the little-endian RV32 Settings-v1 format:
    # Message header, one variable-size T_STRING array, two LANG entries.
    chunks = b"".join(struct.pack("<I", len(s)) + s for s in (b"es\0", b"en\0"))
    array_size = 28 + 4 + len(chunks)
    array = struct.pack("<6IB3x", 0, array_size, array_size, 0, 2, 9, 4) + b"LANG" + chunks
    message = struct.pack("<7i", 28 + len(array), 0, -1, -1, -1, -1, 0) + array
    return struct.pack("<4I", 0x53626c53, 16, 1, len(message)) + message


def link_server(out, units, cxx_cmd, env, nm, extra=()):
    """Attempt the real main program. Never substitute a missing provider."""
    client = ROOT / "build/syllable-client-native"
    audit = json.loads((client / "audit.json").read_text())
    if audit["upstreamRevision"] != REV:
        raise RuntimeError("client objects from another revision")
    expected_clients = {"application", "invoker", "window", "view", "font", "control"}
    if len(audit["units"]) != len(expected_clients) or {r["unit"] for r in audit["units"]} != expected_clients:
        raise RuntimeError("unexpected client foundation inventory")
    inputs = [out / (u + ".o") for u in units if u != "vesadrv"]
    inputs += [out / (u + ".o") for u in ("caribe_display", "dbprintf", "client-bitmap", "region", "shortcutkey")]
    inputs.extend(extra)
    for row in audit["units"]:
        obj = client / (row["unit"] + ".o")
        if row["exitCode"] or hashlib.sha256(obj.read_bytes()).hexdigest() != row["objectSha256"]:
            raise RuntimeError("unverified GUI client object: " + row["unit"])
        inputs.append(obj)
    inputs += [ROOT / "build" / p for p in ("native-cxx-context/eh_globals.o", "native-cxx-context/eh_alloc.o",
                                            "syllable_cxx_context.o", "syllable_heap_runtime.o")]
    archives = ["build/libcaribe-syllable-" + u + ".a" for u in
                ("variant", "messenger", "looper", "queue", "thread", "string", "locker", "native")]
    archives.append("build/freetype-rv32-sysroot/usr/lib/libfreetype.a")
    target = out / "appserver.candidate.elf"
    guarded=out/"caribe_gui_threads.o" in inputs
    command = [*cxx_cmd, *map(str, inputs), "-Wl,--gc-sections", *([GUI_LINK_GUARDS] if guarded else []),
               "-Wl,--start-group", *archives,
               "-Lbuild/cxx-rv32-sysroot/usr/lib/rv32imac/ilp32", "-lstdc++", "-Wl,--end-group", "-o", str(target)]
    result = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (out / "appserver-link.txt").write_bytes(result.stdout)
    missing = sorted(set(re.findall(r"undefined reference to [`']([^\n]+)'", result.stdout.decode(errors="replace"))))
    info = {"exitCode": result.returncode, "undefined": missing, "command": command,
            "logSha256": hashlib.sha256(result.stdout).hexdigest(),
            "inputs": [{"path": p.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                       for p in [*inputs, *(ROOT / a for a in archives)]]}
    if not result.returncode:
        syms = subprocess.check_output([nm, "-C", str(target)], text=True)
        if guarded: check_gui_heap(syms)
        if " T AppServer::Run()" not in syms or " T main" not in syms or subprocess.check_output([nm, "-u", str(target)]).strip():
            raise RuntimeError("not a fully linked original AppServer")
        info["elfSha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
        target.replace(out / "appserver.elf")
    return info


def link_window_client(out, win_sources, app_objects, cxx_cmd, client_libs, original, compile_unit, sources, env, nm):
    """Independent link-only gate: never install the unfinished window client."""
    win = out / "window-client"
    win.mkdir(exist_ok=True)
    for name in win_sources:
        original(name, win / Path(name).relative_to("system/sys/appserver/libsyllable/gui"))
    window_objects = [out / p for p in ("shortcutkey.o", "client-bitmap.o", "region.o")]
    window_objects.extend(ROOT / "build/syllable-client-native" / (p + ".o") for p in ("view", "window", "control", "invoker", "font"))
    for name in win_sources:
        src = win / Path(name).name
        if src.suffix != ".cpp":
            continue
        obj = src.with_suffix(".o")
        built = compile_unit([*cxx_cmd, "-c", str(src), "-o", str(obj)])
        (win / (src.stem + "-compile.txt")).write_bytes(built.stdout)
        built.check_returncode()
        window_objects.append(obj)
    exe = win / "syllable-window-client.elf"
    client_src = ROOT / "userland/syllable_window_client.cpp"
    with (win / "link.txt").open("wb") as log:
        subprocess.run([*cxx_cmd, str(client_src), *app_objects, *map(str, window_objects),
                        *client_libs, "-o", str(exe)], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    symbols = subprocess.check_output([nm, "-C", str(exe)], text=True)
    required = ("os::Window::Window(", "os::Window::Show(bool)", "os::Window::AddChild(",
                "os::View::View(", "os::Application::CreateWindow(", "os::Menu::Open(",
                "os::ScrollBar::SetScrollTarget(", "os::Desktop::GetResolution() const")
    if any(" T " + name not in symbols for name in required) or subprocess.check_output([nm, "-u", str(exe)]).strip():
        raise RuntimeError("incomplete Window/View executable")
    receipt = {"result": "LINKED_NOT_RUN", "installedInInitrd": False, "windowDisplayed": False,
               "upstreamRevision": REV, "elfSha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
               "clientSourceSha256": hashlib.sha256(client_src.read_bytes()).hexdigest(),
               "symbolsChecked": required, "sources": [s for s in sources if s["path"] in win_sources],
               "objects": [{"path": p.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                           for p in [*(Path(a) for a in app_objects), *window_objects]]}
    (win / "link-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print("Window/View client executable: LINKED_NOT_RUN", flush=True)
    return window_objects


def link_about(out, upstream_path, original, compile_unit, command, libs, env, nm):
    src, obj = out / "stringview.cpp", out / "stringview.o"
    upstream = original(upstream_path, src)
    built = compile_unit([*command,"-c",str(src),"-o",str(obj)])
    (out / "stringview-compile.txt").write_bytes(built.stdout)
    built.check_returncode()
    client, exe = ROOT / "userland/syllable_about.cpp", out / "syllable-about.elf"
    with (out / "about-link.txt").open("wb") as log:
        subprocess.run([*command,str(client),str(obj),*libs,"-o",str(exe)],cwd=ROOT,env=env,
                       stdout=log,stderr=subprocess.STDOUT,check=True)
    required = ("os::StringView::Paint(", "os::StringView::SetString(", "os::View::DrawText(",
                "os::View::Invalidate(bool)", "os::Window::Show(bool)", "os::Application::Run()")
    symbols = subprocess.check_output([nm,"-C",exe], text=True)
    if any(" T "+s not in symbols for s in required) or subprocess.check_output([nm,"-u",exe]).strip():
        raise RuntimeError("incomplete About application")
    return {"elfSha256":hashlib.sha256(exe.read_bytes()).hexdigest(),
            "sourceSha256":hashlib.sha256(client.read_bytes()).hexdigest(), "symbolsChecked":required,
            "stringView":{"path":upstream_path,"normalizedSha256":hashlib.sha256(upstream).hexdigest(),
                          "objectSha256":hashlib.sha256(obj.read_bytes()).hexdigest()}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--retain-evidence", action="store_true", help="Retain truthful partial compiler proof, never server runtime success")
    parser.add_argument("--native-raster", action="store_true", help="Compile the RV32 scalar DisplayDriver; keep the pristine inventory separate")
    parser.add_argument("--check-raster", action="store_true", help="Gate only the raster profile and its probe; reject new unported units")
    parser.add_argument("--check-display", action="store_true", help="Build the native DisplayDriver used by desktop.cpp and its separate guest test")
    parser.add_argument("--link-server", action="store_true", help="Attempt to link the actual native AppServer entry; unresolved providers fail the command")
    parser.add_argument("--native-session", action="store_true", help="Link original AppServer with native input and the static default decorator")
    parser.add_argument("--peer-session", action="store_true", help="Build the sender-authenticated native AppServer and registration client")
    parser.add_argument("--application-session", action="store_true", help="Also link the real Application/Locale/Looper client")
    parser.add_argument("--window-client", action="store_true", help="Additionally link a real Window/View executable; do not install or run it")
    parser.add_argument("--type-session", action="store_true", help="Build the native View/Font metrics runtime gate")
    parser.add_argument("--window-session", action="store_true", help="Build the visible SrvWindow protocol session")
    parser.add_argument("--widget-session", action="store_true", help="Build the original Window looper and child View runtime")
    parser.add_argument("--label-session", action="store_true", help="Run the stock StringView in the About application")
    parser.add_argument("--filebrowser-frontier", action="store_true", help="Compile the four original FileBrowser units, no installation or boot claim")
    parser.add_argument("--filebrowser-resources", action="store_true", help="Build the resource reader, independent of the FileBrowser executable link")
    parser.add_argument("--filebrowser-png", action="store_true", help="Build the native Syllable PNG translator and reader")
    args = parser.parse_args()
    png=args.filebrowser_png
    resources_only=args.filebrowser_resources or png
    del args.filebrowser_png
    del args.filebrowser_resources
    args.filebrowser_frontier |= resources_only
    if args.filebrowser_frontier and any(v for k,v in vars(args).items() if k!="filebrowser_frontier"):
        parser.error("FileBrowser compilation must use its own profile")
    args.label_session |= args.filebrowser_frontier
    args.widget_session |= args.label_session
    args.window_session |= args.widget_session
    args.type_session |= args.window_session
    args.window_client |= args.type_session
    args.application_session |= args.window_client
    args.peer_session |= args.application_session
    args.native_session |= args.peer_session
    args.link_server |= args.native_session
    args.check_display |= args.link_server
    args.native_raster |= args.check_raster or args.check_display
    OUT = ROOT / "build" / ("syllable-window-frontier" if args.window_client else "syllable-server-app" if args.application_session else "syllable-server-peer" if args.peer_session else "syllable-server-session" if args.native_session else "syllable-server-entry" if args.link_server else "syllable-server-display" if args.check_display else
                            "syllable-server-raster" if args.native_raster else "syllable-server-frontier")
    if args.type_session:
        OUT = ROOT / ("build/syllable-server-window" if args.window_session else "build/syllable-server-type")
    if args.widget_session:
        OUT = ROOT / "build/syllable-server-widget"
    if args.label_session:
        OUT = ROOT / "build/syllable-server-label"
    if args.filebrowser_frontier:
        OUT = ROOT / ("build/syllable-png-frontier" if png else "build/syllable-filebrowser-frontier")
    if args.check_display and args.retain_evidence:
        parser.error("display evidence is retained separately from the historical compilation audits")
    helpers = client_helpers()
    if subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip() != REV:
        raise RuntimeError("wrong pinned upstream server revision")
    client_bitmap = "system/sys/appserver/libsyllable/gui/bitmap.cpp"
    entry_support = ["system/sys/appserver/libsyllable/" + item for item in ("gui/region.cpp", "util/shortcutkey.cpp")] if args.link_server else []
    keyboard_src = "system/sys/kernel/drivers/keyboard/kbd.c"
    app_sources = ["system/sys/appserver/libsyllable/util/" + name + ".cpp" for name in ("application", "locale", "resources")] if args.application_session else []
    win_prefix = "system/sys/appserver/libsyllable/gui/"
    win_sources = [win_prefix + n for n in ("menu.cpp", "scrollbar.cpp", "stdbitmaps.cpp", "desktop.cpp", "stdbitmaps.h", "pixmaps/submenu.hex")] if args.window_client else []
    font_src = win_prefix + "font.cpp"
    label_sources = [win_prefix + "stringview.cpp"] if args.label_session else []
    if args.filebrowser_frontier:
        from syllable_filebrowser import PREFIX as fb_prefix, LIB, PROVIDERS, compile_frontier
        label_sources.extend([fb_prefix, *(LIB+p for p in PROVIDERS)])
        if png:
            from syllable_png import SOURCES
            label_sources.extend(SOURCES.values())
    raw = subprocess.check_output(["git", "-C", str(REPO), "ls-tree", "-rz", REV, "system/sys/include", PREFIX, client_bitmap, *entry_support, *app_sources, *win_sources, *label_sources, font_src, keyboard_src])
    objects = {}
    for entry in raw.split(b"\0"):
        if entry:
            metadata, path = entry.split(b"\t", 1)
            mode, kind, digest = metadata.split()
            if mode == b"100644" and kind == b"blob":
                objects[path.decode()] = digest.decode()
    OUT.mkdir(parents=True, exist_ok=True)
    sources = []

    def original(name, target):
        if name not in objects:
            raise RuntimeError("unlisted original server input: " + name)
        cached = ROOT / "third_party/syllable" / name
        data = cached.read_bytes() if cached.exists() else subprocess.check_output(["git", "-C", str(REPO), "show", f"{REV}:{name}"])
        helpers.verify_header(data, objects[name], name)
        data = data.replace(b"\r\n", b"\n")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        sources.append({"path": name, "upstreamGitBlob": objects[name], "normalizedSha256": hashlib.sha256(data).hexdigest()})
        return data

    makefile = original(PREFIX + "Makefile", OUT / "original.Makefile")
    units = inventory(makefile)
    for name in objects:
        if name.startswith(PREFIX) and name.endswith(".h") and "/" not in name[len(PREFIX):]:
            original(name, OUT / name[len(PREFIX):])
    session_patches = {}
    def session_patch(name, prefix="session"):
        path = ROOT / f"ports/syllable/server-patches/{prefix}-{name}.patch"
        subprocess.run(["git", "apply", "--directory=" + OUT.relative_to(ROOT).as_posix(), str(path)], cwd=ROOT, check=True)
        session_patches[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    if args.native_session:
        session_patch("input-header")
        if args.peer_session:
            session_patch("application-header", "peer")
        if args.type_session:
            session_patch("header", "type")
        if args.window_session:
            session_patch("app-header", "win")
            if png: session_patch("bitmap-header","png")
            session_patch("header", "win")
        driver = original(keyboard_src, OUT / "upstream-kbd.c")
        license_end = driver.index(b"*/") + 2
        tables = [driver[:license_end]]
        for key in (b"g_anRawKeyTab", b"g_anExtRawKeyTab"):
            start = driver.index(b"static const uint8 " + key + b"[]")
            tables.append(driver[start:driver.index(b"\n};", start) + 3])
        (OUT / "caribe_key_tables.inc").write_bytes(b"\n".join(tables) + b"\n")
    for path in sorted((ROOT / "third_party/syllable/system/sys/include").rglob("*")):
        if path.is_file():
            name = path.relative_to(ROOT / "third_party/syllable").as_posix()
            helpers.verify_header(path.read_bytes(), objects.get(name), name)
            sources.append({"path": name, "upstreamGitBlob": objects[name], "normalizedSha256": hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()})
    for path in sorted((OUT / "include").rglob("*")):
        if path.is_file():
            alias = path.relative_to(OUT / "include").as_posix()
            name = "system/sys/include/" + ("atheos/sysinfo.h" if alias == "syllable/sysinfo.h" else alias)
            helpers.verify_header(path.read_bytes(), objects.get(name), name)

    workspace = ROOT.parent.parent
    env = os.environ.copy()
    env["CARIBE_MUSL_SYSROOT"] = str(ROOT / "build/musl-heap-rv32-sysroot")
    env["TEMP"] = env["TMP"] = env["TMPDIR"] = str(workspace / "tmp")
    env["PATH"] = os.pathsep.join([str(workspace / "msys64/ucrt64/bin"), str(workspace / "msys64/usr/bin"), env.get("PATH", "")])
    flags=gui_flags(OUT,args.widget_session,args.label_session,png)
    def compile_unit(command):
        for attempt in range(16):
            result = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            missing = re.search(rb"fatal error: ([A-Za-z0-9_./-]+): No such file or directory", result.stdout)
            if not missing:
                break
            alias = missing[1].decode()
            name = "system/sys/include/" + ("atheos/sysinfo.h" if alias == "syllable/sysinfo.h" else alias)
            private = PREFIX + missing[1].decode()
            if private in objects:
                original(private, OUT / missing[1].decode())
            elif name in objects:
                original(name, OUT / "include" / missing[1].decode())
            else:
                break
        return result

    filebrowser_status=None
    rows = []
    if png:
        bitmap_pristine=original(PREFIX+"bitmap.cpp",OUT/"bitmap.cpp")
        session_patch("bitmap-lifetime","png")
    for unit in units:
        source = OUT / (unit + ".cpp")
        data = bitmap_pristine if png and unit=="bitmap" else original(PREFIX + unit + ".cpp", source)
        if args.label_session and unit=="toplayer":
            session_patch("cursor","label")
        patch = None
        if args.native_raster and unit == "ddriver":
            patch = ROOT / "ports/syllable/server-patches/ddriver-raster-rv32.patch"
        if args.check_display and unit == "desktop":
            patch = ROOT / "ports/syllable/server-patches/desktop-display-rv32.patch"
        if args.link_server and unit == "server":
            patch = ROOT / "ports/syllable/server-patches/server-entry-rv32.patch"
        if patch:
            subprocess.run(["git", "apply", "--directory=" + OUT.relative_to(ROOT).as_posix(), str(patch)], cwd=ROOT, check=True)
        if args.native_session and unit in ("server", "keyboard", "input", "sfont"):
            session_patch(unit)
            if unit == "server":
                session_patch("lifecycle")
                session_patch("title-fonts")
                session_patch("policy")
        if args.peer_session and unit in ("server", "sapplication"):
            session_patch("server" if unit == "server" else "application", "peer")
        if args.type_session and unit in ("server", "sapplication"):
            session_patch("server" if unit == "server" else "dispatch", "type")
        if args.window_session and unit in ("server", "sapplication", "swindow"):
            session_patch({"server":"open", "sapplication":"app", "swindow":"construction"}[unit], "win")
            if png and unit=="sapplication": session_patch("bitmap-server","png")
        target = OUT / (unit + ".o")
        command = [str(workspace / "msys64/usr/bin/bash.exe"), "scripts/riscv32-musl-cxx.sh", *flags, "-c", str(source), "-o", str(target)]
        if args.link_server and unit == "server":
            command.append("-Iinclude")
        result = compile_unit(command)
        log = OUT / (unit + "-compile.txt")
        log.write_bytes(result.stdout)
        errors = [line for line in result.stdout.decode(errors="replace").splitlines() if "error:" in line.lower()][:5]
        row = {"unit": unit, "exitCode": result.returncode, "sourceSha256": hashlib.sha256(source.read_bytes()).hexdigest(),
               "firstCompilerErrors": errors, "command": command, "compilerLogSha256": hashlib.sha256(result.stdout).hexdigest()}
        if patch:
            row.update(upstreamSha256=hashlib.sha256(data).hexdigest(), patchSha256=hashlib.sha256(patch.read_bytes()).hexdigest())
        if result.returncode == 0:
            elf = target.read_bytes()
            if elf[:7] != b"\x7fELF\x01\x01\x01" or elf[18:20] != b"\xf3\x00" or int.from_bytes(elf[36:40], "little") & 6:
                raise RuntimeError("server object is not RV32 ELF/soft-float")
            symbols = subprocess.check_output([str(workspace / "msys64/ucrt64/bin/riscv64-unknown-elf-nm.exe"), "-C", "-u", str(target)])
            (OUT / (unit + "-unresolved.txt")).write_bytes(symbols)
            row.update(objectSha256=hashlib.sha256(elf).hexdigest(), unresolvedSha256=hashlib.sha256(symbols).hexdigest())
        rows.append(row)
        print(unit, "COMPILED" if result.returncode == 0 else "UNPORTED", *errors, sep="\n  ", flush=True)
    complete = all(row["exitCode"] == 0 for row in rows)
    record = {"result": "COMPILED_NOT_LINKED" if complete else "INCOMPLETE", "upstreamRevision": REV, "inventory": units,
              "auditorSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "platformHeaders": [{"path": "ports/syllable/server-native/atheos/kernel.h",
                                   "sha256": hashlib.sha256((ROOT / "ports/syllable/server-native/atheos/kernel.h").read_bytes()).hexdigest()}],
              "sources": sources, "units": rows, "sourcesModified": False, "linked": False, "runtimeVerified": False,
              "displayBackendPorted": False, "appServerRunning": False,
              "scope": "Complete original AppServer compilation frontier, including unported VESA; not an executable server",
              "licenseReviewRequired": ["server.cpp historical mixed LGPL grant/GPL boilerplate; original notices retained"]}
    if args.native_raster:
        header = ROOT / "ports/syllable/server-native/caribe_raster.h"
        record["sourcesModified"] = True
        record["platformHeaders"].append({"path": header.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(header.read_bytes()).hexdigest()})
        record["licenseReviewRequired"].append("ddriver.cpp: original Kurt Skauen, Arno Klenke and SDL notices retained; not BSD")
        if args.check_display and all(r["exitCode"] == 0 for r in rows if r["unit"] not in ("server", "vesadrv")):
            original(client_bitmap, OUT / "client-bitmap.cpp")
            if png: session_patch("bitmap-area","png")
            driver_dir = ROOT / "ports/syllable/server-native"
            local = [driver_dir / "caribe_display.cpp", driver_dir / "dbprintf.cpp", ROOT / "userland/syllable_display_probe.cpp"]
            cxx_cmd = [str(workspace / "msys64/usr/bin/bash.exe"), "scripts/riscv32-musl-cxx.sh", *flags, "-Iinclude"]
            inputs = [OUT / (u + ".o") for u in ("ddriver", "ddline", "bitmap", "sprite", "ddmemory")]
            with (OUT / "display-link.txt").open("wb") as log:
                for src in [OUT / "client-bitmap.cpp", *local]:
                    obj = OUT / (src.stem + ".o")
                    result = compile_unit([*cxx_cmd, "-c", str(src), "-o", str(obj)])
                    log.write(result.stdout)
                    result.check_returncode()
                    inputs.append(obj)
                probe = OUT / "syllable-display-probe.elf"
                link = [*cxx_cmd, *map(str, inputs), "-Wl,--gc-sections", "-Wl,--start-group",
                        "build/libcaribe-syllable-locker.a", "build/libcaribe-syllable-native.a",
                        "-Lbuild/cxx-rv32-sysroot/usr/lib/rv32imac/ilp32", "-lstdc++", "-Wl,--end-group", "-o", str(probe)]
                subprocess.run(link, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            nm = str(workspace / "msys64/ucrt64/bin/riscv64-unknown-elf-nm.exe")
            desktop_imports = (OUT / "desktop-unresolved.txt").read_text()
            if "caribe_open_screen(" not in desktop_imports or "VesaDriver" in desktop_imports:
                raise RuntimeError("desktop does not select the native framebuffer")
            syms = subprocess.check_output([nm, "-C", str(probe)], text=True)
            for name in ("caribe_open_screen(", "DisplayDriver::FillRect(", "DisplayDriver::DrawLine(", "DisplayDriver::BltBitmap(",
                         "SrvBitmap::SrvBitmap(", "clone_area", "create_area", "get_area_info"):
                if name not in syms:
                    raise RuntimeError("missing native display provider: " + name)
            if subprocess.check_output([nm, "-u", str(probe)]).strip():
                raise RuntimeError("unresolved display probe symbol")
            record["displayBackendPorted"] = True
            record["displayProbe"] = {"sha256": hashlib.sha256(probe.read_bytes()).hexdigest(),
                                      "sources": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in [*local, driver_dir / "caribe_display.h"]},
                                      "command": link}
            if args.link_server and not any(r["exitCode"] for r in rows if r["unit"] != "vesadrv"):
                original("system/sys/include/util/shortcutkey.h", OUT / "include/util/shortcutkey.h")
                for name in entry_support:
                    source = OUT / Path(name).name
                    original(name, source)
                    cmd = [*cxx_cmd, "-iquote", str(OUT / "include/util"), "-c", str(source), "-o", str(source.with_suffix(".o"))]
                    built = compile_unit(cmd)
                    (OUT / (source.stem + "-compile.txt")).write_bytes(built.stdout)
                    built.check_returncode()
                extra = []
                if args.native_session:
                    extra.append(OUT / "caribe_input.o")
                    guard=OUT/"caribe_gui_threads.o"
                    built=compile_unit([*cxx_cmd, "-c", str(driver_dir/"caribe_gui_threads.cpp"), "-o", str(guard)])
                    (OUT/"native-heap-compile.txt").write_bytes(built.stdout)
                    built.check_returncode()
                    extra.append(guard)
                    result = compile_unit([*cxx_cmd, "-c", str(driver_dir / "caribe_input.cpp"), "-o", str(extra[0])])
                    (OUT / "native-input-compile.txt").write_bytes(result.stdout)
                    result.check_returncode()
                peer_objects = []
                if args.peer_session:
                    prepared = (("variant", "message", "c642719188f35482291799f5b597dc3cb91f3f6f4d085d5ba9e2985d71e56a64"),
                                ("messenger", "messenger", "b63b58276b4ef6189847eb9554820e37cf6bcf2d090a7369ff1cb13aec0c022d"))
                    for package, unit, digest in prepared:
                        src = ROOT / f"build/syllable-{package}/{unit}.cpp"
                        if hashlib.sha256(src.read_bytes()).hexdigest() != digest:
                            raise RuntimeError("unverified prepared library source: " + unit)
                        shutil.copyfile(src, OUT / src.name)
                        session_patch(unit, "peer")
                    if args.window_session:
                        session_patch("message", "win")
                        obj = OUT / "caribe_window_service.o"
                        built = compile_unit([*cxx_cmd, "-c", str(driver_dir / "caribe_window_service.cpp"), "-o", str(obj)])
                        (OUT / "window-service-compile.txt").write_bytes(built.stdout)
                        built.check_returncode()
                        extra.append(obj)
                    for src in (driver_dir / "caribe_peer.cpp", OUT / "messenger.cpp", OUT / "message.cpp"):
                        obj = OUT / ("peer-" + src.stem + ".o")
                        built = compile_unit([*cxx_cmd, "-c", str(src), "-o", str(obj)])
                        (OUT / (obj.stem + "-compile.txt")).write_bytes(built.stdout)
                        built.check_returncode()
                        peer_objects.append(obj)
                record["entryLink"] = link_server(OUT, units, cxx_cmd, env, nm, [*extra, *peer_objects])
                record["linked"] = record["entryLink"]["exitCode"] == 0
                if record["linked"] and args.native_session:
                    query = OUT / ("syllable-peer-probe.elf" if args.peer_session else "syllable-session-probe.elf")
                    command = record["entryLink"]["command"]
                    linklibs = command[command.index("-Wl,--gc-sections"):-2]
                    query_src = "userland/syllable_peer_query.cpp" if args.peer_session else "userland/syllable_server_query.cpp"
                    client_libs = [*map(str, peer_objects), str(OUT / "dbprintf.o"), str(guard),
                           "build/native-cxx-context/eh_globals.o", "build/native-cxx-context/eh_alloc.o",
                           "build/syllable_cxx_context.o", "build/syllable_heap_runtime.o", *linklibs]
                    cmd = [*cxx_cmd, query_src, *client_libs, "-o", str(query)]
                    with (OUT / "query-link.txt").open("wb") as log:
                        subprocess.run(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
                    if args.application_session:
                        for name in app_sources:
                            original(name, OUT / Path(name).name)
                        platform = ROOT / "ports/syllable/patches/client-application-platform-rv32.patch"
                        subprocess.run(["git", "apply", "--directory=" + OUT.relative_to(ROOT).as_posix(), str(platform)], cwd=ROOT, check=True)
                        for patch in ("client", "qualifiers", "locale"):
                            session_patch(patch, "app")
                        if args.filebrowser_frontier:
                            session_patch("resource","filebrowser")
                        app_objects = []
                        for src in [*(OUT / Path(name).name for name in app_sources), driver_dir / "caribe_locale.cpp"]:
                            obj = src.with_suffix(".o").name
                            built = compile_unit([*cxx_cmd, "-c", str(src), "-o", str(OUT / obj)])
                            (OUT / (src.stem + "-compile.txt")).write_bytes(built.stdout)
                            built.check_returncode()
                            app_objects.append(str(OUT / obj))
                        app = OUT / "syllable-app-probe.elf"
                        client = ROOT / "build/syllable-client-native/view.o"
                        app_cmd = [*cxx_cmd, "userland/syllable_application_probe.cpp", *app_objects, str(client),
                                   str(OUT / "shortcutkey.o"), *client_libs, "-o", str(app)]
                        with (OUT / "application-link.txt").open("wb") as log:
                            subprocess.run(app_cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
                        symbols = subprocess.check_output([nm, "-C", str(app)], text=True)
                        for sym in ("os::Application::Run()", "os::Application::Application(char const*)",
                                    "os::Locale::Locale()", "os::Looper::_Loop()", "os::__set_default_color("):
                            if " T " + sym not in symbols:
                                raise RuntimeError("missing authentic application client symbol: " + sym)
                        if subprocess.check_output([nm, "-u", str(app)]).strip():
                            raise RuntimeError("unresolved application client ELF")
                        record["applicationClient"] = {"elfSha256": hashlib.sha256(app.read_bytes()).hexdigest(),
                                                       "inputs": [s for s in sources if s["path"] in app_sources],
                                                       "platformPatchSha256": hashlib.sha256(platform.read_bytes()).hexdigest(),
                                                       "objects": {Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in [*app_objects, client]}}
                        (OUT / "locale.fixture").write_bytes(locale_fixture())
                        if args.window_client:
                            win_objs = link_window_client(OUT, win_sources, app_objects, cxx_cmd, client_libs, original, compile_unit, sources, env, nm)
                        if args.type_session:
                            original(font_src, OUT / "font.cpp")
                            base = ROOT / "ports/syllable/patches/client-font-platform-rv32.patch"
                            subprocess.run(["git", "apply", "--directory=" + OUT.relative_to(ROOT).as_posix(), str(base)], cwd=ROOT, check=True)
                            session_patch("font", "type")
                            obj = OUT / "type-font.o"
                            built = compile_unit([*cxx_cmd, "-c", str(OUT / "font.cpp"), "-o", str(obj)])
                            (OUT / "type-font-compile.txt").write_bytes(built.stdout)
                            built.check_returncode()
                            win_objs = [obj if p.name == "font.o" else p for p in win_objs]
                            exe = OUT / "syllable-type-probe.elf"
                            src = ROOT / "userland/syllable_type_probe.cpp"
                            with (OUT / "type-link.txt").open("wb") as log:
                                subprocess.run([*cxx_cmd, str(src), *app_objects, *map(str, win_objs), *client_libs,
                                                "-o", str(exe)], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
                            symbols = subprocess.check_output([nm, "-C", str(exe)], text=True)
                            required = ("os::View::View(", "os::Font::GetStringWidths(", "os::Application::Application(")
                            if any(" T " + s not in symbols for s in required) or subprocess.check_output([nm, "-u", str(exe)]).strip():
                                raise RuntimeError("incomplete View/Font runtime probe")
                            record["typeClient"] = {"elfSha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
                                "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(), "symbolsChecked": required,
                                "fontSource": next(s for s in sources if s["path"] == font_src),
                                "fontBasePatchSha256": hashlib.sha256(base.read_bytes()).hexdigest()}
                            if args.window_session:
                                exe = OUT / "syllable-window-probe.elf"
                                src = ROOT / "userland/syllable_window_probe.cpp"
                                with (OUT / "window-probe-link.txt").open("wb") as log:
                                    subprocess.run([*cxx_cmd, str(src), *app_objects, *map(str, win_objs), *client_libs,
                                                    "-o", str(exe)], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
                                if subprocess.check_output([nm, "-u", str(exe)]).strip():
                                    raise RuntimeError("unresolved window probe")
                                record["windowClient"] = {"elfSha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
                                    "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
                                    "serviceSha256": hashlib.sha256((driver_dir / "caribe_window_service.cpp").read_bytes()).hexdigest()}
                            if args.widget_session:
                                replaced = {}
                                prepared = {"looper": ("looper-runtime","9efeccd3f7f7398e790d6cb2faacb957ecdfa62c629d71f7b9ccc95bd36a4a50"),
                                    "view": ("client-native","e53ba686b8bb88aafed98fec2b5e740ebbb61428f086bcca3d98377f31d25a8b"),
                                    "window": ("client-native","d3efb866a4e4254eca22ce90c494c5b9404e2a78ad79be6c193d4c39974f17b3")}
                                for unit in ("application", *prepared):
                                    src = OUT / (unit + ".cpp")
                                    if unit in prepared:
                                        package, digest = prepared[unit]
                                        base = ROOT / f"build/syllable-{package}" / src.name
                                        if hashlib.sha256(base.read_bytes()).hexdigest() != digest:
                                            raise RuntimeError("unverified widget client input: " + unit)
                                        shutil.copyfile(base, src)
                                    session_patch(unit,"widget")
                                    if png and unit=="application": session_patch("bitmap-client","png")
                                    if unit=="window" and args.label_session:
                                        session_patch("align","label")
                                    obj = OUT / ("widget-" + unit + ".o")
                                    headers = ["-include", "build/syllable-looper-runtime/include/util/looper.h"] if unit=="looper" else []
                                    built = compile_unit([*cxx_cmd, *headers, "-c", str(src), "-o", str(obj)])
                                    obj.with_suffix(".log").write_bytes(built.stdout)
                                    built.check_returncode()
                                    replaced[unit] = str(obj)
                                src = ROOT / "userland/syllable_widget_probe.cpp"
                                exe = OUT / "syllable-widget-probe.elf"
                                gui_objects = [*(replaced.get(Path(p).stem,str(p)) for p in [*app_objects,*win_objs]),
                                               replaced["looper"]]
                                widget_libs = [*gui_objects,*client_libs]
                                with (OUT / "widget-link.txt").open("wb") as log:
                                    subprocess.run([*cxx_cmd,str(src),*widget_libs,"-o",str(exe)],
                                                   cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
                                syms = subprocess.check_output([nm,"-C",str(exe)], text=True)
                                required = ("os::Window::Show(bool)", "os::Window::DispatchMessage(", "os::View::_Attached(", "os::Looper::_Loop()")
                                if any(" T " + s not in syms for s in required) or subprocess.check_output([nm,"-u",str(exe)]).strip():
                                    raise RuntimeError("incomplete widget client")
                                record["widgetClient"] = {"elfSha256":hashlib.sha256(exe.read_bytes()).hexdigest(),
                                    "sourceSha256":hashlib.sha256(src.read_bytes()).hexdigest(), "symbolsChecked":required}
                                if args.label_session:
                                    record["about"] = link_about(OUT,label_sources[0],original,compile_unit,cxx_cmd,
                                        widget_libs,env,nm)
                                    if args.filebrowser_frontier:
                                        filebrowser_status=compile_frontier(OUT/"filebrowser",original,objects,REV,cxx_cmd,
                                            compile_unit,nm,[OUT/"stringview.o",*gui_objects],client_libs,env,ROOT,png=png)
                record["result"] = "NATIVE_LINKED_NOT_RUN" if record["linked"] else "NATIVE_LINK_FAILED"
                entry = next(r for r in rows if r["unit"] == "server")
                summary = {"upstreamRevision": REV, "result": record["result"], "runtimeVerified": False,
                           "appServerRunning": False, "compiledOriginalUnits": [r["unit"] for r in rows if not r["exitCode"]],
                           "unportedOriginalUnits": [r["unit"] for r in rows if r["exitCode"]],
                           "entry": {k: entry[k] for k in ("upstreamSha256", "sourceSha256", "patchSha256", "objectSha256")},
                           "guiSupport": [s for s in sources if s["path"] in entry_support],
                           "link": {k: v for k, v in record["entryLink"].items() if k != "command"}}
                if args.native_session:
                    summary["sessionPatches"] = session_patches
                    if args.type_session:
                        summary["typeClient"] = record["typeClient"]
                    if args.window_session:
                        summary["windowClient"] = record["windowClient"]
                    if args.widget_session:
                        summary["widgetClient"] = record["widgetClient"]
                    if args.label_session:
                        summary["about"] = record["about"]
                    if args.application_session:
                        summary["applicationClient"] = record["applicationClient"]
                    summary["keyboardSource"] = next(s for s in sources if s["path"] == keyboard_src)
                (OUT / "entry-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
                print("Native AppServer executable link:", record["result"], flush=True)
        elif not args.check_display and all(next(row for row in rows if row["unit"] == unit)["exitCode"] == 0 for unit in ("ddriver", "ddline")):
            probe = OUT / "syllable-raster-probe.elf"
            command = [str(workspace / "msys64/usr/bin/bash.exe"), "scripts/riscv32-musl-cxx.sh",
                       *flags, "-Iinclude", "userland/syllable_raster_probe.cpp", str(OUT / "ddriver.o"),
                       str(OUT / "ddline.o"), "-Wl,--gc-sections", "-Lbuild/cxx-rv32-sysroot/usr/lib/rv32imac/ilp32",
                       "-lstdc++", "-o", str(probe)]
            with (OUT / "probe-link.txt").open("wb") as log:
                subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            nm = str(workspace / "msys64/ucrt64/bin/riscv64-unknown-elf-nm.exe")
            symbols = subprocess.check_output([nm, "-C", str(probe)], text=True)
            for name in ("DisplayDriver::ClipLine(", "caribe_raster::move_rows(", "caribe_raster::fill16("):
                if " T " + name not in symbols:
                    raise RuntimeError("missing server raster provider: " + name)
            if subprocess.check_output([nm, "-u", str(probe)]).strip():
                raise RuntimeError("unresolved raster probe symbol")
            record["probe"] = {"sha256": hashlib.sha256(probe.read_bytes()).hexdigest(), "command": command,
                               "scope": "linked scalar raster test executable; not the server executable"}
    (OUT / "audit.json").write_text(json.dumps(record, indent=2) + "\n")
    if args.filebrowser_frontier:
        if filebrowser_status is None: return 1
        if resources_only:
            proof=json.loads((OUT/"filebrowser/frontier.json").read_text())
            if png and any(proof.get("png",{}).get(key)!=hashlib.sha256((OUT/"filebrowser"/name).read_bytes()).hexdigest()
                           for key,name in (("elfSha256","png-session.elf"),("galleryElfSha256","gallery-session.elf"))):
                return 1
            return 0 if "resources" in proof and proof["resources"]["imageSha256"]==hashlib.sha256(
                (OUT/"filebrowser/resource-session.elf").read_bytes()).hexdigest() else 1
        return filebrowser_status
    if args.retain_evidence:
        evidence = ROOT / "docs/evidence" / ("syllable-server-raster-20261128" if args.native_raster else "syllable-server-frontier-20261025")
        evidence.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OUT / "audit.json", evidence / "audit.json")
        for row in rows:
            for suffix in ("-compile.txt", "-unresolved.txt"):
                path = OUT / (row["unit"] + suffix)
                if path.exists() and (suffix == "-compile.txt" or row["exitCode"] == 0):
                    shutil.copyfile(path, evidence / path.name)
    if args.link_server:
        return 0 if record["linked"] else 1
    if args.check_display:
        return 0 if "displayProbe" in record else 1
    if args.check_raster:
        failed = {row["unit"] for row in rows if row["exitCode"]}
        return 0 if "probe" in record and failed <= {"vesadrv", "server"} else 1
    return 0 if complete else 1


if __name__ == "__main__":
    sys.exit(main())
