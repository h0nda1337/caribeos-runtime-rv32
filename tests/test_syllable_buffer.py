# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""A clean GUI screenshot alone does not demonstrate private frame ownership."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    gate=runpy.run_path(str(SCRIPTS/"test-syllable-buffer.py"))

START="""[linux-clone] real task/thread child pid=3 parent=2 affinity=cpu0
[linux-process] fork child pid=3 entered U-mode cpu=0
[linux-exec] execve path=/tests/buffer transactional commit pid=3 generation=1 ok PASS
"""
END="""[linux] exit status=0
[linux-process] pid=3 state=ZOMBIE closed-fds=3 backing-pages=0
"""
ARENA="[backbuffer] anonymous pages={} exhaustion, unique frames and zeroed hole PASS\n"
TRACE=START+ARENA.format(384)+"""[linux-clone] real task/thread child pid=4 parent=3 affinity=cpu0
[linux-process] fork child pid=4 entered U-mode cpu=0
[backbuffer] public peer roundtrip, private clone denied, stale release denied PASS
[backbuffer] eight private views, 512-page maximum, exhaustion and recycle PASS
[linux] exit status=23
[linux-process] pid=4 state=ZOMBIE closed-fds=3 backing-pages=44
[backbuffer] server=4 exit=23 allocated=1032 released=1032 live=0 PASS
"""+END


class BufferEvidence(unittest.TestCase):
    def test_ownership_and_exit(self):
        check=gate["check_probe"]
        self.assertEqual(check(TRACE,True),[3,4])
        base=START+ARENA.format(256)+"[backbuffer] unavailable without native-desktop PASS\n"+END
        self.assertEqual(check(base,False),[3])
        with self.assertRaises(RuntimeError):
            check(base,True)
        for a,b in (("server=4","server=3"),("status=23","status=0"),("clone denied","clone allowed"),
                    ("live=0","live=1"),("released=1032","released=1031"),("exhaustion","skipped"),
                    ("pages=384","pages=256"),("parent=3","parent=2"),("cpu=0","cpu=1")):
            with self.subTest(field=a),self.assertRaises(RuntimeError):
                check(TRACE.replace(a,b,1),True)

    def test_balance(self):
        check=gate["accounting"]
        delta=dict(process_removed=2,process_created=2,process_exited=2,process_reaped=2,
                   pmap_created=3,pmap_destroyed=3,pipe_alloc=2,pipe_release=2,pt_alloc=17,pt_free=17,
                   ofd_alloc=5,ofd_free=5,ofd_retain=6,ofd_release=11,backing_alloc=200,backing_free=200)
        start=dict.fromkeys(delta,0)
        start.update(fd_refs=8,ofds=4,pipes=0,process_live=2,zombies=0,exec_arenas=2,
                     user_pages=48,image_frames=256,image_free=3712,image_loans=0)
        end={**start,**delta}
        check(start,end,True)
        check(start,{**end,"user_pages":47,"backing_free":201},True)
        for k in end:
            with self.subTest(field=k), self.assertRaises(RuntimeError):
                check(start,{**end,k:end[k]+1},True)


if __name__=="__main__":
    unittest.main()
