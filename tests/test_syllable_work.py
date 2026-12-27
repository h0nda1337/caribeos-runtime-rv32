# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Reject incomplete Work mount, lifetime or interprocess receipts."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    gate = runpy.run_path(str(SCRIPTS/"test-syllable-work.py"))

START = """[linux-clone] real task/thread child pid=3 parent=2 affinity=cpu0
[linux-process] fork child pid=3 entered U-mode cpu=0
[linux-exec] execve path=/tests/work transactional commit pid=3 generation=1 ok PASS
"""
END = """[linux] exit status=0
[linux-process] pid=3 state=ZOMBIE closed-fds=3 backing-pages=0
"""
TRACE = START + """[work] Bash redirect append and independent reader PASS
[work] opt-in Work root noexec names initrd protected PASS
[work] openat umask dup append iov rollback seek sparse truncate sync PASS
[work] rename replace old OFD readlink deleted final close PASS
[work] unnamed publish create-only stale conflict rollback PASS
[work] EMFILE rollback slots=16 ENOSPC enumeration reclaim PASS
[work] shared directory cursor small buffer holes rewind PASS
[linux-clone] real task/thread child pid=4 parent=3 affinity=cpu0
[linux-process] fork child pid=4 entered U-mode cpu=0
[linux-exec] execve path=/tests/work transactional commit pid=4 generation=1 ok PASS
[linux] exit status=37
[linux-process] pid=4 state=ZOMBIE closed-fds=3 backing-pages=0
[work] child=4 exec CLOEXEC append=512 contiguous ordered PASS
[linux-clone] real task/thread child pid=5 parent=3 affinity=cpu0
[linux-process] fork child pid=5 entered U-mode cpu=0
[linux] exit status=39
[linux-process] pid=5 state=ZOMBIE closed-fds=3 backing-pages=0
[work] child=5 rename=64 distinct snapshots PASS
[work] XNU volatile documents PASS
""" + END


class WorkReceipts(unittest.TestCase):
    def test_disabled_is_not_a_writable_mount(self):
        off = START + "[work] disabled mount absent initrd protected PASS\n" + END
        check = gate["check_probe"]
        self.assertEqual(check(off, False), [3])
        with self.assertRaises(RuntimeError):
            check(off, True)
        with self.assertRaises(RuntimeError):
            check(TRACE, False)

    def test_guest_proofs(self):
        check = gate["check_probe"]
        self.assertEqual(check(TRACE.replace("\n", "\r\n"), True), [3, 4, 5])
        for old, new in (("append=512", "append=511"), ("child=4", "child=3"),
                         ("status=37", "status=0"), ("pid=4 generation=1", "pid=4 generation=2"),
                         ("EMFILE", "ignored"), ("initrd protected", "initrd modified"),
                         ("cpu=0", "cpu=1"), ("closed-fds=3", "closed-fds=4")):
            with self.subTest(old=old), self.assertRaises(RuntimeError):
                check(TRACE.replace(old, new, 1), True)

    def test_storage_and_process_accounting(self):
        check = gate["check_accounting"]
        after = dict(ofd_alloc=280, ofd_free=280, ofd_retain=33, ofd_release=313,
                     ofds=0, fd_refs=0, work_nodes=0, work_open=0, work_bytes=0,
                     process_created=3, process_removed=3, process_exited=3, process_reaped=3,
                     pipe_alloc=3, pipe_release=3,
                     pmap_created=3, pmap_destroyed=3, pipes=0, memfds=0, memfd_pages=0)
        before = dict.fromkeys(after, 0)
        staged = dict(work_nodes=1, work_open=0, work_bytes=17)
        self.assertEqual(check(before, staged, after, True)["process_reaped"], 3)
        for key, value in after.items():
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                check(before, staged, {**after, key: value+1}, True)
        for key in staged:
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                check(before, {**staged, key: None}, after, True)
        with self.assertRaises(RuntimeError):
            check(before, {}, after, False)
