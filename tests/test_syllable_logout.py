# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Require the same editor from the first veto through the clean quit."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    import syllable_logout as logout

TRACE="""[menu] opened by application controller
[menu] window worker joined PASS
[Dock] dispatched action=43534544 after menu join
[menu] opened by application controller
[menu] window worker joined PASS
[Dock] dispatched action=43534c47 after menu join
[session] logout requested by Dock pid=5
[session] logout review editor=10 ticket=1
[session] logout cancelled editor=10 ticket=1
[menu] opened by application controller
[menu] window worker joined PASS
[Dock] dispatched action=43534c47 after menu join
[session] logout requested by Dock pid=5
[session] logout review editor=10 ticket=2
[session] logout cancelled editor=10 ticket=2
[AEdit] publish pid=10 name=story.txt bytes=20 replace=0 error=0
[menu] opened by application controller
[menu] window worker joined PASS
[Dock] dispatched action=43534c47 after menu join
[session] logout requested by Dock pid=5
[session] logout review editor=10 ticket=3
[session] logout approved editor=10 ticket=3
[session] stop AEdit pid=10 via M_QUIT
[session] reaped AEdit pid=10 exit=0
"""


class LogoutTests(unittest.TestCase):
    def test_dirty_naming_and_clean(self):
        pids={"AEdit":10,"Dock":5}
        logout.receipts(TRACE,pids)
        for old,new in (("ticket=2","ticket=1"),("ticket=3","ticket=2"),
                        ("cancelled","approved"),("approved","expired"),
                        ("editor=10","editor=11"),("Dock pid=5","Dock pid=10"),
                        ("story.txt","story"),("bytes=20","bytes=0"),
                        ("43534c47","43534544"),("exit=0","exit=1")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                logout.receipts(TRACE.replace(old,new,1),pids)
        with self.assertRaises(RuntimeError):
            logout.receipts(TRACE+TRACE,pids)

    def test_cancel_restores_dirty_editor(self):
        expected=json.loads(logout.ORACLE.read_text())["sha256"]
        def check():
            logout.check_scanouts({k:{"rgb":v} for k,v in expected.items()},expected)
        check()
        expected["back"]=expected["saved"]
        with self.assertRaises(RuntimeError):
            check()
