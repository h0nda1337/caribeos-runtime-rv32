# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Check guest receipts independently of the inotify implementation."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    gate = runpy.run_path(str(SCRIPTS/"test-syllable-watch.py"))

START = """[linux-clone] real task/thread child pid=3 parent=2 affinity=cpu0
[linux-process] fork child pid=3 entered U-mode cpu=0
[linux-exec] execve path=/tests/watch transactional commit pid=3 generation=1 ok PASS
"""
END = """[linux] exit status=0
[linux-process] pid=3 state=ZOMBIE closed-fds=3 backing-pages=0
"""
TRACE = START + """[watch] flags mask dup split readv rollback cookie ignored oneshot PASS
[watch] silent staging stale rollback publish replace unlink PASS
[watch] guarded move remove stale no-clobber open-unlinked PASS
[watch] overflow marker rescan coalescing recovery PASS
[linux-clone] real task/thread child pid=4 parent=3 affinity=cpu0
[linux-process] fork child pid=4 entered U-mode cpu=0
[linux] exit status=43
[linux-process] pid=4 state=ZOMBIE closed-fds=3 backing-pages=0
[watch] child=4 epoll blocking read last close reuse=48 PASS
[watch] XNU Work directory events PASS
""" + END


class WatchEvidence(unittest.TestCase):
    def test_events_and_task_identity(self):
        check = gate["check_probe"]
        self.assertEqual(check(TRACE, True), [3, 4])
        base = START + "[watch] no phantom initrd watch PASS\n" + END
        self.assertEqual(check(base, False), [3])
        with self.assertRaises(RuntimeError):
            check(base, True)
        for old, new in (("overflow", "skipped"), ("[watch] child=4", "[watch] child=7"),
                         ("status=43", "status=0"), ("reuse=48", "reuse=1"),
                         ("cpu=0", "cpu=1"), ("rollback", "incomplete"), ("no-clobber","overwrite"),
                         ("closed-fds=3", "closed-fds=4"), ("parent=3", "parent=2")):
            with self.subTest(old=old), self.assertRaises(RuntimeError):
                check(TRACE.replace(old, new, 1), True)

    def test_last_close_and_ownership(self):
        check = gate["accounting"]
        after = dict(ofd_alloc=127, ofd_free=127, ofd_retain=18, ofd_release=145,
                     ofds=0, fd_refs=0, work_nodes=0, work_open=0, work_bytes=0,
                     process_created=2, process_removed=2, process_exited=2, process_reaped=2,
                     pipe_alloc=2, pipe_release=2, pmap_created=3, pmap_destroyed=3, pipes=0,
                     memfds=0, memfd_pages=0, memfd_views=0, image_frames=0, image_free=0,
                     image_loans=0, signal_frames=0, process_live=0, exec_arenas=0, zombies=0)
        before = dict.fromkeys(after, 0)
        self.assertEqual(check(before, after, True)["ofd_free"], 127)
        for key, value in after.items():
            with self.subTest(leak=key), self.assertRaises(RuntimeError):
                check(before, {**after, key: value+1}, True)
            with self.subTest(missing=key), self.assertRaises(RuntimeError):
                check({k:v for k,v in before.items() if k != key},
                      {k:v for k,v in after.items() if k != key}, True)
        with self.assertRaises(RuntimeError):
            check(before, after, False)
