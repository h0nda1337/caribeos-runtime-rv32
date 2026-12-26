# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Reject false event-loop receipts, not only failing exit codes."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    gate = runpy.run_path(str(SCRIPTS/"test-syllable-events.py"))

TRACE = """[linux-clone] real task/thread child pid=3 parent=2 affinity=cpu0
[linux-process] fork child pid=3 entered U-mode cpu=0
[linux-exec] execve path=/tests/events transactional commit pid=3 generation=1 ok PASS
[events] counter semaphore overflow iov rollback PASS
[events] epoll abi=16 data=8 level oneshot rollback dup reuse=48 PASS
[events] timers mono realtime absolute interval disarm time32 time64 PASS
[events] pwait pwait2 ppoll pselect deadlines mask PASS
[events] masked SIGUSR1 EINTR handlers=3 restored PASS
[linux-clone] real task/thread child pid=4 parent=3 affinity=cpu0
[linux-process] fork child pid=4 entered U-mode cpu=0
[linux] exit status=31
[linux-process] pid=4 state=ZOMBIE closed-fds=3 backing-pages=0
[events] child=4 duplex=128 pipe HUP UNIX RDHUP exit=31 PASS
[events] XNU descriptor waits PASS
[linux] exit status=0
[linux-process] pid=3 state=ZOMBIE closed-fds=3 backing-pages=0
"""


class EventReceipts(unittest.TestCase):
    def test_child_abi_and_signal_frames(self):
        check = gate["check_probe"]
        self.assertEqual(check(TRACE.replace("\n", "\r\n")), [3, 4])
        for old, new in (("abi=16", "abi=12"), ("data=8", "data=4"),
                         ("handlers=3", "handlers=0"), ("child=4", "child=3"),
                         ("duplex=128", "duplex=127"), ("cpu=0", "cpu=1"),
                         ("status=31", "status=0"), ("parent=3", "parent=2")):
            with self.subTest(old=old), self.assertRaises(RuntimeError):
                check(TRACE.replace(old, new))
        for bad in (TRACE*2, TRACE+"panic(cpu 0)", TRACE+"[events] FAIL"):
            with self.assertRaises(RuntimeError):
                check(bad)

    def test_no_lost_references_or_signals(self):
        check = gate["check_accounting"]
        after = dict(ofd_alloc=117, ofd_free=117, ofd_retain=22, ofd_release=139,
                     signal_delivered=3, signal_returned=3, signal_frames=0,
                     process_created=2, process_removed=2, process_exited=2, process_reaped=2,
                     pmap_created=3, pmap_destroyed=3, pipe_alloc=2, pipe_release=2)
        before = dict.fromkeys(after, 0)
        self.assertEqual(check(before, after)["signal_returned"], 3)
        for key, value in after.items():
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                check(before, {**after, key: value+1})
