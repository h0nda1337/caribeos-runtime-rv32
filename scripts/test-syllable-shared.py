#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Verify real memfd/SCM_RIGHTS mappings and XRGB scanout, plus original area gates."""
import hashlib
import re

from syllable_apps import sha
from syllable_gallery import Display
from syllable_probe import boot_banner, resource_snapshot, run, task_receipts
from syllable_session import guest


def expected_rgb(seed):
    digest = hashlib.sha256()
    for y in range(600):
        if seed is None:
            row = bytes(v for x in range(800) for v in (x & 255, y & 255, (x ^ y) & 255))
        else:
            row = bytes(v for x in range(800) for v in (
                (x + seed*11) & 255, (y + seed*7) & 255, ((x >> 2) ^ (y >> 2) ^ seed) & 255))
        digest.update(row)
    return digest.hexdigest()


def check_areas(trace):
    expected = ("[linux-fork] fork setup FAIL stage=shared-area-inherit kr=6 "
                "cloned=0 child-pages=0 dst-resident=0 dst-pt-pages=1")
    gates = re.findall(r"^\[native-area-gate-([A-E])\] .* PASS\r?$", trace, re.M)
    failures = [line for line in trace.splitlines() if "FAIL" in line]
    if (gates != list("ABCDE") or "rounds=10000 " not in trace or
            "[native-area] gates A-E PASS;" not in trace or failures != [expected] or
            not trace.index("[native-area-gate-A]") < trace.index(expected) < trace.index("[native-area-gate-B]") or
            re.search(r"panic\(cpu|fatal user signal|unexpected trap", trace)):
        raise RuntimeError("native area regression")


def check_probe(text):
    pids = task_receipts(text, "memfd", [11, 29, 0], [0, 2, 2])
    _, inherited, peer = pids
    if [line for line in text.splitlines() if line.startswith("[memfd]")] != [
            "[memfd] create truncate stat seek sparse vectors zero-fill PASS",
            "[memfd] shrink grow future-write write seal close-before-unmap PASS",
            f"[memfd] fork={inherited} offset=4096 split inherit child writes exit=11 PASS",
            "[memfd] XRGB8888 800x600 child frame presented PASS",
            f"[memfd] peer={peer} exec twice SCM_RIGHTS pages=469 turns=128 exit=29 PASS",
            "[memfd] pool=1024 exhaustion rollback zero-on-reuse PASS",
            "[memfd] shared Sv32 PASS"]:
        raise RuntimeError("wrong memfd or shared frame result")
    return pids


def check_release(before, after):
    for k in ("memfds", "memfd_views", "memfd_pages"):
        if after[k] or before[k]:
            raise RuntimeError("live memfd resource: " + k)
    for k in ("process_live", "zombies", "fd_refs", "ofds", "exec_arenas", "image_frames",
              "image_free", "image_loans", "pipes"):
        if before.get(k) != after.get(k):
            raise RuntimeError("unreleased shared resource: " + k)
    def delta(k):
        return after[k] - before[k]
    if (delta("ofd_alloc") != delta("ofd_free") or
            delta("ofd_alloc") + delta("ofd_retain") != delta("ofd_release") or
            delta("pipe_alloc") != delta("pipe_release") or
            delta("pmap_created") != delta("pmap_destroyed") or
            any(delta("process_" + k) != 3 for k in ("created", "removed", "exited", "reaped"))):
        raise RuntimeError("incorrect descriptor, translation or task totals")
    return {k: delta(k) for k in ("ofd_alloc", "ofd_free", "pmap_created",
                                  "pmap_destroyed", "process_reaped")}


def boot(disk, out, smp, bios, enabled, rounds):
    name = ("opensbi" if bios == "default" else "securesbi") + f"-smp{smp}" + ("" if enabled else "-base")
    dest = out / name
    dest.mkdir(exist_ok=True)
    screen = Display(dest)
    seen, samples = set(), []
    area = None
    with guest(disk, smp, bios, dest, screen, native_pty=enabled, desktop_limits=enabled,
               exec_pool=enabled, legacy_areas=not enabled) as (uart, wait, serial):
        banner = boot_banner(serial, name, smp, bios)
        screen.qmp = screen.open(screen.port)

        def execute(program):
            start = len(serial)
            uart.sendall(f"{program}; echo SHARED_STATUS=$?\n".encode())
            result = wait(rb"^SHARED_STATUS=(\d+)\r?\n", start, 100)
            if result[1] != b"0":
                raise RuntimeError("guest failure: " + program)
            wait(rb"bash-5\.3\$ ", result.end())
            return serial[start:result.start()].decode(errors="replace")

        if not enabled:
            trace = execute("/bin/native-area-probe")
            check_areas(trace)
            _, area = screen.stable("native-area", expected_rgb(None))

        for i in range(rounds):
            before = resource_snapshot(uart, wait, serial, pooled=enabled, full=True)
            pids = check_probe(execute("/tests/memfd --video"))
            if seen.intersection(pids):
                raise RuntimeError("unexpected PID reuse")
            seen.update(pids)
            after = resource_snapshot(uart, wait, serial, pooled=enabled, full=True)
            totals = check_release(before, after)
            frame = f"memfd-{i:02d}"
            _, rgb = screen.stable(frame, expected_rgb(pids[-1]))
            samples.append(dict(pids=pids, rgb=rgb, png=sha(dest / (frame+".png")), **totals))
        mark = len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS", mark)
    print(name, "PASS", rounds, "shared frames", 128 * rounds, "turns", flush=True)
    return dict(case=name, firmware=banner, samples=samples, nativeAreaRgb=area,
                serialSha256=sha(dest / "serial.txt"))


if __name__ == "__main__":
    run("shared", boot)
