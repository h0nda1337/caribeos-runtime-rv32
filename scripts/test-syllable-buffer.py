#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Exercise private Mach raster lifetimes with a real AppServer endpoint and peer."""
from syllable_probe import headless_rounds, run, task_receipts


def check_probe(trace,enabled):
    pids=task_receipts(trace,"buffer",[23,0] if enabled else [0],[0])
    expected=[
        "[backbuffer] public peer roundtrip, private clone denied, stale release denied PASS",
        "[backbuffer] eight private views, 512-page maximum, exhaustion and recycle PASS",
        f"[backbuffer] server={pids[1]} exit=23 allocated=1032 released=1032 live=0 PASS",
    ] if enabled else ["[backbuffer] unavailable without native-desktop PASS"]
    pages=384 if enabled else 256
    expected.insert(0,f"[backbuffer] anonymous pages={pages} exhaustion, unique frames and zeroed hole PASS")
    if [line for line in trace.splitlines() if line.startswith("[backbuffer]")]!=expected:
        raise RuntimeError("backbuffer ownership or cleanup mismatch")
    return pids


def accounting(before,after,enabled):
    fields=("fd_refs","ofds","pipes","process_live","zombies","exec_arenas")
    if enabled: fields+=("image_frames","image_free","image_loans")
    if any(key not in before or before[key]!=after.get(key) for key in fields):
        raise RuntimeError("private buffer process resources did not return")

    def delta(key):
        value=after[key]-before[key]
        if value<0: raise RuntimeError("regressed "+key)
        return value

    # The interactive outer Bash can grow or release a page for history or
    # /proc text. Account for every private page, independently of Mach rasters.
    user_delta=after["user_pages"]-before["user_pages"]
    if (any(delta("process_"+key)!=(2 if enabled else 1) for key in ("created","removed","exited","reaped")) or
            delta("pmap_created")!=(3 if enabled else 2) or delta("pmap_destroyed")!=delta("pmap_created") or
            delta("pipe_alloc")!=(2 if enabled else 1) or delta("pipe_release")!=delta("pipe_alloc") or
            not delta("pt_alloc") or delta("pt_alloc")!=delta("pt_free") or
            delta("ofd_alloc")!=delta("ofd_free") or delta("ofd_alloc")+delta("ofd_retain")!=delta("ofd_release") or
            not delta("backing_alloc") or abs(user_delta)>1 or
            delta("backing_alloc")-delta("backing_free")!=user_delta):
        raise RuntimeError("unbalanced raster task or VM lifetime")
    return {key:delta(key) for key in ("process_reaped","pmap_destroyed","pt_free","backing_free","ofd_free")}


def boot(disk,out,smp,bios,enabled,rounds):
    return headless_rounds(disk,out,smp,bios,enabled,rounds,programs=(("buffer",lambda t: check_probe(t,enabled)),),
                           accounting=lambda a,b: accounting(a,b,enabled),label="BUFFER",native_surfaces=True)


if __name__=="__main__":
    run("buffer",boot)
