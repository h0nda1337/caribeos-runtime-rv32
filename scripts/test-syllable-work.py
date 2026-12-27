#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Exercise the opt-in Work mount using Bash and an independent RV32 program."""
from pathlib import Path
import runpy
import stat
import tempfile

import syllable_probe
from syllable_apps import ROOT, sha
from syllable_probe import boot_banner, resource_snapshot, run, task_receipts
from syllable_session import BUILD, guest, private_disk

WORK = ("work_nodes", "work_open", "work_bytes")


def check_probe(trace, enabled):
    pids = task_receipts(trace, "work", [37, 39, 0] if enabled else [0], [0, 1] if enabled else [0])
    expected = [
        "[work] Bash redirect append and independent reader PASS",
        "[work] opt-in Work root noexec names initrd protected PASS",
        "[work] openat umask dup append iov rollback seek sparse truncate sync PASS",
        "[work] rename replace old OFD readlink deleted final close PASS",
        "[work] unnamed publish create-only stale conflict rollback PASS",
        "[work] EMFILE rollback slots=16 ENOSPC enumeration reclaim PASS",
        "[work] shared directory cursor small buffer holes rewind PASS",
        f"[work] child={pids[1]} exec CLOEXEC append=512 contiguous ordered PASS",
        f"[work] child={pids[2]} rename=64 distinct snapshots PASS",
        "[work] XNU volatile documents PASS",
    ] if enabled else ["[work] disabled mount absent initrd protected PASS"]
    if [line for line in trace.splitlines() if line.startswith("[work]")] != expected:
        raise RuntimeError("missing, duplicated or misordered Work receipts")
    return pids


def check_accounting(before, staged, after, enabled):
    if enabled:
        for sample, expected in ((before, (0, 0, 0)), (staged, (1, 0, 17)), (after, (0, 0, 0))):
            if tuple(sample.get(k) for k in WORK) != expected:
                raise RuntimeError("Work storage or OFD leak")
    elif any(k in before or k in after for k in WORK):
        raise RuntimeError("unexpected Work mount")
    for key in ("ofds", "fd_refs", "pipes", "zombies", "process_live", "exec_arenas",
                "image_frames", "image_free", "image_loans", "memfds", "memfd_pages", "memfd_views"):
        if before.get(key) != after.get(key):
            raise RuntimeError("resource mismatch: "+key)

    def delta(key):
        return after[key] - before[key]

    if (delta("ofd_alloc") < (220 if enabled else 1) or delta("ofd_alloc") != delta("ofd_free") or
            delta("ofd_retain") + delta("ofd_alloc") != delta("ofd_release") or
            delta("pmap_created") != delta("pmap_destroyed") or
            delta("pipe_alloc") != (3 if enabled else 1) or delta("pipe_alloc") != delta("pipe_release") or
            any(delta(key) != (3 if enabled else 1) for key in
                ("process_created", "process_exited", "process_removed", "process_reaped"))):
        raise RuntimeError("unbalanced Work descriptor or process accounting")
    return {key: delta(key) for key in ("ofd_alloc", "ofd_free", "ofd_retain", "ofd_release",
                                       "pmap_created", "process_reaped")}


def collision(dest, smp, bios):
    dest.mkdir(exist_ok=True)
    extra = bytearray()
    append = runpy.run_path(str(ROOT/"scripts/make-newc-initrd.py"))["append_entry"]
    append(extra, "home/guest/Desktop/Work/original", b"initrd", stat.S_IFREG | 0o444, 5001)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        fixture = Path(tmp)/"collision.img"
        fixture.write_bytes(extra + (BUILD/"initrd-work.img").read_bytes())
        digest = sha(fixture)
        with private_disk(syllable_probe.KERNEL, fixture) as disk, \
                guest(disk, smp, bios, dest, None, work=True) as (uart, wait, serial):
            boot_banner(serial, "collision", smp, bios)
            stats = resource_snapshot(uart, wait, serial, pooled=False, full=True)
            if any(key in stats for key in WORK):
                raise RuntimeError("Work shadowed a pre-existing initrd directory")
            mark = len(serial)
            uart.sendall(b"/tests/work --shadowed; echo COLLISION_STATUS=$?; exit 0\n")
            exit_code = wait(rb"^COLLISION_STATUS=(\d+)\r?\n", mark)
            wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS", exit_code.end())
            proof = serial[mark:exit_code.start()].decode(errors="replace")
            task_receipts(proof, "work", [0], [0])
            lines = proof.splitlines()
            if (exit_code[1] != b"0" or
                    lines.count("[work] pre-existing initrd child preserved read-only PASS") != 1):
                raise RuntimeError("initrd collision test failed")
    return dict(initrd=digest, serialSha256=sha(dest/"serial.txt"))


def boot(disk, out, smp, bios, enabled, rounds):
    name = ("opensbi" if bios == "default" else "securesbi") + f"-smp{smp}" + ("" if enabled else "-base")
    dest = out / name
    dest.mkdir(exist_ok=True)
    seen, samples = set(), []
    with guest(disk, smp, bios, dest, None, native_pty=enabled, desktop_limits=enabled,
               exec_pool=enabled, work=enabled) as (uart, wait, serial):
        def sample():
            return resource_snapshot(uart, wait, serial, pooled=enabled, full=True)
        banner = boot_banner(serial, name, smp, bios)
        for _ in range(rounds):
            before, staged = sample(), {}
            if enabled:
                mark = len(serial)
                uart.sendall(b'f=/home/guest/Desktop/Work/shell.note; echo from Bash >"$f" && echo append >>"$f"; echo WRITE_STATUS=$?\n')
                hit = wait(rb"^WRITE_STATUS=(\d+)\r?\n", mark)
                if hit[1] != b"0":
                    raise RuntimeError("Bash redirect failed: "+name)
                wait(rb"bash-5\.3\$ ", hit.end())
                staged = sample()
            mark = len(serial)
            mode = b"--shell" if enabled else b"--disabled"
            uart.sendall(b"/tests/work "+mode+b"; echo WORK_STATUS=$?\n")
            hit = wait(rb"^WORK_STATUS=(\d+)\r?\n", mark, 45)
            if hit[1] != b"0":
                raise RuntimeError("Work guest failed: "+name)
            pids = check_probe(serial[mark:hit.start()].decode(errors="replace"), enabled)
            if seen.intersection(pids):
                raise RuntimeError("unexpected PID reuse")
            seen.update(pids)
            wait(rb"bash-5\.3\$ ", hit.end())
            samples.append(dict(pids=pids, **check_accounting(before, staged, sample(), enabled)))
        mark = len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS", mark)
    result = dict(case=name, firmware=banner, samples=samples, serialSha256=sha(dest / "serial.txt"))
    if not enabled:
        result["collision"] = collision(dest/"collision", smp, bios)
    print(name, "PASS", rounds, "rounds WORK", flush=True)
    return result


if __name__ == "__main__":
    run("work", boot)
