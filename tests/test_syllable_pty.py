# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Negative tests for PTY acceptance receipts. No guest output is generated here."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    gate=runpy.run_path(str(SCRIPTS/"test-syllable-pty.py"))

check=gate["check_probe"]
OFF=gate["OFF"]+"\r\n"
OK="\r\n".join(["[pty] getdents ptmx pts relative slave inode PASS",gate["DISCIPLINE"],
                "[pty] ttyname typeahead NOW DRAIN FLUSH raw boundary EOF ring=2048 PASS",
                "[pty] poll VTIME and interbyte VMIN deadlines PASS",
                "[pty] SIGWINCH pselect blocking-read foreground signal=2 PASS",
                "[pty] SIGWINCH pselect blocking-read foreground signal=1 PASS",
                "[linux-exec] execve path=/bin/bash transactional commit pid=6 generation=1 type=EXEC PASS",
                "[linux] exit status=7",
                "[pty] interactive GNU Bash 5.3.5 pid=6 sid=pgid=child arithmetic=42 exit=7 PASS",
                gate["DISCIPLINE"],"[pty] reopened fresh pair, returned to UART PASS",""])


class PtyReceipts(unittest.TestCase):
    def test_two_distinct_profiles(self):
        self.assertIsNone(check(OFF,False))
        self.assertEqual(check(OK,True),6)
        for text,enabled in ((OFF,True),(OK,False),(OFF+OFF,False),(OK+OK,True)):
            with self.assertRaises(RuntimeError): check(text,enabled)

    def test_no_serial_payload_or_fault(self):
        for marker in ("PTY> ","XNU-5.3.5","panic(cpu","unexpected trap","fatal user signal"):
            with self.assertRaises(RuntimeError): check(OK+marker,True)

    def test_strict_shell_and_line_discipline(self):
        for a,b in (("pid=6 generation","pid=9 generation"),("pid=6","pid=2"),("status=7","status=0"),
                    ("generation=1","generation=2"),("arithmetic=42","arithmetic=41"),
                    ("signal=2","signal=1"),("signal=1","signal=2"),("VTIME","missing"),
                    ("typeahead","missing"),("inode","missing"),("UART-isolated","missing"),("reopened","failure")):
            with self.subTest(marker=a), self.assertRaises(RuntimeError):
                check(OK.replace(a,b),True)
