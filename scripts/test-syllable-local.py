#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Local transport over real XNU tasks, checked independently of the desktop."""
from syllable_probe import headless_rounds, run, task_receipts

BASIC = "[unix] stream flags peercred fstat procfd dup peek half-close PASS"
RING = "[unix] backpressure=8192 wrap iovec rollback shutdown PASS"
EMFILE = "[unix] EMFILE rollback=32 recycle=32 PASS"
DONE = "[unix] local IPC PASS"


def check_probe(text):
    probe, peer, other = task_receipts(text, "unix", [17, 19, 0], [0, 2])
    records = [line for line in text.splitlines() if line.startswith("[unix]")]
    if records != [BASIC, "[unix] MSG_NOSIGNAL isolated SIGPIPE=1 PASS",
                   RING, EMFILE,
                   f"[unix] child={peer} poll pselect duplex=64 exit=17 PASS",
                   f"[unix] exec={other} dup2 stdout CLOEXEC EOF exit=19 PASS",
                   "[unix] child backing pages returned PASS", DONE]:
        raise RuntimeError("missing or out-of-order local socket check")
    return [probe, peer, other]


def check_rights(text):
    probe, sender = task_receipts(text, "rights", [23, 0], [0])
    records = [line for line in text.splitlines() if line.startswith("[rights]")]
    if records != [
            f"[rights] sender={sender} exited=23 independent fd numbers shared offset CLOEXEC PASS",
            "[rights] barrier peek duplicate partial receive control once PASS",
            "[rights] control short absent full-table one-slot pipe EOF PASS",
            "[rights] malformed rollback EFAULT retry cycle refusal PASS",
            "[rights] queue=8 x 8 drop read shutdown last-close PASS",
            "[rights] SCM_RIGHTS PASS"]:
        raise RuntimeError("missing or out-of-order ancillary data check")
    return [probe, sender]


def check_accounting(before, after):
    for key in ("fd_refs", "ofds", "pipes", "process_live", "exec_arenas",
                "zombies", "image_frames", "image_free", "image_loans"):
        if before.get(key) != after.get(key):
            raise RuntimeError("resource not returned: " + key)
    def delta(key):
        return after[key] - before[key]
    if (delta("ofd_alloc") < 96 or delta("ofd_alloc") != delta("ofd_free") or
            delta("ofd_retain") + delta("ofd_alloc") != delta("ofd_release") or
            delta("pipe_alloc") != delta("pipe_release") or
            delta("pmap_created") != delta("pmap_destroyed") or
            delta("process_exited") != 5 or delta("process_removed") != 5 or
            delta("process_created") != 5 or delta("process_reaped") != 5):
        raise RuntimeError("local descriptor or process accounting mismatch")
    return {k: delta(k) for k in ("ofd_alloc", "ofd_free", "ofd_retain", "ofd_release",
                                  "pipe_alloc", "pipe_release", "process_reaped")}


def boot(disk, out, smp, bios, enabled, rounds):
    return headless_rounds(disk, out, smp, bios, enabled, rounds,
                           programs=(("unix", check_probe), ("rights", check_rights)),
                           accounting=check_accounting, label="UNIX")


if __name__ == "__main__":
    run("local", boot)
