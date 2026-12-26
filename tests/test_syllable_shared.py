# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Check negative receipts independently of the per-boot scanout checks."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    gate = runpy.run_path(str(SCRIPTS/"test-syllable-shared.py"))


def probe():
    lines = []
    def fork(pid, parent, images):
        lines.extend([f"[linux-clone] real task/thread child pid={pid} parent={parent} affinity=cpu0",
                      f"[linux-process] fork child pid={pid} entered U-mode cpu=0"])
        for i in range(images):
            lines.append(f"[linux-exec] execve path=/tests/memfd transactional commit pid={pid} generation={i+1} ok PASS")

    def close(pid, code):
        lines.extend([f"[linux] exit status={code}",
                      f"[linux-process] pid={pid} state=ZOMBIE closed-fds=3 backing-pages=0"])

    fork(3, 2, 1)
    lines.extend(["[memfd] create truncate stat seek sparse vectors zero-fill PASS",
                  "[memfd] shrink grow future-write write seal close-before-unmap PASS"])
    fork(4, 3, 0)
    close(4, 11)
    lines.append("[memfd] fork=4 offset=4096 split inherit child writes exit=11 PASS")
    fork(5, 3, 2)
    close(5, 29)
    lines.extend(["[memfd] XRGB8888 800x600 child frame presented PASS",
                  "[memfd] peer=5 exec twice SCM_RIGHTS pages=469 turns=128 exit=29 PASS",
                  "[memfd] pool=1024 exhaustion rollback zero-on-reuse PASS", "[memfd] shared Sv32 PASS"])
    close(3, 0)
    return "\r\n".join(lines)+"\r\n"


class SharedMemory(unittest.TestCase):
    def test_peer(self):
        text = probe()
        check = gate["check_probe"]
        self.assertEqual(check(text), [3, 4, 5])
        for old, new in (("generation=2", "generation=1"), ("pid=4", "pid=5"),
                         ("peer=5", "peer=4"), ("cpu=0", "cpu=1"), ("4096", "1"),
                         ("pages=469", "pages=0"), ("turns=128", "turns=1"),
                         ("status=29", "status=0"), ("800x600", "600x800")):
            with self.subTest(old=old), self.assertRaises(RuntimeError):
                check(text.replace(old, new))

    def test_native_negative_case_is_required_only_once(self):
        check = gate["check_areas"]
        fail = ("[linux-fork] fork setup FAIL stage=shared-area-inherit kr=6 "
                "cloned=0 child-pages=0 dst-resident=0 dst-pt-pages=1")
        lines = [f"[native-area-gate-{k}] check rounds=10000 PASS" for k in "ABCDE"]
        lines.insert(1, fail)
        text = "\n".join([*lines, "[native-area] gates A-E PASS; real shared Sv32 pages"])
        check(text)
        for invalid in (text.replace(fail, ""), text.replace("kr=6", "kr=1"),
                        text+"\n"+fail, text.replace("gate-E", "gate-A"), text+"\nFAIL"):
            with self.assertRaises(RuntimeError):
                check(invalid)

    def test_resources(self):
        check = gate["check_release"]
        totals = dict(process_created=3, process_exited=3, process_reaped=3, process_removed=3,
                      ofd_alloc=22, ofd_free=22, ofd_retain=8, ofd_release=30,
                      memfds=0, memfd_views=0, memfd_pages=0, pipe_alloc=2, pipe_release=2,
                      pmap_created=6, pmap_destroyed=6)
        empty = dict.fromkeys(totals, 0)
        check(empty, totals)
        for k in totals:
            with self.subTest(k=k), self.assertRaises(RuntimeError):
                check(empty, {**totals, k: totals[k]+1})

    def test_frame_depends_on_peer(self):
        rgb = gate["expected_rgb"]
        self.assertEqual(rgb(None), "c4b448dbadefe5e0e349753bdd76448dd9331f06f042a833c15d0c893cc380d5")
        self.assertEqual(rgb(5), "3a45b1f0c58f99da680d020cda6fc0f6c76aa3033519196f0c72bcb7c4ffd26a")
        self.assertNotEqual(rgb(5), rgb(8))
