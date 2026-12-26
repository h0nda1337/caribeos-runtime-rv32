# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Negative controls for guest output filtering and ABI measurements."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    gate=runpy.run_path(str(SCRIPTS/"test-syllable-tools.py"))
verify_abi=gate["verify_abi"]
output=gate["output"]


class DesktopToolTests(unittest.TestCase):
    def test_abi(self):
        ok="\r\n".join(["[tools-abi] cwd openat stat root dot parent long-path console PASS",
                        "[tools-abi] vm pages=5555 private=48 live=3",
                        "[tools-abi] vm pages=5555 private=80 live=3",
                        "[tools-abi] vm pages=5555 private=48 live=3",
                        "[tools-abi] sysinfo meminfo private pages +32 -32 PASS"])
        self.assertEqual([s["privatePages"] for s in verify_abi(ok)],[48,80,48])
        for a,b in (("5555","0"),("5555","65536"),("80","79"),("48","49"),("live=3","live=4"),
                    ("console PASS","console"),("sysinfo","skip")):
            with self.subTest(value=b), self.assertRaises(RuntimeError):
                verify_abi(ok.replace(a,b,1))
        for extra in (ok,"[tools-abi] FAIL","[tools-abi] vm pages=bad"):
            with self.assertRaises(RuntimeError): verify_abi(ok+"\r\n"+extra)

    def test_output(self):
        trace=("bash-5.3$ wc -l /usr\r<lib/caribe.note; echo TOOL_STATUS=$?\r\n"
               "[linux-process] pid=3 scheduled cpu=0\r\n"
               "wc -l /usr/lib/caribe.note\r\n[unexpected]\r\n[linux] exit signal=2\r\n"
               "[linux] exit status=0\r\n")
        self.assertEqual(output(trace),["wc -l /usr/lib/caribe.note","[unexpected]","[linux] exit signal=2"])
        redraw=trace.replace("STATUS=$?","STATUS=$?   \x08\x08\x08")
        self.assertEqual(output(redraw),output(trace))
        with self.assertRaises(RuntimeError): output(redraw.replace("\x08","9"))
        with self.assertRaises(RuntimeError): output(trace.replace("STATUS","OTHER"))
