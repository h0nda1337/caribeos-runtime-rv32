#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""RV32 event loop over XNU wait channels with real signal delivery."""
from syllable_probe import headless_rounds, run, task_receipts


def check_probe(text):
    parent, child = task_receipts(text, "events", [31, 0], [0])
    records = [line for line in text.splitlines() if line.startswith("[events]")]
    if records != [
            "[events] counter semaphore overflow iov rollback PASS",
            "[events] epoll abi=16 data=8 level oneshot rollback dup reuse=48 PASS",
            "[events] timers mono realtime absolute interval disarm time32 time64 PASS",
            "[events] pwait pwait2 ppoll pselect deadlines mask PASS",
            "[events] masked SIGUSR1 EINTR handlers=3 restored PASS",
            f"[events] child={child} duplex=128 pipe HUP UNIX RDHUP exit=31 PASS",
            "[events] XNU descriptor waits PASS"]:
        raise RuntimeError("incomplete or out-of-order event checks")
    return [parent, child]


def check_accounting(before, after):
    for key in ("fd_refs", "ofds", "pipes", "process_live", "exec_arenas",
                "zombies", "image_frames", "image_free", "image_loans", "signal_frames"):
        if before.get(key) != after.get(key):
            raise RuntimeError("event resources not returned: " + key)

    def delta(key):
        return after[key] - before[key]
    # An external program launched by the interactive Bash uses one
    # additional pipe, independent of the pipe explicitly tested by duplex.
    if (delta("ofd_alloc") < 96 or delta("ofd_alloc") != delta("ofd_free") or
            delta("ofd_retain") + delta("ofd_alloc") != delta("ofd_release") or
            delta("pipe_alloc") != 2 or delta("pipe_release") != 2 or
            delta("pmap_created") != delta("pmap_destroyed") or
            delta("signal_delivered") != 3 or delta("signal_returned") != 3 or
            any(delta(key) != 2 for key in ("process_created", "process_exited",
                                             "process_removed", "process_reaped"))):
        raise RuntimeError("event descriptor, signal or task accounting mismatch")
    return {key: delta(key) for key in ("ofd_alloc", "ofd_free", "ofd_retain", "ofd_release",
                                       "signal_delivered", "signal_returned", "process_reaped")}


def boot(disk, out, smp, bios, enabled, rounds):
    return headless_rounds(disk, out, smp, bios, enabled, rounds,
                           programs=(("events", check_probe),),
                           accounting=check_accounting, label="EVENTS")


if __name__ == "__main__":
    run("events", boot)
