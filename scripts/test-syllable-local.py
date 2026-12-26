#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Local transport over real XNU tasks, checked independently of the desktop."""
import re
from syllable_apps import sha
from syllable_probe import boot_banner, resource_snapshot, run
from syllable_session import guest

BASIC = "[unix] stream flags peercred fstat procfd dup peek half-close PASS"
RING = "[unix] backpressure=8192 wrap iovec rollback shutdown PASS"
EMFILE = "[unix] EMFILE rollback=32 recycle=32 PASS"
DONE = "[unix] local IPC PASS"


def check_probe(text):
    records = [line for line in text.splitlines() if line.startswith("[unix]")]
    forks = [(int(c), int(p)) for c, p in re.findall(
        r"^\[linux-clone\] real task/thread child pid=(\d+) parent=(\d+) affinity=cpu0\r?$", text, re.M)]
    execs = [int(pid) for pid in re.findall(
        r"^\[linux-exec\] execve path=/tests/unix transactional commit pid=(\d+) generation=1 .* PASS\r?$",
        text, re.M)]
    exits = [int(v) for v in re.findall(r"^\[linux\] exit status=(\d+)\r?$", text, re.M)]
    users = [int(pid) for pid in re.findall(
        r"^\[linux-process\] fork child pid=(\d+) entered U-mode cpu=0\r?$", text, re.M)]
    closed = [int(pid) for pid in re.findall(
        r"^\[linux-process\] pid=(\d+) state=ZOMBIE closed-fds=3 ", text, re.M)]
    if re.search(r"panic\(cpu|fatal user signal|unexpected trap|FAIL", text):
        raise RuntimeError("local IPC guest fault")
    if len(forks) != 3 or len({c for c, _ in forks}) != 3:
        raise RuntimeError("missing independent child tasks")
    (probe, parent), (peer, p1), (other, p2) = forks
    if (parent != 2 or min(probe, peer, other) <= 2 or p1 != probe or p2 != probe or
            users != [probe, peer, other] or closed != [peer, other, probe] or
            execs != [probe, other] or exits != [17, 19, 0]):
        raise RuntimeError("incorrect parent, exec or exit status")
    if records != [BASIC, "[unix] MSG_NOSIGNAL isolated SIGPIPE=1 PASS",
                   RING, EMFILE,
                   f"[unix] child={peer} poll pselect duplex=64 exit=17 PASS",
                   f"[unix] exec={other} dup2 stdout CLOEXEC EOF exit=19 PASS",
                   "[unix] child backing pages returned PASS", DONE]:
        raise RuntimeError("missing or out-of-order local socket check")
    return [probe, peer, other]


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
            delta("process_exited") != 3 or delta("process_removed") != 3 or
            delta("process_created") != 3 or delta("process_reaped") != 3):
        raise RuntimeError("local descriptor or process accounting mismatch")
    return {k: delta(k) for k in ("ofd_alloc", "ofd_free", "ofd_retain", "ofd_release",
                                  "pipe_alloc", "pipe_release", "process_reaped")}


def boot(disk, out, smp, bios, enabled, rounds):
    name = ("opensbi" if bios == "default" else "securesbi") + f"-smp{smp}" + ("" if enabled else "-base")
    dest = out / name
    dest.mkdir(exist_ok=True)
    seen, samples = set(), []
    with guest(disk, smp, bios, dest, None, native_pty=enabled, desktop_limits=enabled,
               exec_pool=enabled) as (uart, wait, serial):
        banner = boot_banner(serial, name, smp, bios)
        for _ in range(rounds):
            before = resource_snapshot(uart, wait, serial, pooled=enabled, full=True)
            mark = len(serial)
            uart.sendall(b"/tests/unix; echo UNIX_STATUS=$?\n")
            result = wait(rb"^UNIX_STATUS=(\d+)\r?\n", mark, 45)
            if result[1] != b"0":
                raise RuntimeError("local socket probe failed: " + name)
            pids = check_probe(serial[mark:result.start()].decode(errors="replace"))
            if seen.intersection(pids):
                raise RuntimeError("unexpected PID reuse")
            seen.update(pids)
            wait(rb"bash-5\.3\$ ", result.end())
            after = resource_snapshot(uart, wait, serial, pooled=enabled, full=True)
            samples.append(dict(pids=pids, **check_accounting(before, after)))
        mark = len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS", mark)
    print(name, "PASS", rounds, "rounds", 64 * rounds, "exchanges", flush=True)
    return dict(case=name, firmware=banner, samples=samples, serialSha256=sha(dest / "serial.txt"))


if __name__ == "__main__":
    run("local", boot)
