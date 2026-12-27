#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Real Work events over inotify, poll and epoll in a private RV32 guest."""
from syllable_probe import headless_rounds, run, task_receipts


def check_probe(trace, enabled):
    pids = task_receipts(trace, "watch", [43, 0] if enabled else [0], [0])
    expected = [
        "[watch] flags mask dup split readv rollback cookie ignored oneshot PASS",
        "[watch] silent staging stale rollback publish replace unlink PASS",
        "[watch] guarded move remove stale no-clobber open-unlinked PASS",
        "[watch] overflow marker rescan coalescing recovery PASS",
        f"[watch] child={pids[1]} epoll blocking read last close reuse=48 PASS",
        "[watch] XNU Work directory events PASS",
    ] if enabled else ["[watch] no phantom initrd watch PASS"]
    if [line for line in trace.splitlines() if line.startswith("[watch]")] != expected:
        raise RuntimeError("missing or out-of-order notification receipts")
    return pids


def accounting(before, after, enabled):
    for key in ("work_nodes", "work_open", "work_bytes"):
        if any(sample.get(key) != (0 if enabled else None) for sample in (before, after)):
            raise RuntimeError("Work not empty or wrong mount: "+key)
    fields = ("fd_refs", "ofds", "process_live", "pipes", "exec_arenas", "zombies",
              "memfds", "memfd_pages", "memfd_views", "signal_frames")
    if enabled:
        fields += ("image_frames", "image_free", "image_loans")
    for key in fields:
        if key not in before or before[key] != after.get(key):
            raise RuntimeError("watch resources not returned: "+key)

    def delta(key):
        if key not in after or key not in before or after[key] < before[key]:
            raise RuntimeError("missing or regressed watch counter: "+key)
        return after[key] - before[key]

    if (delta("ofd_alloc") < (120 if enabled else 1) or delta("ofd_alloc") != delta("ofd_free") or
            delta("ofd_retain") + delta("ofd_alloc") != delta("ofd_release") or
            delta("pipe_alloc") != (2 if enabled else 1) or delta("pipe_alloc") != delta("pipe_release") or
            delta("pmap_created") != (3 if enabled else 2) or delta("pmap_created") != delta("pmap_destroyed") or
            any(delta("process_"+field) != (2 if enabled else 1)
                for field in ("created", "exited", "reaped", "removed"))):
        raise RuntimeError("unbalanced task, descriptor, pipe or VM counters")
    return {key: delta(key) for key in ("ofd_alloc", "ofd_free", "ofd_retain", "ofd_release",
                                        "pmap_created", "pipe_alloc", "process_reaped")}


def boot(disk, out, smp, bios, enabled, rounds):
    return headless_rounds(disk, out, smp, bios, enabled, rounds,
                           programs=(("watch", lambda text: check_probe(text, enabled)),),
                           accounting=lambda a,b: accounting(a,b,enabled), label="WATCH", work=enabled)


if __name__ == "__main__":
    run("watch", boot)
