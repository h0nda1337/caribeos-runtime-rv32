#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Actual QEMU graphics/input gates. Owns and terminates only its child QEMU."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import struct
import time
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent.parent
IMACSU_CPU = "rv32,f=false,d=false,h=false,zfa=false"
RUN_RESULT_PATH = None

class PreviewClosed(Exception):
    """The user closed the live emulator, not a passed automated gate."""

def qmp_capture_path(case, label):
    if Path(label).name != label or not re.fullmatch(r"[A-Za-z0-9_-]+", label):
        raise ValueError("unsafe QMP capture label")
    return ROOT / "build" / f"qmp-{hashlib.sha256(case.encode()).hexdigest()[:12]}-{label}.ppm"

def guest_failure(text):
    markers = ("fatal user signal", "[native-ipc] FAIL", "[native-area] FAIL",
               "[native-cxx] FAIL", "[syllable-string] FAIL", "[syllable-message] FAIL",
               "[native-sync] FAIL", "[native-thread] FAIL", "[native-futex] FAIL", "[native-tcb] FAIL", "[native-locker] FAIL", "[syllable-thread] FAIL", "[syllable-queue] FAIL", "[native-heap] FAIL", "[syllable-looper] FAIL", "[syllable-messenger] FAIL", "[syllable-variant] FAIL", "[freetype] FAIL")
    return ("panic" in text.lower() or "unexpected trap" in text.lower()
            or any(marker in text for marker in markers)
            or bool(re.search(r"\[smp-gate-[a-f]\][^\r\n]* FAIL", text))
            or any(int(value) != 0 for value in re.findall(
                r"(?m)^SYLLABLE_(?:LOOPER|MESSENGER|VARIANT)_STATUS=([0-9]+)\r?$", text)))

def validate_server_pointer(before, after):
    # The original software cursor is initially at (0,0). QMP and the device
    # each use integer coordinate conversion: (360,270) becomes (359,269).
    bounds = before.getbbox()
    if (before.size != (800, 600) or not bounds or bounds[:2] != (0, 0) or
            not (4 <= bounds[2] <= 32 and 8 <= bounds[3] <= 32)):
        raise RuntimeError("unexpected initial AppServer cursor")
    expected = Image.new("RGB", before.size)
    expected.paste(before.crop(bounds), (359, 269))
    if after.size != before.size or after.tobytes() != expected.tobytes():
        raise RuntimeError("cursor was not translated exactly or stale pixels remain")


def validate_server_window(before, opened, closed, accent=(235,190,72)):
    if before.size != (800,600) or opened.size != before.size or closed.size != before.size or closed.tobytes() != before.tobytes():
        raise RuntimeError("closing SrvWindow did not restore the screen")
    client = Image.new("RGB",(240,128),(30,125,144))
    client.paste(accent,(24,28,94,68))
    if opened.crop((144,128,384,256)).tobytes() != client.tobytes():
        raise RuntimeError("wrong SrvWindow client origin, extent or rendered damage")
    if len(opened.crop((144,100,384,128)).getcolors(240*28)) < 5:
        raise RuntimeError("missing native decorated title")
    masked = opened.copy()
    masked.paste(before.crop((130,90,398,270)),(130,90))
    if masked.tobytes() != before.tobytes():
        raise RuntimeError("window changed unrelated pixels")


def validate_about(before, version, cpu, version_again, closed):
    frames = (before,version,cpu,version_again,closed)
    if any(im.size!=(800,600) for im in frames) or closed.tobytes()!=before.tobytes():
        raise RuntimeError("About did not restore the full scanout")
    rect=(144,128,492,290)
    clients=[im.crop(rect) for im in frames[1:4]]
    if clients[0].tobytes()!=clients[2].tobytes():
        raise RuntimeError("SetString did not restore the original glyphs")
    regs=((0,55,(24,87,101)),(55,93,(233,238,240)),(93,162,(248,250,247)))
    widths=[]
    for screen,client in zip(frames[1:4],clients):
        exterior=screen.copy()
        exterior.paste(before.crop((136,97,502,298)),(136,97))
        if exterior.tobytes()!=before.tobytes() or len(screen.crop((144,105,492,128)).getcolors(10000))<5:
            raise RuntimeError("invalid exterior or undecorated About window")
        line_widths=[]
        for y,end,bg in regs:
            label=client.crop((0,y,348,end))
            ink=ImageChops.difference(label,Image.new("RGB",label.size,bg)).getbbox()
            if not ink or not (abs(ink[0]+ink[2]-348)<=8 and 8<=ink[3]-ink[1]<=45 and
                               ink[1]>0 and ink[3]<end-y and len(label.getcolors(label.width*label.height))>=6):
                raise RuntimeError(f"missing centered antialiased StringView glyphs in row {y}: {ink}")
            line_widths.append(ink[2]-ink[0])
        widths.append(line_widths)
    if clients[0].crop((0,0,348,93)).tobytes()!=clients[1].crop((0,0,348,93)).tobytes() or not (
        55<=widths[1][2]<widths[0][2]-40 and widths[0][2]<346):
        raise RuntimeError("invalidated label retained old ink or changed sibling labels")
    # Reviewed guest glyphs for the pinned Bitstream Vera and uname version.
    hashes=[hashlib.sha256(im.tobytes()).hexdigest() for im in clients[:2]]
    if hashes!=["e26325a1ff090ccadfd4dc20c3f150aecb783ea776e6bb816102fd5a85070593",
                "a9e49f38623a63da06587f7dd70fc72a2e439b01bcf6ef0c6540fedb32d4ce9f"]:
        raise RuntimeError("About label glyphs differ from the reviewed version or CPU rendering")
    return widths


def scanout_fnv(image):
    value = 2166136261
    data = image.convert("RGB").tobytes()
    for offset in range(0, len(data), 3):
        red, green, blue = data[offset:offset + 3]
        value = ((value ^ ((red << 16) | (green << 8) | blue)) * 16777619) & 0xffffffff
    return value


def kernel_boot_args(args):
    flags = ["smp-start", "smp-gate-f"] if args.smp == 2 else []
    if args.display_disk or any(getattr(args, p, None) for p in ("session_disk", "peer_disk", "app_disk", "type_disk", "window_disk", "widget_disk", "label_disk")):
        # This controller executable links the allocator-channel musl sysroot.
        flags += ["native-threads", "native-futex", "native-heap"]
    else:
        if args.native_threads and not args.native_threads_disabled:
            flags.append("native-threads")
        if args.native_futex and not args.native_futex_disabled:
            flags.append("native-futex")
        if args.native_heap:
            flags.append("native-heap")
    return " ".join([*flags, "process-gate-11"])


def validate_display_tile(image):
    if image.size != (800, 600):
        raise RuntimeError("wrong native display geometry")
    pixels = image.convert("RGB").load()
    for y in range(80, 128):
        for x in range(90, 154):
            source_y = y-1 if 98 <= x <= 133 and 83 <= y <= 86 else y
            expected = (238, 179, 62) if source_y == 84 else (23, 64, 91)
            if pixels[x, y] != expected:
                raise RuntimeError(f"native display mismatch at ({x},{y}): {pixels[x,y]} != {expected}")


def validate_raster_tile(image):
    if image.size != (800, 600):
        raise RuntimeError("wrong raster scanout geometry")
    pixels = image.convert("RGB").load()
    for y in range(48):
        for x in range(64):
            sx, sy = (x-7, y-9) if 7 <= x < 55 and 9 <= y < 41 else (x, y)
            if pixels[20+x, 30+y] != (3*sx+1, 5*sy+2, sx ^ sy):
                raise RuntimeError(f"raster scanout mismatch at tile ({x},{y})")


def validate_futex_log(text, gate, disabled=False):
    """Check every selected guest marker before retaining any gate logs."""
    selected = ["off"] if disabled else list("ABCD"[:ord(gate)-ord("A")+1])
    checked = {}
    for letter in selected:
        marker = "[native-futex] disabled profile" if letter == "off" else f"[native-futex-gate-{letter}]"
        lines = [line for line in text.splitlines() if marker in line]
        if not lines or not all("PASS" in line for line in lines):
            raise RuntimeError(f"missing actual private futex gate {letter}")
        checked[f"gate-native-futex-{letter}.txt"] = "\n".join(lines)+"\n"
    banner = ("disabled profile worker futex=ENOTSUP; conservative raw-thread syscall boundary PASS" if disabled else
              f"gates A-{gate} PASS; private futex scheduler waits, not pthread or threaded libc")
    if banner not in text or guest_failure(text):
        raise RuntimeError("incomplete or failed private futex profile")
    if not disabled and gate >= "B" and "rounds=10000 actual waiters woken=10000 acknowledgements=10000 zero lost events PASS" not in text:
        raise RuntimeError("missing actual 10000 futex wakes")
    if not disabled and gate >= "C" and "sixteen simultaneous waiters; zero/one/fifteen bounded wakes and separate address key PASS" not in text:
        raise RuntimeError("missing bounded simultaneous futex wakes")
    if not disabled and gate >= "D" and "blocked cancellations=64 owner-exit cycles=8; same-VA distinct-pmap isolation; zero waiter leaks PASS" not in text:
        raise RuntimeError("missing futex cancellation/owner cleanup")
    count = 1 if disabled else (1 if gate >= "B" else 0)+(16 if gate >= "C" else 0)+(72 if gate >= "D" else 0)
    if f"created=reaped={count} live=0 all slots retired PASS" not in text:
        raise RuntimeError("missing futex final reaper resources")
    return checked


def validate_tcb_log(text, gate):
    checked = {}
    for letter in "ABC"[:ord(gate)-ord("A")+1]:
        lines = [line for line in text.splitlines() if f"[native-tcb-gate-{letter}]" in line]
        if not lines or not all("PASS" in line for line in lines):
            raise RuntimeError(f"missing actual musl TCB gate {letter}")
        checked[f"gate-native-tcb-{letter}.txt"] = "\n".join(lines)+"\n"
    if (guest_failure(text) or
            f"gates A-{gate} PASS; musl TCB/native ELF TLS only, not pthread lifecycle or threaded libc" not in text):
        raise RuntimeError("incomplete or failed TCB profile")
    if "genuine musl __copy_tls TCB/DTV=16; native PT_TLS initialized/zero image; main pthread_self/errno PASS" not in text:
        raise RuntimeError("missing genuine musl TCB/TLS image proof")
    if gate >= "B" and "workers=16 checks=160000; private pthread_self/errno/native TLS; futex resumes=16 cpu=0 PASS" not in text:
        raise RuntimeError("missing independent TCB worker stress")
    if gate >= "C" and "reuse cycles=64 cancellation requests=16; fresh TLS/errno; main unchanged; zero waiter leaks PASS" not in text:
        raise RuntimeError("missing TCB reuse/cancellation proof")
    count = 96 if gate >= "C" else 16 if gate >= "B" else 0
    if f"created=reaped={count} live=0 all slots retired PASS" not in text:
        raise RuntimeError("missing TCB final reaper resources")
    return checked


def validate_locker_log(text, gate):
    checked = {}
    for letter in "ABC"[:ord(gate)-ord("A")+1]:
        lines = [line for line in text.splitlines() if f"[native-locker-gate-{letter}]" in line]
        if not lines or not all("PASS" in line for line in lines):
            raise RuntimeError(f"missing actual Syllable Locker gate {letter}")
        checked[f"gate-native-locker-{letter}.txt"] = "\n".join(lines)+"\n"
    if (guest_failure(text) or
            f"gates A-{gate} PASS; genuine Syllable Locker with native XNU threads, not Looper/AppServer or pthread lifecycle" not in text):
        raise RuntimeError("incomplete or failed Locker profile")
    if "genuine os::Locker owner/recursion; RV32A old-value/CAS/exchange contract PASS" not in text:
        raise RuntimeError("missing original Locker and RV32A proof")
    if gate >= "B" and not re.search(
            r"\[native-locker-gate-B\] workers=16 rounds=160000 recursive acquisitions=320000 overlaps=0 cpu=0 scheduler-waits=[1-9][0-9]* PASS", text):
        raise RuntimeError("missing actual contention/recursive Locker stress")
    if gate >= "C" and "immediate timeout EAGAIN cycles=64; genuine errno isolation; owner preserved; generic reaping PASS" not in text:
        raise RuntimeError("missing Locker immediate timeout/reuse proof")
    count = 80 if gate >= "C" else 16 if gate >= "B" else 0
    if f"[native-locker] created=reaped={count} live=0 semaphores=0 all slots retired PASS" not in text:
        raise RuntimeError("missing Locker final reaper resources")
    return checked


def validate_syllable_thread_log(text, gate):
    checked = {}
    for letter in "ABC"[:ord(gate)-ord("A")+1]:
        lines = [line for line in text.splitlines() if f"[syllable-thread-gate-{letter}]" in line]
        if not lines or not all("PASS" in line for line in lines):
            raise RuntimeError(f"missing actual Syllable Thread gate {letter}")
        checked[f"gate-syllable-thread-{letter}.txt"] = "\n".join(lines)+"\n"
    if (guest_failure(text) or
            f"gates A-{gate} PASS; genuine Syllable Thread/native clock, not Looper/AppServer or threaded libc" not in text):
        raise RuntimeError("incomplete or failed Syllable Thread profile")
    if "original os::Thread and C lifecycle; suspended/resume/join status=0x12345678; 64-bit native clock; unsupported errors PASS" not in text:
        raise RuntimeError("missing genuine Thread lifecycle/clock proof")
    if gate >= "B":
        match = re.search(r"\[syllable-thread-gate-B\] workers=16 rounds=160000 recursive acquisitions=320000 overlaps=0 cpu=0 sleeps=640 timer-waits=([0-9]+) scheduler-waits=([0-9]+) PASS", text)
        if not match or int(match[1]) < 640 or int(match[2]) == 0:
            raise RuntimeError("missing actual Thread contention/timer waits")
    if gate >= "C":
        match = re.search(r"\[syllable-thread-gate-C\] finite timeout cycles=64 elapsed>=2000us native-timeouts=([0-9]+); sleep cancellation cycles=64; original Initialize/Terminate and generic reaping PASS", text)
        if not match or int(match[1]) < 64:
            raise RuntimeError("missing actual Thread finite timeout/cancel proof")
    count = 146 if gate >= "C" else 18 if gate >= "B" else 2
    cancelled = 64 if gate >= "C" else 0
    if f"[syllable-thread] created=reaped={count} cancelled={cancelled} live=0 semaphores=0 pool released PASS" not in text:
        raise RuntimeError("missing Thread final resource/reaper proof")
    return checked


def validate_queue_log(text, gate):
    checked = {}
    for letter in "ABC"[:ord(gate)-ord("A")+1]:
        lines = [line for line in text.splitlines() if f"[syllable-queue-gate-{letter}]" in line]
        if not lines or not all("PASS" in line for line in lines):
            raise RuntimeError(f"missing actual MessageQueue gate {letter}")
        checked[f"gate-syllable-queue-{letter}.txt"] = "\n".join(lines)+"\n"
    if guest_failure(text) or f"gates A-{gate} PASS; genuine MessageQueue/native worker ports, not Looper/AppServer or threaded libc" not in text:
        raise RuntimeError("incomplete or failed MessageQueue profile")
    if "original MessageQueue FIFO/search/remove/destructor; tail reuse cycles=100; native IPC guards PASS" not in text:
        raise RuntimeError("missing original Queue tail/lifecycle proof")
    if gate >= "B" and "workers=16 original Queue/typed Message cycles=160000 overlaps=0 cpu=0 independent TCBs; controller-only allocation PASS" not in text:
        raise RuntimeError("missing actual Queue worker stress")
    if gate >= "C":
        match = re.search(r"native worker ping-pong=10000 max-payload=8192; finite timeouts=64 elapsed>=2000us; stale waiters=16 cancelled readers/writers=64; waits=wakeups=([0-9]+) resources restored PASS", text)
        if not match or int(match[1]) < 81:
            raise RuntimeError("missing actual worker port waits/generation/cancellation proof")
    count = 161 if gate >= "C" else 16 if gate >= "B" else 0
    cancelled = 64 if gate >= "C" else 0
    if f"[syllable-queue] created=reaped={count} cancelled={cancelled} live=0 ports/messages/semaphores restored pool released PASS" not in text:
        raise RuntimeError("missing MessageQueue final resources/reaping")
    return checked


def validate_heap_log(text, gate, disabled=False):
    if disabled:
        marker = "[native-heap] disabled profile VM=ENOTSUP allocator activation denied; default musl and worker boundary unchanged PASS"
        if marker not in text or guest_failure(text):
            raise RuntimeError("failed default-off native heap profile")
        return {"gate-native-heap-off.txt": marker+"\n"}
    checked = {}
    for letter in "ABC"[:ord(gate)-ord("A")+1]:
        lines = [line for line in text.splitlines() if f"[native-heap-gate-{letter}]" in line]
        if not lines or not all("PASS" in line for line in lines):
            raise RuntimeError(f"missing actual heap gate {letter}")
        checked[f"gate-native-heap-{letter}.txt"] = "\n".join(lines)+"\n"
    if guest_failure(text) or f"gates A-{gate} PASS; genuine musl allocator and worker Message, not pthread/GNU exceptions or Looper/AppServer" not in text:
        raise RuntimeError("incomplete or failed native heap profile")
    if "genuine musl VM; anonymous RW only; execute/file/PROT_NONE/mremap unsupported; stacks/TCB protected; Linux worker VM/FD denied PASS" not in text:
        raise RuntimeError("missing native heap VM boundary")
    if gate >= "B" and "workers=16 calloc/realloc/aligned/free cycles=160000 genuine worker Message decode/Queue cycles=10000 independent TCBs cpu=0 PASS" not in text:
        raise RuntimeError("missing genuine worker allocator and Message stress")
    if gate >= "B":
        stress = re.findall(r"^\[native-heap\] stress elapsed-ms=([0-9]+) worker-scopes=([0-9]+)\r?$", text, re.M)
        if len(stress) != 1 or int(stress[0][1]) < 5 * 160000:
            raise RuntimeError("missing or incomplete worker allocator scopes")
        elapsed, scopes = stress[0]
        checked["gate-native-heap-B.txt"] += f"elapsed-ms={elapsed} worker-scopes={scopes}\n"
    if gate >= "C" and "genuine worker ReadPort typed messages=10000; actual allocator futex cancellations=64 unreturned results freed=64; critical faults=8 owner exits=8 whole-process cleanup PASS" not in text:
        raise RuntimeError("missing actual ReadPort/deferred cancellation/owner cleanup")
    count = 163 if gate >= "C" else 18 if gate >= "B" else 2
    cancel, faults, aborted = (72,8,16) if gate >= "C" else (0,0,0)
    if f"[native-heap] created=reaped={count} cancelled={cancel} expected-faults={faults} aborted-scopes={aborted} active=0 waiters=0 pool released PASS" not in text:
        raise RuntimeError("missing exact heap reaping/fault/scope resources")
    return checked


def validate_looper_log(text,gate):
    markers = {
      "A": "GNU native ELF exception TLS workers=16 throws=160000 unwind-destructors=160000 static-init=1 independent contexts cpu=0 PASS",
      "B": "original loops=16 targeted typed messages=160000 Handler dispatch and graceful native reaping; non-owned handlers detached PASS",
      "C": "live original timers=64 wake<250000us; malformed=64 node-unsupported=64; common/local discards=64/64; pending timer removal=64 recursive termination=64 filters deleted=128 PASS"}
    checked={}
    for letter in "ABC"[:ord(gate)-ord("A")+1]:
        marker=f"[syllable-looper-gate-{letter}] {markers[letter]}"
        if marker not in text: raise RuntimeError("missing original Looper gate: "+letter)
        checked[f"gate-syllable-looper-{letter}.txt"]=marker+"\n"
    count=16 if gate=="A" else 32 if gate=="B" else 96
    if (guest_failure(text) or
        f"[syllable-looper] created=reaped={count} faults=0 cancelled=0 active-scopes=0 waiters=0 PASS" not in text or
        f"[syllable-looper] gates A-{gate} PASS; original event loop, not complete AppServer/Desktop" not in text):
        raise RuntimeError("failed or incomplete original Looper profile")
    return checked


def validate_messenger_log(text, gate):
    markers = {
        "A": "original Messenger sync=10000 async Handler replies=10000 reply-to-reply=64; loops=5 created=reaped=5 faults=0 cpu=0 PASS",
        "B": "ports exhausted=32 no request posted; send/reply deadlines=2 preserved errno; failed late reply retry state retained; ports=0 messages=0 PASS",
        "C": "independent fork/exec original Looper service; remote typed request/reply=10000 private reply receive ownership; child exit(0) ports=0 messages=0 PASS"}
    checked = {}
    for letter in "ABC"[:ord(gate)-ord("A")+1]:
        marker = f"[syllable-messenger-gate-{letter}] {markers[letter]}"
        if marker not in text:
            raise RuntimeError("missing original Messenger gate: " + letter)
        checked[f"gate-syllable-messenger-{letter}.txt"] = marker + "\n"
    if guest_failure(text) or f"[syllable-messenger] gates A-{gate} PASS; original toolkit transport, not complete AppServer/Desktop" not in text:
        raise RuntimeError("failed or incomplete original Messenger profile")
    return checked


def validate_variant_log(text, gate):
    markers = {
        "A": "original class ABI=16 vectors=19 offsets=4 exact-roundtrips=76 canonical wire; deep-copy self/alias and int64 conversions PASS",
        "B": "guard-page truncations=253 deterministic fuzz=4096 shared depth=16; pointer wire denied; allocation failures=5 prior Variant/Message retained PASS",
        "C": "workers=16 typed Variant/Message cycles=160000 cpu=0 created=reaped=16 faults=0 active-scopes=0 waiters=0; cross-exec replies=10000 PASS"}
    checked = {}
    for letter in "ABC"[:ord(gate)-ord("A")+1]:
        marker = f"[syllable-variant-gate-{letter}] {markers[letter]}"
        if marker not in text:
            raise RuntimeError("missing original Variant gate: " + letter)
        checked[f"gate-syllable-variant-{letter}.txt"] = marker + "\n"
    if gate == "C" and "[syllable-variant-cross] independent fork/exec original Looper/Messenger typed request/reply=10000 value families=19 child exit(0) PASS" not in text:
        raise RuntimeError("missing actual original Variant independent-exec transport")
    if guest_failure(text) or f"[syllable-variant] gates A-{gate} PASS; original GUI typed values, not complete Application/AppServer/Desktop" not in text:
        raise RuntimeError("failed or incomplete original Variant profile")
    return checked


def verify_looper_elf(path):
    verify_font_elf(path)
    data=path.read_bytes(); offset=struct.unpack_from("<I",data,28)[0]; size,count=struct.unpack_from("<HH",data,42)
    tls=[struct.unpack_from("<8I",data,offset+i*size) for i in range(count) if struct.unpack_from("<I",data,offset+i*size)[0]==7]
    if len(tls)!=1 or (tls[0][4],tls[0][5],tls[0][7])!=(0,8,4):
        raise RuntimeError("Looper must contain the actual eight-byte native GNU exception TLS image")


def verify_tcb_elf(path):
    verify_font_elf(path)
    data = path.read_bytes()
    offset = struct.unpack_from("<I", data, 28)[0]
    size, count = struct.unpack_from("<HH", data, 42)
    headers = [struct.unpack_from("<8I", data, offset+i*size) for i in range(count)]
    tls = [h for h in headers if h[0] == 7]
    if len(tls) != 1:
        raise RuntimeError("TCB probe requires exactly one native PT_TLS module")
    _, image, _, _, filesz, memsz, _, align = tls[0]
    if (filesz != 4 or memsz <= filesz or memsz > 4096 or align != 16 or image+filesz > len(data)
            or data[image:image+4] != struct.pack("<I", 0x13579bdf)):
        raise RuntimeError("TCB probe native initialized/zero TLS image differs")


def verify_font_elf(path):
    data = path.read_bytes()
    if (len(data) < 52 or data[:7] != b"\x7fELF\x01\x01\x01"
            or struct.unpack_from("<HH", data, 16) != (2, 243)
            or struct.unpack_from("<I", data, 36)[0] & 6):
        raise RuntimeError("FreeType probe must be static RV32 ELF/soft-float")
    offset = struct.unpack_from("<I", data, 28)[0]
    size, count = struct.unpack_from("<HH", data, 42)
    if not count or size != 32 or offset + size * count > len(data):
        raise RuntimeError("invalid FreeType ELF program headers")
    if any(struct.unpack_from("<I", data, offset + i * size)[0] in (2, 3) for i in range(count)):
        raise RuntimeError("FreeType probe cannot depend on a dynamic loader")


def build_hashes(native_cxx=False, syllable_string=False, syllable_message=False, native_sync=False, freetype=False, native_threads=False):
    files = {
        "xnu": WORKSPACE / "xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-full-stage0.elf",
        "cbx": ROOT / "build/caribe_rv32.elf",
        "initrd": ROOT / ("build/initrd-threads.img" if native_threads else
                          "build/initrd-fonts.img" if freetype else
                          "build/initrd-sync.img" if native_sync else
                          "build/initrd-message.img" if syllable_message else
                          "build/initrd-syllable.img" if syllable_string else
                          "build/initrd-cxx.img" if native_cxx else "build/initrd.img"),
        "syllableComponent": ROOT / "build/syllable-component.elf",
        "syllableLibrary": ROOT / "build/libcaribe-syllable-decorator.a",
        "sessionManager": ROOT / "build/caribe-session.elf",
        "privateVmProbe": ROOT / "build/private-vm-probe.elf",
    }
    return {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}

def verify_abi():
    kernel = WORKSPACE / "xnu-2050.48.11/osfmk/riscv32/graphics.h"
    user = ROOT / "include/uapi/caribe_graphics.h"
    def declarations(path):
        return path.read_text().split("#ifndef CARIBE_GRAPHICS_ABI_H", 1)[1].split("#endif", 1)[0]
    if declarations(kernel) != declarations(user):
        raise RuntimeError("kernel/userspace graphics ABI headers differ")

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

class Qmp:
    def __init__(self, port):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.file = self.socket.makefile("rwb")
        greeting = json.loads(self.file.readline())
        if "QMP" not in greeting:
            raise RuntimeError("not a QMP endpoint")
        self.sequence = 0
        self.call("qmp_capabilities")
    def call(self, command, **args):
        self.sequence += 1
        request = {"execute": command, "id": self.sequence}
        if args:
            request["arguments"] = args
        self.file.write(json.dumps(request).encode() + b"\n")
        self.file.flush()
        while True:
            response = json.loads(self.file.readline())
            if response.get("id") != self.sequence:
                continue
            if "error" in response:
                raise RuntimeError(response["error"])
            return response["return"]
    def close(self):
        self.file.close()
        self.socket.close()

def main():
    global RUN_RESULT_PATH
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smp", type=int, choices=(1, 2), default=1)
    parser.add_argument("--bios", default="default")
    parser.add_argument("--cpu", default="", help="Optional QEMU CPU configuration")
    parser.add_argument("--native-ipc", action="store_true", help="Run native Syllable port gates before graphics")
    parser.add_argument("--native-areas", action="store_true", help="Run real shared-area gates and native IPC before graphics")
    parser.add_argument("--native-cxx", action="store_true", help="Run GNU C++/musl gates plus native areas and IPC")
    parser.add_argument("--syllable-string", action="store_true", help="Run genuine Syllable String plus C++/IPC/area gates")
    parser.add_argument("--syllable-message", action="store_true", help="Run genuine bounded Message data core plus String/C++/IPC/area gates")
    parser.add_argument("--native-sync", action="store_true", help="Run native XNU counting semaphore gates progressively")
    parser.add_argument("--sync-gate", choices=tuple("ABCDE"), default="E", help="Last semaphore gate to run")
    parser.add_argument("--freetype", action="store_true", help="Run genuine FreeType RV32-musl font gates")
    parser.add_argument("--font-gate", choices=tuple("ABCD"), default="D", help="Last font gate to run")
    parser.add_argument("--native-threads", action="store_true", help="Run genuine shared-task raw RV32 thread gates, not pthread/GNU TLS")
    parser.add_argument("--thread-gate", choices=tuple("ABCD"), default="D")
    parser.add_argument("--native-threads-disabled", action="store_true", help="Verify default-off raw-thread creation rejects without boot opt-in")
    parser.add_argument("--native-futex", action="store_true", help="Run private futex scheduler gates, not pthread")
    parser.add_argument("--native-futex-disabled", action="store_true")
    parser.add_argument("--futex-gate", choices=tuple("ABCD"), default="D")
    parser.add_argument("--futex-timeout", type=float, default=240, help="Bounded diagnostic wait for the futex guest command")
    parser.add_argument("--native-tcb", action="store_true", help="Real musl TCB/errno/native ELF TLS dependency gates, not pthread lifecycle")
    parser.add_argument("--tcb-gate", choices=tuple("ABC"), default="C")
    parser.add_argument("--native-locker", action="store_true", help="Original Syllable Locker with native XNU threads; not Looper/AppServer")
    parser.add_argument("--locker-gate", choices=tuple("ABC"), default="C")
    parser.add_argument("--syllable-thread", action="store_true", help="Original Syllable Thread lifecycle and native clock, not complete threaded libc")
    parser.add_argument("--syllable-thread-gate", choices=tuple("ABC"), default="C")
    parser.add_argument("--syllable-queue", action="store_true", help="Original MessageQueue and native worker IPC, not Looper/AppServer")
    parser.add_argument("--queue-gate", choices=tuple("ABC"), default="C")
    parser.add_argument("--native-heap", action="store_true", help="Genuine musl allocator/worker Message, not full threaded libc or AppServer")
    parser.add_argument("--native-heap-disabled", action="store_true")
    parser.add_argument("--heap-gate", choices=tuple("ABC"), default="C")
    parser.add_argument("--syllable-looper", action="store_true", help="Execute original Looper and native GNU exception context, not AppServer/Desktop")
    parser.add_argument("--looper-gate", choices=tuple("ABC"), default="C")
    parser.add_argument("--syllable-messenger", action="store_true", help="Original Messenger request/reply transport, not complete AppServer/Desktop")
    parser.add_argument("--messenger-gate", choices=tuple("ABC"), default="C")
    parser.add_argument("--syllable-variant", action="store_true", help="Original typed GUI values and bounded Message/Variant transport, not complete AppServer/Desktop")
    parser.add_argument("--variant-gate", choices=tuple("ABC"), default="C")
    disks = parser.add_mutually_exclusive_group()
    disks.add_argument("--raster-disk", type=Path, help="Isolated HFS image with the scalar raster probe")
    disks.add_argument("--display-disk", type=Path, help="Isolated HFS image with the native DisplayDriver probe")
    disks.add_argument("--session-disk", type=Path, help="Private HFS image with the linked original AppServer and client query")
    disks.add_argument("--peer-disk", type=Path, help="Private HFS with authenticated SrvApplication registration and matching kernel")
    disks.add_argument("--app-disk", type=Path, help="Private HFS with original Application and its native Looper client")
    disks.add_argument("--type-disk", type=Path, help="Private HFS with the original View and native font service")
    disks.add_argument("--window-disk", type=Path, help="Private HFS with original SrvWindow and cross-process painting")
    disks.add_argument("--widget-disk", type=Path, help="Private HFS with original Window looper and child callbacks")
    disks.add_argument("--label-disk", type=Path, help="Private HFS with the original StringView and native About app")
    parser.add_argument("--self-image-kernel", action="store_true", help="Separate label regression with the resource-capable XNU build")
    parser.add_argument("--visible", action="store_true")
    parser.add_argument("--live", action="store_true", help="Open the real QEMU session; close its window to stop")
    parser.add_argument("--live-seconds", type=float, default=0,
                        help="Optional positive live-preview duration; zero waits for window close")
    args = parser.parse_args()
    if args.self_image_kernel and (not args.label_disk or args.live):
        parser.error("self-image kernel regression requires the automated private label disk")
    widget_session = args.label_disk or args.widget_disk
    window_session = widget_session or args.window_disk
    type_session = window_session or args.type_disk
    application_session = type_session or args.app_disk
    authenticated = application_session or args.peer_disk
    server_session = authenticated or args.session_disk
    private_disk = server_session or args.display_disk or args.raster_disk
    profile = "app" if args.app_disk else "peer" if args.peer_disk else "session" if args.session_disk else "display" if args.display_disk else "raster"
    if args.type_disk:
        profile = "type"
    if args.window_disk:
        profile = "window"
    if args.widget_disk:
        profile = "widget"
    if args.label_disk:
        profile = "label"
    if private_disk and (private_disk.resolve() == (ROOT / "hfsplus.img").resolve() or
                             any(v is True for k, v in vars(args).items() if k.startswith(("native_", "syllable_"))) or args.freetype):
        parser.error("raster gate requires a private disk and the base graphics profile")
    args.syllable_messenger = args.syllable_messenger or args.syllable_variant
    args.syllable_looper = args.syllable_looper or args.syllable_messenger
    if args.syllable_looper and (args.native_heap_disabled or args.native_threads_disabled or args.native_futex_disabled):
        parser.error("Looper gates require heap, native threads and private futex")
    args.native_heap=args.native_heap or args.syllable_looper
    if args.native_heap and (args.native_heap_disabled or args.native_threads_disabled or args.native_futex_disabled):
        parser.error("heap gates require enabled heap, native threads and private futex")
    if args.native_heap_disabled and (args.native_threads_disabled or args.native_futex_disabled):
        parser.error("heap default-off profile requires native threads and private futex")
    args.syllable_queue = args.syllable_queue or args.native_heap or args.native_heap_disabled
    if args.syllable_queue and (args.native_futex_disabled or args.native_threads_disabled):
        parser.error("MessageQueue gates require enabled native threads and private futex")
    args.syllable_thread = args.syllable_thread or args.syllable_queue
    args.syllable_message = args.syllable_message or args.syllable_queue
    if args.syllable_thread and (args.native_futex_disabled or args.native_threads_disabled):
        parser.error("Syllable Thread gates require enabled native threads and private futex")
    args.native_locker = args.native_locker or args.syllable_thread
    if args.native_locker and (args.native_futex_disabled or args.native_threads_disabled):
        parser.error("Locker gates require enabled native threads and private futex")
    args.native_tcb = args.native_tcb or args.native_locker
    if args.native_tcb and (args.native_futex_disabled or args.native_threads_disabled):
        parser.error("TCB gates require enabled native threads and private futex")
    args.native_futex = args.native_futex or args.native_futex_disabled or args.native_tcb
    if args.native_futex and args.native_threads_disabled:
        parser.error("futex gates require enabled native threads")
    args.native_threads = args.native_threads or args.native_threads_disabled or args.native_futex
    args.syllable_string = args.syllable_string or args.syllable_message
    args.native_cxx = args.native_cxx or args.syllable_string
    args.native_areas = args.native_areas or args.native_cxx or args.native_sync or args.freetype or args.native_threads
    args.native_ipc = args.native_ipc or args.native_areas
    if args.live_seconds < 0 or (args.live_seconds and not args.live):
        parser.error("--live-seconds requires --live and a nonnegative duration")
    name = ("opensbi" if args.bios == "default" else "securesbi") + f"-smp{args.smp}"
    if args.cpu:
        name += "-imacsu" if args.cpu == IMACSU_CPU else "-custom-cpu"
    if private_disk:
        name += "-" + profile
    if args.self_image_kernel:
        name += "-self-image"
    if args.live:
        name += "-live"
    if args.native_sync:
        name += f"-native-sync-{args.sync_gate.lower()}"
    if args.native_threads:
        name += "-native-threads-disabled" if args.native_threads_disabled else f"-native-threads-{args.thread_gate.lower()}"
    if args.native_futex:
        name += "-futex-disabled" if args.native_futex_disabled else f"-futex-{args.futex_gate.lower()}"
    if args.native_tcb:
        name += f"-tcb-{args.tcb_gate.lower()}"
    if args.native_locker:
        name += f"-locker-{args.locker_gate.lower()}"
    if args.syllable_thread:
        name += f"-threadapi-{args.syllable_thread_gate.lower()}"
    if args.syllable_queue:
        name += f"-queue-{args.queue_gate.lower()}"
    if args.native_heap or args.native_heap_disabled:
        name += "-heap-disabled" if args.native_heap_disabled else f"-heap-{args.heap_gate.lower()}"
    if args.freetype:
        name += f"-freetype-{args.font_gate.lower()}"
    if args.syllable_looper:
        name += f"-looper-{args.looper_gate.lower()}"
    if args.syllable_messenger:
        name += f"-messenger-{args.messenger_gate.lower()}"
    if args.syllable_variant:
        name += f"-variant-{args.variant_gate.lower()}"
    if args.syllable_message:
        name += "-syllable-message"
    elif args.syllable_string:
        name += "-syllable-string"
    elif args.native_cxx:
        name += "-native-cxx"
    elif args.native_areas:
        name += "-native-areas"
    elif args.native_ipc:
        name += "-native-ipc"
    out = ROOT / "build/graphics-tests" / name
    out.mkdir(parents=True, exist_ok=True)
    result_path = out / "result.json"
    RUN_RESULT_PATH = result_path
    result_path.write_text(json.dumps({"result": "RUNNING", "smp": args.smp,
                          "bios": args.bios, "live": args.live}, indent=2) + "\n")
    verify_abi()
    artifacts = build_hashes(args.native_cxx, args.syllable_string, args.syllable_message, args.native_sync, args.freetype, args.native_threads)
    if private_disk:
        probe = ROOT / f"build/syllable-server-{profile}/syllable-{profile}-probe.elf"
        if args.label_disk:
            probe=probe.with_name("syllable-about.elf")
            widget_probe=probe.with_name("syllable-widget-probe.elf")
            verify_font_elf(widget_probe)
            artifacts["widgetProbe"]=hashlib.sha256(widget_probe.read_bytes()).hexdigest()
        verify_font_elf(probe)
        artifacts[profile+"Probe"] = hashlib.sha256(probe.read_bytes()).hexdigest()
        if widget_session:
            client = probe.parent / "syllable-window-probe.elf"
            verify_font_elf(client)
            artifacts["windowProbe"] = hashlib.sha256(client.read_bytes()).hexdigest()
        if window_session:
            type_client = probe.parent / "syllable-type-probe.elf"
            verify_font_elf(type_client)
            artifacts["typeProbe"] = hashlib.sha256(type_client.read_bytes()).hexdigest()
        if type_session:
            app_client = probe.parent / "syllable-app-probe.elf"
            verify_font_elf(app_client)
            artifacts["appProbe"] = hashlib.sha256(app_client.read_bytes()).hexdigest()
        if application_session:
            peer_client = probe.parent / "syllable-peer-probe.elf"
            verify_font_elf(peer_client)
            artifacts["peerProbe"] = hashlib.sha256(peer_client.read_bytes()).hexdigest()
        if authenticated:
            kernel = WORKSPACE / "xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-ipc-peer.elf"
            if args.self_image_kernel: kernel=kernel.with_name("xnu-caribeos-rv32-self-image.elf")
            artifacts["xnu"] = hashlib.sha256(kernel.read_bytes()).hexdigest()
        if server_session:
            server = probe.parent / "appserver.elf"
            verify_font_elf(server)
            artifacts["appServer"] = hashlib.sha256(server.read_bytes()).hexdigest()
        artifacts["initrd"] = hashlib.sha256((ROOT / f"build/initrd-{profile}.img").read_bytes()).hexdigest()
        artifacts[profile+"Disk"] = hashlib.sha256(private_disk.read_bytes()).hexdigest()
        from runpy import run_path
        hfs = run_path(str(ROOT / "scripts/update-hfs-kernel.py"))["HFSPlusImage"](private_disk, read_only=True)
        try:
            hfs.mount()
            for entry, key in (("/kernel.elf", "xnu"), ("/initrd.img", "initrd")):
                rec = hfs.find_file(entry)
                fork = hfs.fork_from(rec["node"], rec["data_off"] + hfs.FILE_DATA_FORK_OFF)
                if hashlib.sha256(hfs.read_fork(fork, 0, fork.size)).hexdigest() != artifacts[key]:
                    raise RuntimeError(f"stale raster HFS file: {entry}")
        finally:
            hfs.close()
    if args.native_futex:
        verify_font_elf(ROOT / "build/native-futex-probe.elf")
        artifacts["initrd"] = hashlib.sha256((ROOT / "build/initrd-futex.img").read_bytes()).hexdigest()
        artifacts["nativeFutexProbe"] = hashlib.sha256((ROOT / "build/native-futex-probe.elf").read_bytes()).hexdigest()
    if args.native_tcb:
        verify_tcb_elf(ROOT / "build/native-tcb-probe.elf")
        for key, filename in (("initrd", "build/initrd-tcb.img"),
                              ("nativeTcbProbe", "build/native-tcb-probe.elf"),
                              ("muslLibrary", "build/musl-rv32-sysroot/usr/lib/libc.a")):
            artifacts[key] = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        symbols = subprocess.check_output(["riscv64-unknown-elf-nm", str(ROOT / "build/native-tcb-probe.elf")], text=True)
        for symbol in ("__copy_tls", "pthread_self", "__errno_location", "caribe_tcb_initialized_address", "caribe_tcb_zero_address"):
            if not re.search(rf"^\w+\s+\w\s+{symbol}$", symbols, re.M):
                raise RuntimeError(f"missing genuine TCB dependency {symbol}")
        if "pthread_create" in symbols or "__emutls" in symbols:
            raise RuntimeError("TCB-only profile must not claim pthread lifecycle or GNU emutls")
    if args.native_locker:
        verify_tcb_elf(ROOT / "build/native-locker-probe.elf")
        for key, filename in (("initrd", "build/initrd-locker.img"),
                              ("nativeLockerProbe", "build/native-locker-probe.elf"),
                              ("syllableLockerLibrary", "build/libcaribe-syllable-locker.a"),
                              ("syllableLockerSources", "build/syllable-locker/sources.json")):
            artifacts[key] = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        symbols = subprocess.check_output(["riscv64-unknown-elf-nm", str(ROOT / "build/native-locker-probe.elf")], text=True)
        for symbol in ("__copy_tls", "pthread_self", "__errno_location", "get_thread_id", "caribe_musl_raw_tcb_prepare"):
            if not re.search(rf"^\w+\s+\w\s+{symbol}$", symbols, re.M):
                raise RuntimeError(f"missing original Locker native dependency {symbol}")
        if "pthread_create" in symbols or "__emutls" in symbols:
            raise RuntimeError("Locker profile must not claim pthread lifecycle or GNU emutls")
    if args.syllable_thread:
        verify_tcb_elf(ROOT / "build/syllable-thread-probe.elf")
        for key, filename in (("initrd", "build/initrd-threadapi.img"),
                              ("syllableThreadProbe", "build/syllable-thread-probe.elf"),
                              ("syllableThreadLibrary", "build/libcaribe-syllable-thread.a"),
                              ("syllableThreadSources", "build/syllable-thread/sources.json")):
            artifacts[key] = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        symbols = subprocess.check_output(["riscv64-unknown-elf-nm", "-C", str(ROOT / "build/syllable-thread-probe.elf")], text=True)
        for symbol in ("os::Thread::_Entry(void*)", "os::Thread::Start()", "os::Thread::WaitFor()", "os::Thread::Terminate()",
                       "__copy_tls", "caribe_syllable_thread_join", "get_system_time", "snooze"):
            if symbol not in symbols:
                raise RuntimeError(f"missing original Thread/native dependency {symbol}")
        if "pthread_create" in symbols or re.search(r"\s[kK]ill$", symbols, re.M):
            raise RuntimeError("Thread lifecycle must use native cancellation, not pthread or process kill")
    if args.syllable_queue:
        verify_tcb_elf(ROOT / "build/syllable-queue-probe.elf")
        for key, filename in (("initrd", "build/initrd-queue.img"),
                              ("syllableQueueProbe", "build/syllable-queue-probe.elf"),
                              ("syllableQueueLibrary", "build/libcaribe-syllable-queue.a"),
                              ("syllableQueueSources", "build/syllable-queue/sources.json")):
            artifacts[key] = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        symbols = subprocess.check_output(["riscv64-unknown-elf-nm", "-C", str(ROOT / "build/syllable-queue-probe.elf")], text=True)
        for symbol in ("os::MessageQueue::AddMessage(os::Message*)", "os::MessageQueue::RemoveMessage(os::Message*)",
                       "os::Message::FindInt32", "os::Thread::_Entry(void*)", "__copy_tls", "get_msg_x", "send_msg_x"):
            if symbol not in symbols:
                raise RuntimeError(f"missing original MessageQueue/native dependency {symbol}")
        if "pthread_create" in symbols or re.search(r"\s[kK]ill$", symbols, re.M):
            raise RuntimeError("Queue workers must use native lifecycle, not pthread or process kill")
    if args.native_heap or args.native_heap_disabled:
        verify_tcb_elf(ROOT / "build/native-heap-probe.elf")
        for key, filename in (("initrd", "build/initrd-heap.img"),
                              ("nativeHeapProbe", "build/native-heap-probe.elf"),
                              ("nativeHeapMusl", "build/musl-heap-rv32-sysroot/usr/lib/libc.a"),
                              ("nativeHeapSources", "build/musl-heap-source/sources.json")):
            artifacts[key] = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        symbols = subprocess.check_output(["riscv64-unknown-elf-nm", "-C", str(ROOT / "build/native-heap-probe.elf")], text=True)
        for symbol in ("__malloc_context", "__malloc_lock", "__lock", "__wrap_malloc", "__wrap_calloc", "__wrap_free",
                       "os::Message::_ReadPort", "os::MessageQueue::AddMessage", "os::Thread::_Entry", "__copy_tls"):
            if symbol not in symbols:
                raise RuntimeError(f"missing genuine heap dependency {symbol}")
        if "pthread_create" in symbols:
            raise RuntimeError("heap profile does not implement pthread lifecycle")
    if args.syllable_looper:
        verify_looper_elf(ROOT/"build/syllable-looper-probe.elf")
        for key,filename in (("initrd","build/initrd-looper.img"),("syllableLooperProbe","build/syllable-looper-probe.elf"),
                             ("syllableLooperLibrary","build/libcaribe-syllable-looper.a"),("syllableLooperSources","build/syllable-looper-runtime/sources.json"),
                             ("gnuNativeContextSources","build/native-cxx-context/sources.json")):
            artifacts[key]=hashlib.sha256((ROOT/filename).read_bytes()).hexdigest()
        symbols=subprocess.check_output(["riscv64-unknown-elf-nm","-C",str(ROOT/"build/syllable-looper-probe.elf")],text=True)
        for symbol in ("os::Looper::_Loop()","os::Looper::_Entry","os::Handler::HandleMessage","__cxa_get_globals","__wrap__Unwind_Find_FDE"):
            if symbol not in symbols: raise RuntimeError("missing genuine Looper/GNU context dependency: "+symbol)
        if "__emutls_v." in symbols: raise RuntimeError("Looper exception globals must not use single-thread emutls")
    if args.syllable_messenger:
        verify_looper_elf(ROOT / "build/syllable-messenger-probe.elf")
        for key, filename in (("initrd", "build/initrd-messenger.img"), ("syllableMessengerProbe", "build/syllable-messenger-probe.elf"),
                              ("syllableMessengerLibrary", "build/libcaribe-syllable-messenger.a"), ("syllableMessengerSources", "build/syllable-messenger/sources.json")):
            artifacts[key] = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        symbols = subprocess.check_output(["riscv64-unknown-elf-nm", "-C", str(ROOT / "build/syllable-messenger-probe.elf")], text=True)
        for symbol in ("os::Messenger::SendMessage", "os::Message::SendReply", "os::Message::ReturnAddress", "os::Looper::_Loop()", "__cxa_get_globals"):
            if symbol not in symbols:
                raise RuntimeError("missing genuine Messenger dependency: " + symbol)
        if any(symbol in symbols for symbol in ("os::Message::AddVariant", "os::Message::FindVariant", "__emutls_v.", "pthread_create")):
            raise RuntimeError("Messenger profile must not claim Variant, emulated TLS or pthread lifecycle")
    if args.syllable_variant:
        verify_looper_elf(ROOT / "build/syllable-variant-probe.elf")
        for key, filename in (("initrd", "build/initrd-variant.img"), ("syllableVariantProbe", "build/syllable-variant-probe.elf"),
                              ("syllableVariantLibrary", "build/libcaribe-syllable-variant.a"), ("syllableVariantSources", "build/syllable-variant/sources.json")):
            artifacts[key] = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        symbols = subprocess.check_output(["riscv64-unknown-elf-nm", "-C", str(ROOT / "build/syllable-variant-probe.elf")], text=True)
        for symbol in ("os::Variant::Unflatten", "os::Variant::Flatten", "os::Message::AddVariant", "os::Message::FindVariant", "__wrap__Znaj", "os::Looper::_Loop()"):
            if symbol not in symbols:
                raise RuntimeError("missing original Variant/toolkit dependency: " + symbol)
        if "__emutls_v." in symbols or "pthread_create" in symbols or "std::ios_base::Init" in symbols:
            raise RuntimeError("Variant profile must not enable unsupported GNU TLS/stdio/thread initialization")
    if args.native_threads:
        verify_font_elf(ROOT / "build/native-thread-probe.elf")
        artifacts["nativeThreadProbe"] = hashlib.sha256((ROOT / "build/native-thread-probe.elf").read_bytes()).hexdigest()
        kernel = WORKSPACE / "xnu-2050.48.11/osfmk/riscv32/native_thread.h"
        user = ROOT / "include/uapi/caribe_thread.h"
        def thread_declarations(path):
            return path.read_text().split("#ifndef CARIBE_NATIVE_THREAD_H", 1)[1].split("#ifdef KERNEL", 1)[0].strip().removesuffix("#endif").strip()
        if thread_declarations(kernel) != thread_declarations(user):
            raise RuntimeError("native raw-thread kernel/userspace ABI mismatch")
    if args.freetype:
        verify_font_elf(ROOT / "build/freetype-probe.elf")
        for name, filename in (("freetypeProbe", "build/freetype-probe.elf"),
                               ("freetypeLibrary", "build/freetype-rv32-sysroot/usr/lib/libfreetype.a"),
                               ("fontSources", "build/font-sources.json")):
            artifacts[name] = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
    if args.native_sync:
        artifacts["nativeSyncProbe"] = hashlib.sha256((ROOT / "build/native-sync-probe.elf").read_bytes()).hexdigest()
        kernel = WORKSPACE / "xnu-2050.48.11/osfmk/riscv32/native_sync.h"
        user = ROOT / "include/uapi/caribe_sync.h"
        def sync_declarations(path):
            return path.read_text().split("#ifndef CARIBE_NATIVE_SYNC_H", 1)[1].split("#ifdef KERNEL", 1)[0].strip().removesuffix("#endif").strip()
        if sync_declarations(kernel) != sync_declarations(user):
            raise RuntimeError("native semaphore kernel/userspace ABI mismatch")
    if args.syllable_message:
        for name, filename in (("syllableMessageProbe", "syllable-message-probe.elf"),
                               ("syllableMessageLibrary", "libcaribe-syllable-message.a"),
                               ("syllableMessageSources", "syllable-message/sources.json")):
            artifacts[name] = hashlib.sha256((ROOT / "build" / filename).read_bytes()).hexdigest()
        definitions = subprocess.check_output(["riscv64-unknown-elf-nm", "-C", "--defined-only",
                          str(ROOT / "build/libcaribe-syllable-message.a")], text=True)
        if any(name in definitions for name in ("Message::SendReply", "Message::ReturnAddress", "Message::AddVariant", "Message::FindVariant")):
            raise RuntimeError("unexpected full Message/Looper profile; native thread gates required")
    if args.syllable_string:
        for name, filename in (("syllableStringProbe", "syllable-string-probe.elf"),
                               ("syllableStringLibrary", "libcaribe-syllable-string.a"),
                               ("syllableStringSources", "syllable-string/sources.json")):
            artifacts[name] = hashlib.sha256((ROOT / "build" / filename).read_bytes()).hexdigest()
    if args.native_cxx:
        for name, path in (("nativeCxxProbe", "build/cxx-runtime-probe.elf"),
                           ("gnuLibstdcxx", "build/cxx-rv32-sysroot/usr/lib/rv32imac/ilp32/libstdc++.a")):
            artifacts[name] = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        elf = (ROOT / "build/cxx-runtime-probe.elf").read_bytes()
        if (elf[:7] != b"\x7fELF\x01\x01\x01" or struct.unpack_from("<HH", elf, 16) != (2, 243)
                or struct.unpack_from("<I", elf, 36)[0] & 6):
            raise RuntimeError("GNU C++ probe is not static RV32 ELF/soft-float")
        phoff = struct.unpack_from("<I", elf, 28)[0]
        phsize, phcount = struct.unpack_from("<HH", elf, 42)
        if phsize != 32 or phoff + phsize * phcount > len(elf):
            raise RuntimeError("invalid GNU C++ ELF program headers")
        segments = [struct.unpack_from("<I", elf, phoff + i * phsize)[0] for i in range(phcount)]
        if 3 in segments:
            raise RuntimeError("GNU C++ probe must be static without an interpreter")
        if 7 not in segments:
            symbols = subprocess.check_output(["riscv64-unknown-elf-nm", "--defined-only",
                                               str(ROOT / "build/cxx-runtime-probe.elf")], text=True)
            if "__emutls_get_address" not in symbols:
                raise RuntimeError("C++ probe has neither native TLS nor the GNU emulated-TLS runtime")
        tls_model = "native ELF TLS" if 7 in segments else "GNU emulated TLS, single-thread model"
        compiler = "riscv64-unknown-elf-g++"
        version = subprocess.check_output([compiler, "-dumpfullversion"], text=True).strip()
        if version != "15.1.0":
            raise RuntimeError(f"GNU C++ source/compiler mismatch: {version}")
        for name, filename in (("gnuCrtBegin", "crtbegin.o"), ("gnuCrtEnd", "crtend.o"),
                               ("gnuLibgccUnwind", "libgcc.a")):
            path = Path(subprocess.check_output([compiler, "-march=rv32imac_zicsr_zifencei", "-mabi=ilp32",
                         f"-print-file-name={filename}"], text=True).strip())
            artifacts[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        config = (ROOT / "build/cxx-rv32-sysroot/usr/include/c++/15.1.0/riscv32-unknown-linux-musl/bits/c++config.h").read_text()
        if re.search(r"^#define\s+_GLIBCXX_HAS_GTHREADS", config, re.MULTILINE):
            raise RuntimeError("unexpected GNU native-thread configuration; rerun native thread gates first")
    if args.native_ipc:
        for name, filename in (("nativeIpcProbe", "native-ipc-probe.elf"),
                               ("nativeIpcLibrary", "libcaribe-syllable-native.a")):
            artifacts[name] = hashlib.sha256((ROOT / "build" / filename).read_bytes()).hexdigest()
    if args.native_ipc or authenticated:
        kernel = WORKSPACE / "xnu-2050.48.11/osfmk/riscv32/native_ipc.h"
        user = ROOT / "include/uapi/caribe_ipc.h"
        def ipc_declarations(path):
            return path.read_text().split("#ifndef CARIBE_NATIVE_IPC_H", 1)[1].split("#ifdef KERNEL", 1)[0].strip().removesuffix("#endif").strip()
        if ipc_declarations(kernel) != ipc_declarations(user):
            raise RuntimeError("native IPC kernel/userspace ABI mismatch")
    if args.native_areas:
        artifacts["nativeAreaProbe"] = hashlib.sha256((ROOT / "build/native-area-probe.elf").read_bytes()).hexdigest()
        kernel = WORKSPACE / "xnu-2050.48.11/osfmk/riscv32/native_area.h"
        user = ROOT / "include/uapi/caribe_area.h"
        def area_declarations(path):
            return path.read_text().split("#ifndef CARIBE_NATIVE_AREA_H", 1)[1].split("#ifdef KERNEL", 1)[0].strip().removesuffix("#endif").strip()
        if area_declarations(kernel) != area_declarations(user):
            raise RuntimeError("native shared-area kernel/userspace ABI mismatch")
    qmp_port, uart_port = free_port(), free_port()
    cmd = ["qemu-system-riscv32", "-M", "virt", "-m", "256", "-smp", str(args.smp),
           "-bios", args.bios, "-kernel", str(ROOT / "build/caribe_rv32.elf"),
           "-drive", f"if=none,file={private_disk or ROOT / 'hfsplus.img'},format=raw,id=vd0",
           "-device", "virtio-blk-device,drive=vd0",
           "-device", "virtio-gpu-device", "-device", "virtio-keyboard-device",
           "-device", "virtio-tablet-device",
           "-display", "sdl" if args.visible or args.live else "none",
           "-monitor", "none", "-qmp", f"tcp:127.0.0.1:{qmp_port},server=on,wait=off",
           "-serial", f"tcp:127.0.0.1:{uart_port},server=on,wait=off",
           "-snapshot", "-no-reboot", "-S",
           "-append", kernel_boot_args(args)]
    if args.cpu:
        cmd += ["-cpu", args.cpu]
    serial = bytearray()
    captures = []
    uart = qmp = None
    with (out / "qemu.txt").open("wb") as error, (out / "serial.txt").open("wb") as log:
        proc = subprocess.Popen(cmd, cwd=ROOT, stdout=error, stderr=error,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        def pump():
            if uart is not None:
                try:
                    data = uart.recv(65536)
                    if data:
                        serial.extend(data); log.write(data); log.flush()
                except (BlockingIOError, socket.timeout):
                    pass
            text = serial.decode(errors="replace")
            if guest_failure(text):
                raise RuntimeError(f"guest regression: {out / 'serial.txt'}")
            if proc.poll() is not None:
                if args.label_disk and args.live and proc.returncode==0:
                    raise PreviewClosed()
                raise RuntimeError(f"QEMU exited: {out / 'qemu.txt'}")
            return text
        def wait(marker, timeout=90, after=0):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if marker in pump()[after:]:
                    return
                time.sleep(0.02)
            raise RuntimeError(f"timeout waiting for {marker}: {out / 'serial.txt'}")
        def settle():
            until = time.monotonic() + 1.0
            while time.monotonic() < until:
                pump(); time.sleep(0.01)
        def wait_line(pattern, after, timeout):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                match = re.search(r"(?m)^" + pattern + r"\r?\n", pump()[after:])
                if match:
                    return match
                time.sleep(0.02)
            raise RuntimeError(f"timeout waiting for UART line {pattern}: {out / 'serial.txt'}")
        def capture(label, minimum_colors=10):
            settle()
            # QEMU's Windows file API still rejects long screendump paths.
            ppm = qmp_capture_path(name, label)
            qmp.call("screendump", filename=str(ppm))
            with Image.open(ppm) as source:
                img = source.convert("RGB")
            if img.size != (800, 600) or len(img.getcolors(480000) or []) < minimum_colors:
                raise RuntimeError(f"blank/incorrect scanout: {ppm}")
            img.save(out / f"{label}.png")
            ppm.unlink()
            captures.append(out / f"{label}.png")
            return img
        def input_events(*events):
            qmp.call("input-send-event", events=list(events))
            settle()
        def axis(axis_name, pixel, maximum):
            return {"type": "abs", "data": {"axis": axis_name, "value": pixel * 32767 // maximum}}
        def button(down):
            return {"type": "btn", "data": {"down": down, "button": "left"}}
        def click_at(x,y,reset=True):
            input_events(axis("x",x,799),axis("y",y,599))
            input_events(button(True))
            input_events(button(False))
            if reset:
                input_events(axis("x",0,799),axis("y",0,599))
        def key(code):
            input_events({"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": code}}},
                         {"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": code}}})
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    uart = socket.create_connection(("127.0.0.1", uart_port), timeout=1)
                    break
                except OSError:
                    if proc.poll() is not None:
                        raise RuntimeError((out / "qemu.txt").read_text())
                    time.sleep(0.1)
            if uart is None:
                raise RuntimeError("UART did not open")
            uart.setblocking(False)
            qmp = Qmp(qmp_port)
            qmp.call("cont")
            wait("bash-5.3$ ")
            if args.label_disk and args.live:
                start=len(serial)
                uart.sendall(b"/bin/appserver & srv=$!\n")
                wait("[AppServer] native request port ",after=start)
                uart.sendall(b"/bin/syllable-about --session; echo ABOUT_STATUS=$?\n")
                wait_line(r"\[syllable-label\] paint=\d+ epoch=0",start,25)
                print("About is open. Click the system detail to switch fields, or use the title-bar close control.",flush=True)
                deadline=time.monotonic()+args.live_seconds if args.live_seconds else None
                while proc.poll() is None and not re.search(r"(?m)^ABOUT_STATUS=\d+\r?$",pump()[start:]):
                    if deadline and time.monotonic()>=deadline:
                        click_at(150,116,False)
                        wait_line(r"ABOUT_STATUS=(\d+)",start,10)
                        break
                    time.sleep(0.08)
                if proc.poll() is not None:
                    result_path.write_text(json.dumps({"result":"PREVIEW_CLOSED_BY_HOST"})+"\n")
                    return
                if wait_line(r"ABOUT_STATUS=(\d+)",start,2)[1]!="0":
                    raise RuntimeError("About preview did not exit normally")
                uart.sendall(b"kill -TERM $srv; wait $srv; echo SERVER_REAP=$?\n")
                wait_line(r"SERVER_REAP=0",start,12)
                result_path.write_text(json.dumps({"result":"PREVIEW_CLOSED","automatedMatrix":False})+"\n")
                return
            if server_session:
                start = len(serial)
                if application_session:
                    uart.sendall(b"/bin/syllable-app-probe absent; echo ABSENT_STATUS=$?\n")
                    absent = wait_line(r"ABSENT_STATUS=(\d+)", start, 15)
                    if absent[1] != "0" or "[syllable-app] absent server: construction rolled back PASS" not in pump()[start:]:
                        raise RuntimeError("Application constructor did not roll back without server")
                uart.sendall(b"/bin/appserver & srv=$!\n")
                wait("[AppServer] native request port ", after=start, timeout=40)
                if "[AppServer] title and tool glyphs ready" not in pump()[start:]:
                    raise RuntimeError("no usable original server title fonts")
                if authenticated:
                    owners = set()
                    server_pid = None
                    for close in ("quit", "abandon"):
                        pos = len(serial)
                        uart.sendall(f"/bin/syllable-peer-probe {close}; echo PEER_STATUS=$?\n".encode())
                        status = wait_line(r"PEER_STATUS=(\d+)", pos, 30)
                        segment = pump()[pos:]
                        found = re.search(r"\[syllable-peer\] client=(\d+) server=(\d+) channel=([1-9]\d*) qualifiers=0 close=" + close + " PASS", segment)
                        if not found or found[1] == found[2] or found[1] in owners or (server_pid and found[2] != server_pid) or status[1] != "0":
                            raise RuntimeError("authenticated app channel failed: " + segment[-1500:])
                        owners.add(found[1])
                        server_pid = found[2]
                        wait_line(r"(?:bash-5\.3\$ )?\[AppServer\] joined app worker owner=" + found[1], pos, 8)
                    if application_session:
                        pos = len(serial)
                        shift = lambda down: {"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": "shift"}}}
                        input_events(shift(True))
                        try:
                            uart.sendall(b"/bin/syllable-app-probe; echo APP_STATUS=$?\n")
                            status = wait_line(r"APP_STATUS=(\d+)", pos, 20)
                            app = re.search(r"\[syllable-app\] client=(\d+) server=(\d+) channel=([1-9]\d*) locale=es shift=1 callbacks=1/1/1 singleton=cleared PASS", pump()[pos:])
                            if status[1] != "0" or not app or app[1] in owners or app[2] != server_pid or app[1] == server_pid:
                                raise RuntimeError("original Application lifecycle failed: " + pump()[pos:][-1200:])
                            wait_line(r"(?:bash-5\.3\$ )?\[AppServer\] joined app worker owner=" + app[1], pos, 8)
                            owners.add(app[1])
                        finally:
                            input_events(shift(False))
                    if type_session:
                        pos = len(serial)
                        uart.sendall(b"/bin/syllable-type-probe; echo TYPE_STATUS=$?\n")
                        status = wait_line(r"TYPE_STATUS=(\d+)", pos, 35)
                        m = re.search(r"\[syllable-type\] client=(\d+) server=(\d+) i=(\d+) W=(\d+) W20=(\d+) accent=(\d+) mono=(\d+) asc=(\d+) asc20=(\d+) rollback=1 stale=1 malformed=1 PASS", pump()[pos:])
                        if status[1] != "0" or not m or m[1] in owners or m[2] != server_pid or m[1] == server_pid:
                            raise RuntimeError("View/Font client failed: " + pump()[pos:][-1800:])
                        i, w, w20, accent, mono, asc, asc20 = map(int, m.groups()[2:])
                        if not (0 < i < w < w20 and accent > 0 and mono > 0 and 0 < asc < asc20):
                            raise RuntimeError("invalid proportional, fixed or resized font metrics")
                        font_metrics = dict(zip(("i","W","W20","accent","mono","asc","asc20"), (i,w,w20,accent,mono,asc,asc20)))
                        wait_line(r"(?:bash-5\.3\$ )?\[AppServer\] joined app worker owner=" + m[1], pos, 8)
                        owners.add(m[1])
                else:
                    uart.sendall(b"/bin/syllable-session-probe; echo SESSION_STATUS=$?\n")
                    wait("\nSESSION_STATUS=0", after=start, timeout=30)
                    if not re.search(r"\[syllable-session\] client=(\d+) server=(\d+) typed settings and registration rejection PASS", pump()[start:]):
                        raise RuntimeError("missing cross-process AppServer reply")
                before = capture("00-server-cursor", minimum_colors=2)
                if window_session:
                    for abandon in (False, True):
                        pos = len(serial)
                        arg = " abandon" if abandon else ""
                        uart.sendall(f"/bin/syllable-window-probe{arg}; echo WINDOW_STATUS=$?\n".encode())
                        ready = wait_line(r"(?:\[syllable-window\] client=(\d+) server=(\d+) channel=([1-9]\d*) layer=(\d+) paint=1 malformed=1 ready|WINDOW_STATUS=(\d+))", pos, 20)
                        if ready[5] is not None:
                            raise RuntimeError("window client exited before painting: " + pump()[pos:][-1600:])
                        if ready[2] != server_pid or ready[1] in owners or ready[1] == server_pid:
                            raise RuntimeError("wrong SrvWindow owner")
                        if not abandon:
                            opened = capture("02-native-window", minimum_colors=5)
                            uart.sendall(b"close\n")
                            wait_line(r"\[syllable-window\] close acknowledged; channel revoked PASS", pos, 8)
                        status = wait_line(r"WINDOW_STATUS=(\d+)",pos,10)
                        if status[1] != "0":
                            raise RuntimeError("SrvWindow client exited unsuccessfully")
                        wait_line(r"(?:bash-5\.3\$ )?\[AppServer\] joined app worker owner="+ready[1],pos,8)
                        owners.add(ready[1])
                        closed = capture("04-window-abandoned" if abandon else "03-window-closed", minimum_colors=2)
                        validate_server_window(before,opened,closed)
                if widget_session:
                    pos = len(serial)
                    uart.sendall(b"/bin/syllable-widget-probe; echo WIDGET_STATUS=$?\n")
                    ready = wait_line(r"(?:\[syllable-widget\] client=(\d+) server=(\d+) worker=(\d+) paint=(\d+) rollback=1 ready|WIDGET_STATUS=(\d+))",pos,25)
                    if (ready[5] or ready[2]!=server_pid or ready[1]==server_pid or ready[1] in owners or
                        ready[3]!=ready[4] or ready[3] in (ready[1],server_pid,"0")):
                        raise RuntimeError("invalid Window paint dispatch: "+pump()[pos:][-1000:])
                    painted = capture("05-widget-paint", minimum_colors=5)
                    input_events(axis("x",192,799),axis("y",170,599))
                    input_events(button(True))
                    input_events(button(False))
                    wait_line(r"\[syllable-widget\] click="+ready[3]+r"\b",pos,8)
                    input_events(axis("x",0,799),axis("y",0,599))
                    clicked = capture("06-widget-click", minimum_colors=5)
                    uart.sendall(b"close\n")
                    status = wait_line(r"WIDGET_STATUS=(\d+)",pos,15)
                    segment = pump()[pos:]
                    if (status[1]!="0" or "detached=1 joined=1 events=revoked PASS" not in segment or
                        "render not acknowledged" in segment or "Window::_Cleanup() failed" in segment):
                        raise RuntimeError("window worker did not retire: "+pump()[pos:][-1000:])
                    wait_line(r"(?:bash-5\.3\$ )?\[AppServer\] joined app worker owner="+ready[1],pos,8)
                    owners.add(ready[1])
                    closed = capture("07-widget-closed", minimum_colors=2)
                    validate_server_window(before,painted,closed)
                    validate_server_window(before,clicked,closed,(92,219,161))
                    widget_callbacks = {"client":int(ready[1]),"paintThread":int(ready[3]),"clickThread":int(ready[3]),
                                        "detached":1,"eventsRevoked":True}
                if args.label_disk:
                    pos=len(serial)
                    uart.sendall(b"/bin/syllable-about --verify; echo LABEL_STATUS=$?\n")
                    about=wait_line(r"(?:\[syllable-label\] client=(\d+) server=(\d+) worker=(\d+) machine=riscv32|LABEL_STATUS=(\d+))",pos,25)
                    if about[4] or about[2]!=server_pid or about[1] in owners|{server_pid} or about[3] in (about[1],server_pid,"0"):
                        raise RuntimeError("About failed to start: "+pump()[pos:][-1200:])
                    labels=[]
                    for epoch,name in enumerate(("08-about-version","09-about-cpu","10-about-restored")):
                        if epoch:
                            click_at(300,251)
                        wait_line(r"\[syllable-label\] paint="+about[3]+" epoch="+str(epoch),pos,15)
                        labels.append(capture(name,minimum_colors=10))
                    click_at(150,116,False)
                    status=wait_line(r"LABEL_STATUS=(\d+)",pos,15)
                    segment=pump()[pos:]
                    if (status[1]!="0" or "decoration-close=1 detached=1 joined=1 PASS" not in segment or
                        "render not acknowledged" in segment or "Window::_Cleanup() failed" in segment):
                        raise RuntimeError("About did not retire cleanly: "+segment[-1200:])
                    wait_line(r"(?:bash-5\.3\$ )?\[AppServer\] joined app worker owner="+about[1],pos,8)
                    owners.add(about[1])
                    input_events(axis("x",0,799),axis("y",0,599))
                    closed=capture("11-about-closed",minimum_colors=2)
                    widths=validate_about(before,*labels,closed)
                    about_ui={"client":int(about[1]),"worker":int(about[3]),"epochs":[0,1,2],
                              "inkWidths":widths,"machine":"riscv32","decorationClose":True}
                input_events(axis("x", 360, 799), axis("y", 270, 599))
                after = capture("01-server-pointer", minimum_colors=2)
                validate_server_pointer(before, after)
                keyboard_start = len(serial)
                chord = ("ctrl", "alt", "backspace")
                input_events(*[{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": k}}}
                               for down, keys in ((True, chord), (False, reversed(chord))) for k in keys])
                wait("Load configuration", after=keyboard_start, timeout=5)
                key("backspace")
                if pump()[keyboard_start:].count("Load configuration") != 1:
                    raise RuntimeError("AppServer keyboard modifiers not released")
                uart.sendall(b"kill -TERM $srv; wait $srv; echo SERVER_REAP=$?\n")
                wait("\nSERVER_REAP=0", after=start)
                wait("bash-5.3$ ", after=pump().index("SERVER_REAP=0", start))
            if args.display_disk:
                start = len(serial)
                uart.sendall(b"/bin/syllable-display-probe; echo DISPLAY_STATUS=$?\n")
                wait("\nDISPLAY_STATUS=", after=start)
                wait("bash-5.3$ ", after=start)
                lines = pump()[start:].splitlines()
                if ("[syllable-display] SrvBitmap registered; object=1 views=2 fill/line/overlap=3 offscreen=0 released PASS" not in lines or
                        "[syllable-display] clone ENOSPC: backing allocation reclaimed, no published bitmap PASS" not in lines or
                        "DISPLAY_STATUS=0" not in lines):
                    raise RuntimeError("native DisplayDriver guest gate failed")
                validate_display_tile(capture("00-native-display", minimum_colors=3))
            if args.raster_disk:
                start = len(serial)
                uart.sendall(b"/bin/syllable-raster-probe; echo RASTER_STATUS=$?\n")
                wait("\nRASTER_STATUS=", after=start)
                wait("bash-5.3$ ", after=start)
                lines = pump()[start:].splitlines()
                if ("[syllable-raster] overlap=7168 padded-rgb565=ok clip=ok blit=1 present=1 PASS" not in lines or
                        "RASTER_STATUS=0" not in lines):
                    raise RuntimeError("RV32 server raster guest gate failed")
                validate_raster_tile(capture("00-server-raster"))
            if args.native_cxx:
                start = len(serial)
                uart.sendall(b"/bin/cxx-runtime-probe; echo NATIVE_CXX_STATUS=$?\n")
                wait("[native-cxx-gate-D] CRT global constructor destructor fork-exec reinitialization PASS", timeout=120, after=start)
                wait("\nNATIVE_CXX_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                cxx_text = pump()[start:]
                for gate in "ABCD":
                    lines = [line for line in cxx_text.splitlines() if f"[native-cxx-gate-{gate}]" in line]
                    if not lines or not all("PASS" in line for line in lines):
                        raise RuntimeError(f"missing GNU C++ gate {gate}")
                    (out / f"gate-native-cxx-{gate}.txt").write_text("\n".join(lines) + "\n")
                if "exceptions=10000 destructors=10000" not in cxx_text:
                    raise RuntimeError("GNU exception/unwind stress evidence missing")
            if args.syllable_string:
                start = len(serial)
                uart.sendall(b"/bin/syllable-string-probe; echo SYLLABLE_STRING_STATUS=$?\n")
                wait("[syllable-string] genuine Syllable String gates A-D PASS; native XNU, no Wayland/X11",
                     timeout=240, after=start)
                wait("\nSYLLABLE_STRING_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                string_text = pump()[start:]
                for gate in "ABCD":
                    lines = [line for line in string_text.splitlines() if f"[syllable-string-gate-{gate}]" in line]
                    if not lines or not all("PASS" in line for line in lines):
                        raise RuntimeError(f"missing genuine Syllable String gate {gate}")
                    (out / f"gate-syllable-string-{gate}.txt").write_text("\n".join(lines) + "\n")
                if "independent exec String/native-port rounds=10000 large-messages=10" not in string_text:
                    raise RuntimeError("Syllable String/native IPC stress evidence missing")
            if args.syllable_message:
                start = len(serial)
                uart.sendall(b"/bin/syllable-message-probe; echo SYLLABLE_MESSAGE_STATUS=$?\n")
                wait("[syllable-message] genuine Message data-core gates A-D PASS; no Looper stubs, no Wayland/X11",
                     timeout=240, after=start)
                wait("\nSYLLABLE_MESSAGE_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                message_text = pump()[start:]
                for gate in "ABCD":
                    lines = [line for line in message_text.splitlines() if f"[syllable-message-gate-{gate}]" in line]
                    if not lines or not all("PASS" in line for line in lines):
                        raise RuntimeError(f"missing genuine Message data-core gate {gate}")
                    (out / f"gate-syllable-message-{gate}.txt").write_text("\n".join(lines) + "\n")
                if "malformed=10000 all-truncations guard-page" not in message_text or "real Post/Read rounds=10000" not in message_text:
                    raise RuntimeError("Message malformed/transport stress evidence missing")
            if args.native_threads_disabled:
                start = len(serial)
                uart.sendall(b"/bin/native-thread-probe --profile-off; echo NATIVE_THREAD_STATUS=$?\n")
                wait("[native-thread] disabled-profile create=ENOTSUP no threads created PASS", timeout=60, after=start)
                wait("\nNATIVE_THREAD_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                (out / "gate-native-thread-disabled.txt").write_text("\n".join(
                    line for line in pump()[start:].splitlines() if "[native-thread] disabled-profile" in line) + "\n")
            elif args.native_threads:
                start = len(serial)
                uart.sendall(f"/bin/native-thread-probe --gate {args.thread_gate}; echo NATIVE_THREAD_STATUS=$?\n".encode())
                wait(f"[native-thread] gates A-{args.thread_gate} PASS; real shared-task raw RV32 threads cpu=0; pthread/GNU TLS not yet implemented",
                     timeout=240, after=start)
                wait("\nNATIVE_THREAD_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                thread_text = pump()[start:]
                for gate in "ABCD"[:ord(args.thread_gate) - ord("A") + 1]:
                    lines = [line for line in thread_text.splitlines() if f"[native-thread-gate-{gate}]" in line]
                    if not lines or not all("PASS" in line for line in lines):
                        raise RuntimeError(f"missing genuine native raw-thread gate {gate}")
                    (out / f"gate-native-thread-{gate}.txt").write_text("\n".join(lines) + "\n")
                if args.thread_gate >= "C" and "same-pmap semaphore rounds=10000 acquisitions=20000 releases=20000 scheduler-waits=" not in thread_text:
                    raise RuntimeError("shared-task semaphore stress evidence missing")
                if args.thread_gate >= "D" and "owner-exit cycles=16; created=reaped=35 preemptions=" not in thread_text:
                    raise RuntimeError("native raw-thread lifecycle/preemption evidence missing")
                if args.thread_gate >= "D" and "foreign process START/CANCEL/INFO/JOIN denied=64 owner unchanged PASS" not in thread_text:
                    raise RuntimeError("native raw-thread process ownership evidence missing")
            if args.native_futex:
                start = len(serial)
                option = "--profile-off" if args.native_futex_disabled else f"--gate {args.futex_gate}"
                uart.sendall(f"/bin/native-futex-probe {option}; echo NATIVE_FUTEX_STATUS=$?\n".encode())
                marker = ("[native-futex] disabled profile worker futex=ENOTSUP; conservative raw-thread syscall boundary PASS"
                          if args.native_futex_disabled else
                          f"[native-futex] gates A-{args.futex_gate} PASS; private futex scheduler waits, not pthread or threaded libc")
                wait(marker, timeout=args.futex_timeout, after=start)
                wait("\nNATIVE_FUTEX_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                futex_text = pump()[start:]
                for filename, contents in validate_futex_log(futex_text, args.futex_gate, args.native_futex_disabled).items():
                    (out / filename).write_text(contents)
            if args.native_tcb:
                start = len(serial)
                uart.sendall(f"/bin/native-tcb-probe --gate {args.tcb_gate}; echo NATIVE_TCB_STATUS=$?\n".encode())
                wait(f"[native-tcb] gates A-{args.tcb_gate} PASS; musl TCB/native ELF TLS only, not pthread lifecycle or threaded libc",
                     timeout=240, after=start)
                wait("\nNATIVE_TCB_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                for filename, contents in validate_tcb_log(pump()[start:], args.tcb_gate).items():
                    (out / filename).write_text(contents)
            if args.native_locker:
                start = len(serial)
                uart.sendall(f"/bin/native-locker-probe --gate {args.locker_gate}; echo NATIVE_LOCKER_STATUS=$?\n".encode())
                wait(f"[native-locker] gates A-{args.locker_gate} PASS; genuine Syllable Locker with native XNU threads, not Looper/AppServer or pthread lifecycle",
                     timeout=240, after=start)
                wait("\nNATIVE_LOCKER_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                for filename, contents in validate_locker_log(pump()[start:], args.locker_gate).items():
                    (out / filename).write_text(contents)
            if args.syllable_thread:
                start = len(serial)
                uart.sendall(f"/bin/syllable-thread-probe --gate {args.syllable_thread_gate}; echo SYLLABLE_THREAD_STATUS=$?\n".encode())
                wait(f"[syllable-thread] gates A-{args.syllable_thread_gate} PASS; genuine Syllable Thread/native clock, not Looper/AppServer or threaded libc",
                     timeout=240, after=start)
                wait("\nSYLLABLE_THREAD_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                for filename, contents in validate_syllable_thread_log(pump()[start:], args.syllable_thread_gate).items():
                    (out / filename).write_text(contents)
            if args.syllable_queue:
                start = len(serial)
                uart.sendall(f"/bin/syllable-queue-probe --gate {args.queue_gate}; echo SYLLABLE_QUEUE_STATUS=$?\n".encode())
                wait(f"[syllable-queue] gates A-{args.queue_gate} PASS; genuine MessageQueue/native worker ports, not Looper/AppServer or threaded libc",
                     timeout=240, after=start)
                wait("\nSYLLABLE_QUEUE_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                for filename, contents in validate_queue_log(pump()[start:], args.queue_gate).items():
                    (out / filename).write_text(contents)
            if args.native_heap or args.native_heap_disabled:
                start = len(serial)
                option = "--disabled" if args.native_heap_disabled else f"--gate {args.heap_gate}"
                uart.sendall(f"/bin/native-heap-probe {option}; echo NATIVE_HEAP_STATUS=$?\n".encode())
                marker = ("[native-heap] disabled profile VM=ENOTSUP allocator activation denied; default musl and worker boundary unchanged PASS" if args.native_heap_disabled else
                          f"[native-heap] gates A-{args.heap_gate} PASS; genuine musl allocator and worker Message, not pthread/GNU exceptions or Looper/AppServer")
                wait(marker, timeout=300, after=start)
                wait("\nNATIVE_HEAP_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                for filename, contents in validate_heap_log(pump()[start:], args.heap_gate, args.native_heap_disabled).items():
                    (out / filename).write_text(contents)
            if args.syllable_looper:
                start=len(serial)
                uart.sendall(f"/bin/syllable-looper-probe --gate {args.looper_gate}; echo SYLLABLE_LOOPER_STATUS=$?\n".encode())
                wait(f"[syllable-looper] gates A-{args.looper_gate} PASS; original event loop, not complete AppServer/Desktop",timeout=900,after=start)
                wait("\nSYLLABLE_LOOPER_STATUS=0\r",after=start); wait("bash-5.3$ ",after=start)
                for filename,contents in validate_looper_log(pump()[start:],args.looper_gate).items(): (out/filename).write_text(contents)
            if args.syllable_messenger:
                start = len(serial)
                uart.sendall(f"/bin/syllable-messenger-probe --gate {args.messenger_gate}; echo SYLLABLE_MESSENGER_STATUS=$?\n".encode())
                wait(f"[syllable-messenger] gates A-{args.messenger_gate} PASS; original toolkit transport, not complete AppServer/Desktop", timeout=300, after=start)
                wait("\nSYLLABLE_MESSENGER_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                for filename, contents in validate_messenger_log(pump()[start:], args.messenger_gate).items():
                    (out / filename).write_text(contents)
            if args.syllable_variant:
                start = len(serial)
                uart.sendall(f"/bin/syllable-variant-probe --gate {args.variant_gate}; echo SYLLABLE_VARIANT_STATUS=$?\n".encode())
                wait(f"[syllable-variant] gates A-{args.variant_gate} PASS; original GUI typed values, not complete Application/AppServer/Desktop", timeout=600, after=start)
                wait("\nSYLLABLE_VARIANT_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                for filename, contents in validate_variant_log(pump()[start:], args.variant_gate).items():
                    (out / filename).write_text(contents)
            if args.native_sync:
                start = len(serial)
                uart.sendall(f"/bin/native-sync-probe --gate {args.sync_gate}; echo NATIVE_SYNC_STATUS=$?\n".encode())
                wait(f"[native-sync] gates A-{args.sync_gate} PASS; native XNU counting semaphores, no user-thread claims",
                     timeout=240, after=start)
                wait("\nNATIVE_SYNC_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                sync_text = pump()[start:]
                for gate in "ABCDE"[:ord(args.sync_gate) - ord("A") + 1]:
                    lines = [line for line in sync_text.splitlines() if f"[native-sync-gate-{gate}]" in line]
                    if not lines or not all("PASS" in line for line in lines):
                        raise RuntimeError(f"missing native semaphore gate {gate}")
                    (out / f"gate-native-sync-{gate}.txt").write_text("\n".join(lines) + "\n")
                if args.sync_gate >= "D" and "rounds=10000 acquisitions=20000 releases=20000 scheduler-waits=" not in sync_text:
                    raise RuntimeError("native semaphore stress evidence missing")
                if args.sync_gate == "E" and ("deletion/reuse EIDRM=16; owner exit/exec wakes=16;" not in sync_text
                        or "sleep EINTR/remainder=3 PASS" not in sync_text):
                    raise RuntimeError("native semaphore/clock lifecycle evidence missing")
            if args.native_ipc:
                start = len(serial)
                uart.sendall(b"/bin/native-ipc-probe; echo NATIVE_IPC_STATUS=$?\n")
                wait("[native-ipc] gates A-D PASS; native XNU ports, no Wayland/X11", timeout=240, after=start)
                wait("\nNATIVE_IPC_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                native_text = pump()[start:]
                for gate in "ABCD":
                    lines = [line for line in native_text.splitlines() if f"[native-ipc-gate-{gate}]" in line]
                    if not lines or not all("PASS" in line for line in lines):
                        raise RuntimeError(f"missing native IPC gate {gate}")
                    (out / f"gate-native-ipc-{gate}.txt").write_text("\n".join(lines) + "\n")
                if "independent exec ping-pong=10000 max-payload=8192 scheduler-waits=" not in native_text:
                    raise RuntimeError("native IPC stress evidence missing")
            if args.native_areas:
                start = len(serial)
                uart.sendall(b"/bin/native-area-probe; echo NATIVE_AREA_STATUS=$?\n")
                wait("[native-area] gates A-E PASS; real shared Sv32 pages, no Wayland/X11", timeout=240, after=start)
                wait("\nNATIVE_AREA_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                area_text = pump()[start:]
                for gate in "ABCDE":
                    lines = [line for line in area_text.splitlines() if f"[native-area-gate-{gate}]" in line]
                    if not lines or not all("PASS" in line for line in lines):
                        raise RuntimeError(f"missing native shared-area gate {gate}")
                    (out / f"gate-native-area-{gate}.txt").write_text("\n".join(lines) + "\n")
                if "independent-exec shared-memory rounds=10000" not in area_text:
                    raise RuntimeError("shared-area stress evidence missing")
                shared = capture("00-shared-area")
                for x, y in ((0, 0), (127, 81), (255, 255), (480, 310), (799, 599)):
                    if shared.getpixel((x, y)) != (x & 255, y & 255, (x ^ y) & 255):
                        raise RuntimeError(f"shared framebuffer wrong pixel at {x},{y}")
            isa_match = re.search(r"\[boot-report\] cpu hart=\d+ harts=\d+ isa=(rv32[a-z]+)(?:_| )", pump())
            if args.freetype:
                start = len(serial)
                uart.sendall(f"/bin/freetype-probe --gate {args.font_gate}; echo FREETYPE_STATUS=$?\n".encode())
                wait(f"[freetype] gates A-{args.font_gate} PASS; authentic font engine, not Syllable AppServer; no Wayland/X11",
                     timeout=180, after=start)
                wait("\nFREETYPE_STATUS=0\r", after=start)
                wait("bash-5.3$ ", after=start)
                font_text = pump()[start:]
                for gate in "ABCD"[:ord(args.font_gate) - ord("A") + 1]:
                    lines = [line for line in font_text.splitlines() if f"[freetype-gate-{gate}]" in line]
                    if not lines or not all("PASS" in line for line in lines):
                        raise RuntimeError(f"missing genuine FreeType gate {gate}")
                    (out / f"gate-freetype-{gate}.txt").write_text("\n".join(lines) + "\n")
                if "engine=2.15.0 TrueType" not in font_text:
                    raise RuntimeError("FreeType engine version/type mismatch")
                if args.font_gate >= "B" and "raster-rounds=10000" not in font_text:
                    raise RuntimeError("FreeType raster stress evidence missing")
                if args.font_gate >= "C" and "truncations=256 guard-page invalid-signatures=1024 allocation-fault-cases=32 zero-leak" not in font_text:
                    raise RuntimeError("FreeType bounds/allocator evidence missing")
                if args.font_gate == "D":
                    fonts = capture("00-freetype-fonts")
                    match = re.search(r"frame-fnv32=([0-9a-f]{8}) GPU-present zero-area-leak PASS", font_text)
                    if not match or scanout_fnv(fonts) != int(match.group(1), 16):
                        raise RuntimeError("GPU font scanout differs from shared Sv32 frame")
            base_isa = isa_match.group(1) if isa_match else None
            if args.cpu == IMACSU_CPU and base_isa != "rv32imac":
                raise RuntimeError(f"no-F/D/H test reported unexpected base ISA: {base_isa}")
            start = len(serial)
            uart.sendall(b"/bin/private-vm-probe\n")
            wait("private heap/mmap fork-exec isolation=32 recycling=256 PASS", after=start)
            wait("bash-5.3$ ", after=start)
            start = len(serial)
            uart.sendall(b"/bin/caribe-session --list\n")
            wait("blocked: Wayland compositor")
            wait("bash-5.3$ ", after=start)
            for selection, status in (("wayland", 3), ("x11", 3), ("unknown", 2)):
                start = len(serial)
                uart.sendall(f"/bin/caribe-session {selection}; echo SESSION_SELECTION_STATUS=$?\n".encode())
                wait(f"\nSESSION_SELECTION_STATUS={status}\r", after=start)
                wait("bash-5.3$ ", after=start)
            uart.sendall(b"/bin/caribe-session\n")
            wait("[graphics-gate-C] userspace frame presented PASS")
            initial = capture("01-syllable")
            for marker in ("[graphics-gate-A]", "[graphics-gate-B]", "[graphics-gate-C]"):
                if marker not in pump():
                    raise RuntimeError(f"missing {marker}")
            if args.live:
                print("Real XNU/Syllable component session is running in QEMU. Close the QEMU window to stop.", flush=True)
                live_deadline = time.monotonic() + args.live_seconds if args.live_seconds else None
                while proc.poll() is None:
                    if live_deadline is not None and time.monotonic() >= live_deadline:
                        qmp.call("quit")
                        proc.wait(timeout=5)
                        break
                    try:
                        data = uart.recv(65536)
                        if data:
                            serial.extend(data); log.write(data); log.flush()
                    except (BlockingIOError, socket.timeout):
                        pass
                    text = serial.decode(errors="replace").lower()
                    if (any(marker in text for marker in ("panic", "unexpected trap", "fatal user signal"))
                            or re.search(r"\[smp-gate-[a-f]\][^\r\n]* fail", text)):
                        raise RuntimeError(f"live session kernel regression: {out / 'serial.txt'}")
                    time.sleep(0.02)
                if proc.returncode != 0:
                    raise RuntimeError(f"QEMU exited with status {proc.returncode}")
                result_path.write_text(json.dumps({"result": "LIVE_CLOSED", "smp": args.smp,
                    "bios": args.bios, "cpu": args.cpu or "QEMU default", "baseIsa": base_isa,
                    "automatedInputGates": False,
                    "artifactSha256": artifacts,
                    "screenshots": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in captures}}, indent=2) + "\n")
                return
            key("tab")
            wait("keyboard code=15 count=1 PASS")
            focused = capture("02-keyboard-focus")
            if ImageChops.difference(initial, focused).getbbox() is None:
                raise RuntimeError("keyboard did not change visible window focus")
            if initial.getpixel((600, 352)) != (120, 120, 120) or focused.getpixel((600, 352)) != (102, 136, 187):
                raise RuntimeError("Syllable focus did not change the actual title-bar pixels")
            input_events(axis("x", 190, 799), axis("y", 112, 599))
            input_events(button(True))
            wait("mouse button focus=0 hit=6")
            input_events(axis("x", 310, 799), axis("y", 205, 599))
            input_events(button(False))
            dragged = capture("03-mouse-drag")
            if ImageChops.difference(focused, dragged).getbbox() is None:
                raise RuntimeError("mouse did not move visible window")
            if dragged.getpixel((72, 102)) != (60, 69, 75) or dragged.getpixel((192, 195)) != (255, 255, 255):
                raise RuntimeError("window drag did not move the original Syllable border")
            # Repeated real keyboard events, verifying guest count rather than host submissions.
            for _ in range(10):
                key("tab")
            wait("keyboard code=15 count=11 PASS")
            final = capture("04-input-verified")
            start = len(serial)
            key("esc")
            wait("[graphics-gate-E] clean exit", after=start)
            wait("bash-5.3$ ", after=start)
            start = len(serial)
            uart.sendall(b"/bin/caribe-session\n")
            wait("[graphics-gate-C] userspace frame presented PASS", after=start)
            restarted = capture("05-session-restart")
            if restarted.getpixel((72, 102)) != (255, 255, 255) or restarted.getpixel((600, 352)) != (120, 120, 120):
                raise RuntimeError("restarted session did not reset its window state")
            start = len(serial)
            key("esc")
            wait("[graphics-gate-E] clean exit", after=start)
            wait("bash-5.3$ ", after=start)
            uart.sendall(b"printf 'GRAPHICS_RETURN_TO_BASH_PASS\\n'\nexit\n")
            wait("GRAPHICS_RETURN_TO_BASH_PASS")
            wait("[process-gate-11] Gate 11 persistent interactive Bash PASS")
            text = pump()
            for marker in ("dropped=0 PASS", "[linux] exit status=0", "[boot-report] CaribeSecurity ORANGE"):
                wait(marker)
            if args.smp == 2:
                wait("[smp-gate-f] dual-processor kernel scheduler and RV32A locks PASS")
            if args.bios != "default":
                wait("privileged signing DENIED PASS")
            text = pump()
            if "GRAPHICS_RETURN_TO_BASH_PASS" not in text.splitlines():
                raise RuntimeError("Bash did not execute the post-graphics command")
            for gate in "ABCDE":
                lines = [line for line in text.splitlines() if f"[graphics-gate-{gate}]" in line]
                (out / f"gate-{gate}.txt").write_text("\n".join(lines) + "\n")
            (out / "gate-private-vm.txt").write_text("\n".join(
                line for line in text.splitlines() if "[graphics-vm]" in line) + "\n")
            result = {"result": "PASS", "platform": "QEMU virt RV32", "smp": args.smp,
                      "cpu": args.cpu or "QEMU default",
                      "baseIsa": base_isa,
                      "bios": args.bios, "gates": ["A-video", "B-negative-ABI", "C-userspace-Syllable-component",
                      "D-keyboard-mouse-drag", "E-event-integrity-exit-Bash"],
                      "resolution": [800, 600],
                      **({"originalAppServer": {"typedSettingsReply": True, "registrationAccepted": bool(authenticated),
                                               **({"workersJoined": len(owners), "clientClose": ["quit", "abandon"]} if authenticated else {}),
                                               **({"applicationRun": True, "callbacks": [1, 1, 1], "leftShift": True,
                                                   "singletonAfterQuit": False} if application_session else {}),
                                               **({"nativeViewFont": font_metrics, "windowDisplayed": bool(window_session)} if type_session else {}),
                                               **({"widgetCallbacks":widget_callbacks} if widget_session else {}),
                                               **({"about":about_ui} if args.label_disk else {}),
                                               "titleGlyphs": True, "keyboardReload": True, "cursorPixelsCompared": 480000,
                                               "desktopRunning": False}} if server_session else {}),
                      **({"nativeDisplay": {"screenMode": "XRGB8888", "areaViews": 2, "presentedDamage": 3,
                                            "scanoutPixelsCompared": 3072, "appServerRunning": False}} if args.display_disk else {}),
                      **({"serverRaster": {"overlapCases":7168, "scanoutPixelsCompared":3072,
                                          "appServerRunning":False}} if args.raster_disk else {}),
                      "sessionRestarts": 1,
                      "blockedSessionStatuses": {"wayland": 3, "x11": 3, "unknown": 2},
                      "privateVm": {"forkExecIsolationCycles": 32, "zeroingRecycleCycles": 256},
                      "nativeIpc": {"gates": ["A", "B", "C", "D"], "pingPongRounds": 10000,
                                    "maxPayload": 8192} if args.native_ipc else None,
                      "nativeSync": {"gates": list("ABCDE"[:ord(args.sync_gate) - ord("A") + 1]),
                                     "objects": 64, "recycleCycles": 256 if args.sync_gate >= "B" else 0,
                                     "sharedMemoryRounds": 10000 if args.sync_gate >= "D" else 0,
                                     "profile": "native counting semaphores, creator-owned lifecycle",
                                     "userThreadsImplemented": args.native_threads and not args.native_threads_disabled} if args.native_sync else None,
                      "nativeHeap": {"gates": ["off"] if args.native_heap_disabled else list("ABC"[:ord(args.heap_gate)-ord("A")+1]),
                                     "enabled": args.native_heap, "muslVersion": "1.2.5", "cpu": 0,
                                     "allocatorReplaced": False, "stdioEnabled": False, "pthreadImplemented": False,
                                     "appServerBuilt": False} if args.native_heap or args.native_heap_disabled else None,
                      "syllableLooper": {"gates": list("ABC"[:ord(args.looper_gate)-ord("A")+1]),"cpu":0,"originalLoop":True,
                                         "nativeGnuExceptionTls":True,"stdioThreaded":False,"fullGnuThreading":False,"appServerBuilt":False} if args.syllable_looper else None,
                      "syllableMessenger": {"gates": list("ABC"[:ord(args.messenger_gate)-ord("A")+1]), "cpu": 0,
                                            "originalMessenger": True, "originalReplyMethods": True,
                                            "independentExec": args.messenger_gate == "C", "variantImplemented": False,
                                            "appServerBuilt": False} if args.syllable_messenger else None,
                      "syllableVariant": {"gates": list("ABC"[:ord(args.variant_gate)-ord("A")+1]), "cpu": 0,
                                          "originalVariant": True, "typedMessageMethods": True, "combinedDepthBudget": 16,
                                          "allocationFaultInjectionProbeOnly": True, "nonNullPointerWireSupported": False,
                                          "appServerBuilt": False} if args.syllable_variant else None,
                      "syllableQueue": {"gates": list("ABC"[:ord(args.queue_gate)-ord("A")+1]),
                                       "source": "Syllable 579e480a005321cc320e7e355e8dff398b689be8 util/messagequeue.cpp",
                                       "cpu": 0, "queueCycles": 160000 if args.queue_gate >= "B" else 0,
                                       "pingPongRounds": 10000 if args.queue_gate >= "C" else 0,
                                       "createdReaped": 161 if args.queue_gate >= "C" else 16 if args.queue_gate >= "B" else 0,
                                       "cancelled": 64 if args.queue_gate >= "C" else 0,
                                       "workerAllocations": False, "workerMessageDecode": False,
                                       "appServerBuilt": False, "threadedLibcImplemented": False} if args.syllable_queue else None,
                      "syllableThread": {"gates": list("ABC"[:ord(args.syllable_thread_gate)-ord("A")+1]),
                                        "source": "Syllable 579e480a005321cc320e7e355e8dff398b689be8 util/thread.cpp",
                                        "cpu": 0, "nativeClock": True,
                                        "createdReaped": 146 if args.syllable_thread_gate >= "C" else 18 if args.syllable_thread_gate >= "B" else 2,
                                        "cancelled": 64 if args.syllable_thread_gate >= "C" else 0,
                                        "timerSleeps": 640 if args.syllable_thread_gate >= "B" else 0,
                                        "finiteTimeoutCycles": 64 if args.syllable_thread_gate >= "C" else 0,
                                        "appServerBuilt": False, "threadedLibcImplemented": False} if args.syllable_thread else None,
                      "nativeLocker": {"gates": list("ABC"[:ord(args.locker_gate)-ord("A")+1]),
                                       "source": "Syllable 579e480a005321cc320e7e355e8dff398b689be8 util/locker.h",
                                       "workers": 16 if args.locker_gate >= "B" else 0, "cpu": 0,
                                       "protectedIncrements": 160000 if args.locker_gate >= "B" else 0,
                                       "recursiveAcquisitions": 320000 if args.locker_gate >= "B" else 0,
                                       "tryLockCycles": 64 if args.locker_gate >= "C" else 0,
                                       "createdReaped": 80 if args.locker_gate >= "C" else 16 if args.locker_gate >= "B" else 0,
                                       "appServerBuilt": False, "pthreadLifecycleImplemented": False} if args.native_locker else None,
                      "nativeTcb": {"gates": list("ABC"[:ord(args.tcb_gate)-ord("A")+1]),
                                    "muslVersion": "1.2.5", "nativeElfTls": True,
                                    "pthreadLifecycleImplemented": False, "threadedLibcImplemented": False,
                                    "cpu": 0, "workers": 16 if args.tcb_gate >= "B" else 0,
                                    "stressChecks": 160000 if args.tcb_gate >= "B" else 0,
                                    "reuseCycles": 64 if args.tcb_gate >= "C" else 0,
                                    "cancellationRequests": 16 if args.tcb_gate >= "C" else 0,
                                    "createdReaped": 96 if args.tcb_gate >= "C" else 16 if args.tcb_gate >= "B" else 0} if args.native_tcb else None,
                      "nativeFutex": {"gates": ["off"] if args.native_futex_disabled else list("ABCD"[:ord(args.futex_gate)-ord("A")+1]),
                                      "enabled": not args.native_futex_disabled, "privateOnly": True,
                                      "pthreadImplemented": False,
                                      "createdReaped": 1 if args.native_futex_disabled else (1 if args.futex_gate >= "B" else 0)+(16 if args.futex_gate >= "C" else 0)+(72 if args.futex_gate >= "D" else 0),
                                      "actualWakes": 10000 if not args.native_futex_disabled and args.futex_gate >= "B" else 0,
                                      "blockedCancellations": 64 if not args.native_futex_disabled and args.futex_gate >= "D" else 0,
                                      "ownerExitCycles": 8 if not args.native_futex_disabled and args.futex_gate >= "D" else 0} if args.native_futex else None,
                      "nativeThreads": {"gates": ["off"] if args.native_threads_disabled else list("ABCD"[:ord(args.thread_gate) - ord("A") + 1]),
                                        "enabled": not args.native_threads_disabled,
                                        "profile": "raw RV32 U-mode threads sharing an XNU task/pmap, CPU0 only",
                                        "libcThreading": False, "gnuThreadTls": False,
                                        "recycleCycles": 256 if not args.native_threads_disabled and args.thread_gate >= "B" else 0,
                                        "semaphoreRounds": 10000 if not args.native_threads_disabled and args.thread_gate >= "C" else 0,
                                        "ownerExitCycles": 16 if not args.native_threads_disabled and args.thread_gate >= "D" else 0} if args.native_threads else None,
                      "freetype": {"gates": list("ABCD"[:ord(args.font_gate) - ord("A") + 1]),
                                   "engine": "2.15.0", "fonts": "Bitstream Vera 1.10",
                                   "rasterRounds": 10000 if args.font_gate >= "B" else 0,
                                   "truncations": 256 if args.font_gate >= "C" else 0,
                                   "invalidSignatures": 1024 if args.font_gate >= "C" else 0,
                                   "allocationFailureCases": 32 if args.font_gate >= "C" else 0,
                                   "scanoutFnv32": match.group(1) if args.font_gate == "D" else None,
                                   "appServerBuilt": False} if args.freetype else None,
                      "nativeAreas": {"gates": ["A", "B", "C", "D", "E"], "sharedMemoryRounds": 10000,
                                      "objects": 32, "views": 64, "poolPages": 1024,
                                      "recycleCycles": 256, "sharedFramebuffer": [800, 600],
                                      "verifiedPixels": 5} if args.native_areas else None,
                      "nativeCxx": {"gates": ["A", "B", "C", "D"], "exceptions": 10000,
                                    "unwindDestructors": 10000, "forkExecCycles": 16,
                                    "libc": "musl 1.2.5", "libstdcxx": "GNU 15.1.0",
                                    "tlsModel": tls_model, "softFloatAbi": True,
                                    "threadModel": "single"} if args.native_cxx else None,
                      "kernelSha256": artifacts["xnu"],
                      "syllableMessage": {"gates": ["A", "B", "C", "D"], "malformedInputs": 10000,
                                          "transportRounds": 10000, "forkExecCycles": 16,
                                          "maxWireBytes": 8192, "nestedDepthLimit": 16,
                                          "profile": "genuine data core, Looper/Variant delivery excluded",
                                          "legacyUnflatten": "trusted complete buffers only",
                                          "appServerBuilt": False} if args.syllable_message else None,
                      "syllableString": {"gates": ["A", "B", "C", "D"], "trimRounds": 10000,
                                         "ipcRounds": 10000, "forkExecCycles": 16,
                                         "component": "genuine libsyllable os::String",
                                         "appServerBuilt": False} if args.syllable_string else None,
                      "artifactSha256": artifacts,
                      "screenshots": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in captures}}
            result_path.write_text(json.dumps(result, indent=2) + "\n")
            print(f"PASS graphics gates A-E: {out}", flush=True)
        except PreviewClosed:
            result_path.write_text(json.dumps({"result":"PREVIEW_CLOSED_BY_HOST","automatedMatrix":False})+"\n")
        except Exception as failure:
            if qmp is not None and proc.poll() is None:
                try:
                    registers = {"cpus": qmp.call("query-cpus-fast"), "registers": []}
                    for cpu in range(args.smp):
                        registers["registers"].append(qmp.call("human-monitor-command", **{"command-line": "info registers", "cpu-index": cpu}))
                    argument = re.search(r"x10/a0\s+([0-9a-f]{8})", registers["registers"][0])
                    if argument:
                        address = int(argument.group(1), 16)
                        if address >= 0x80000000:
                            registers["lockArgumentMemory"] = qmp.call("human-monitor-command", **{"command-line": f"x /8wx 0x{address:08x}", "cpu-index": 0})
                    (out / "failed-cpus.json").write_text(json.dumps(registers, indent=2)+"\n")
                except Exception as diagnostic_failure:
                    (out / "failed-cpus-error.txt").write_text(str(diagnostic_failure)+"\n")
            result_path.write_text(json.dumps({"result": "FAIL", "smp": args.smp,
                                  "bios": args.bios, "error": str(failure)}, indent=2) + "\n")
            raise
        finally:
            if qmp is not None:
                qmp.close()
            if uart is not None:
                uart.close()
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait(timeout=5)

def run():
    try:
        main()
    except Exception as failure:
        if RUN_RESULT_PATH is not None:
            record = json.loads(RUN_RESULT_PATH.read_text())
            record.update(result="FAIL", error=str(failure))
            RUN_RESULT_PATH.write_text(json.dumps(record, indent=2) + "\n")
        raise

if __name__ == "__main__":
    run()
