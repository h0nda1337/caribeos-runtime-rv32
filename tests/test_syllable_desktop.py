# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Synthetic receipt parser tests, not evidence of a running GUI."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    receipt=runpy.run_path(str(SCRIPTS/"test-syllable-desktop.py"))["session_receipt"]


def lifecycle():
    lines=["OpenSBI v1.9-securesbi", "dual-processor kernel scheduler and RV32A locks PASS",
           "HFS+ native boot via virtio-blk","MMU Sv32","config=read-only-initrd; pid=4",
           "[AppServer] native request port 66 ready","[session] verified AppServer pid=5 port=66",
           "[session] registered Desktop pid=6"]
    for image,pid,gen in (("caribe-session",4,1),("SyllableSession",4,2),
                          ("appserver",5,1),("Desktop",6,1),("FileBrowser",7,1)):
        lines.append(f"[linux-exec] execve path=/bin/{image} transactional commit pid={pid} generation={gen} type=EXEC PASS")
        if pid==4: continue
        name="AppServer" if pid==5 else image
        lines.extend([f"child pid={pid} parent=4 affinity=cpu0",f"fork child pid={pid} entered U-mode cpu=0",
                      f"[session] started {name} pid={pid}",f"[session] reaped {name} pid={pid} exit=0"])
        if pid!=5: lines.append(f"[AppServer] joined app worker owner={pid}")
    for entry in ("CaribeOS","Documents"):
        lines.append(f"[Desktop] entry generation=1 type=d name={entry}")
    for entry in ("os-release","caribe-release"):
        lines.append(f"[FileBrowser] entry generation=1 type=f name={entry}")
    lines.extend(["[Desktop] window worker joined PASS",
                  "[FileBrowser] window worker joined and shared areas released PASS",
                  "[session] all clients reaped, shared areas back to baseline PASS",
                  "[AppServer] request port closed","Bash exited status=0 and PID1 reaped PID2 PASS"])
    return "\r\n".join(lines).encode()


class DesktopGuards(unittest.TestCase):
    def test_distinct_children_and_same_selector_pid(self):
        self.assertEqual(receipt(lifecycle(),2,True)["pids"],
                         dict(SyllableSession=4,AppServer=5,Desktop=6,FileBrowser=7))

    def test_incomplete_or_misattributed_logs_cannot_pass(self):
        trace=lifecycle()
        for old,new in ((b"owner=7",b"owner=77"),(b"port=66",b"port=660"),(b"pid=6 exit=0",b"pid=6 exit=4"),
                        (b"generation=2",b"generation=1"),(b"affinity=cpu0",b"affinity=cpu1"),
                        (b"dual-processor",b"missing"),(b"caribe-release",b"stale"),
                        (b"shared areas back",b"not back")):
            with self.subTest(marker=old),self.assertRaises(RuntimeError):
                receipt(trace.replace(old,new),2,True)
        with self.assertRaises(RuntimeError):
            receipt(trace,2,False)
        with self.assertRaises(RuntimeError):
            receipt(trace+b"\n[AppServer] rejected render",2,True)
