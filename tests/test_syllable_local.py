# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Reject partial UART receipts, wrong tasks and mismatched resource totals."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    gate = runpy.run_path(str(SCRIPTS/"test-syllable-local.py"))


def sample():
    lines = []
    def fork(child, parent, execve=False):
        lines.append(f"[linux-clone] real task/thread child pid={child} parent={parent} affinity=cpu0")
        lines.append(f"[linux-process] fork child pid={child} entered U-mode cpu=0")
        if execve:
            lines.append(f"[linux-exec] execve path=/tests/unix transactional commit pid={child} generation=1 ok PASS")

    def close(pid, code):
        lines.append(f"[linux] exit status={code}")
        lines.append(f"[linux-process] pid={pid} state=ZOMBIE closed-fds=3 mmap-pages=0")

    fork(3, 2, True)
    lines.extend([gate["BASIC"], "[unix] MSG_NOSIGNAL isolated SIGPIPE=1 PASS", gate["RING"], gate["EMFILE"]])
    fork(4, 3)
    close(4, 17)
    lines.append("[unix] child=4 poll pselect duplex=64 exit=17 PASS")
    fork(5, 3, True)
    close(5, 19)
    lines.extend(["[unix] exec=5 dup2 stdout CLOEXEC EOF exit=19 PASS",
                  "[unix] child backing pages returned PASS", gate["DONE"]])
    close(3, 0)
    return "\r\n".join(lines)+"\r\n"


class LocalReceipts(unittest.TestCase):
    def test_probe(self):
        text = sample()
        verify = gate["check_probe"]
        self.assertEqual(verify(text), [3, 4, 5])
        for before, after in (("pid=5", "pid=3"), ("cpu=0", "cpu=1"),
                              ("closed-fds=3", "closed-fds=5"), ("status=19", "status=0"),
                              ("duplex=64", "duplex=1"), ("SIGPIPE=1", "SIGPIPE=0"),
                              ("parent=3", "parent=2"), ("generation=1", "generation=2"),
                              ("EMFILE", "FAIL"), ("/tests/unix", "/bin/bash")):
            with self.subTest(before=before), self.assertRaises(RuntimeError):
                verify(text.replace(before, after))
        for invalid in (text+text, gate["DONE"], text+"panic(cpu", text+"[unix] missing"):
            with self.assertRaises(RuntimeError):
                verify(invalid)

    def test_ancillary(self):
        trace = sample().splitlines()
        lines = [line.replace("/tests/unix", "/tests/rights").replace("status=17", "status=23")
                 for line in trace if not line.startswith("[unix]") and "pid=5" not in line
                 and "status=19" not in line]
        lines[7:7] = [
            "[rights] sender=4 exited=23 independent fd numbers shared offset CLOEXEC PASS",
            "[rights] barrier peek duplicate partial receive control once PASS",
            "[rights] control short absent full-table one-slot pipe EOF PASS",
            "[rights] malformed rollback EFAULT retry cycle refusal PASS",
            "[rights] queue=8 x 8 drop read shutdown last-close PASS",
            "[rights] SCM_RIGHTS PASS",
        ]
        check = gate["check_rights"]
        receipt = "\n".join(lines)
        self.assertEqual(check(receipt), [3, 4])
        for before, after in (("sender=4", "sender=3"), ("status=23", "status=0"),
                              ("queue=8", "queue=0"), ("EOF", "FAIL"), ("pid=4", "pid=5")):
            with self.subTest(before=before), self.assertRaises(RuntimeError):
                check(receipt.replace(before, after))

    def test_release(self):
        check = gate["check_accounting"]
        totals = dict(ofd_alloc=102, ofd_free=102, ofd_retain=30, ofd_release=132,
                      pipe_alloc=1, pipe_release=1, pmap_created=5, pmap_destroyed=5,
                      process_created=5, process_removed=5, process_exited=5, process_reaped=5)
        baseline = dict.fromkeys(totals, 0)
        self.assertEqual(check(baseline, totals)["ofd_release"], 132)
        for key in (*totals, "fd_refs", "ofds", "pipes", "zombies", "image_loans"):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                check(baseline, {**totals, key: totals.get(key, 0)+1})
