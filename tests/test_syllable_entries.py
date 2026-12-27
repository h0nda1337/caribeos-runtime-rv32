# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""The entry gate requires native conflicts, events and complete repaints."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    import syllable_entries as entries

TRACE="""[FileBrowser] watch armed generation=1
[FileBrowser] entry generation=1 type=f name=one.txt
[FileBrowser] entry generation=1 type=f name=two.txt
[FileBrowser] layout generation=1 path=/home/guest/Desktop/Work icons=2 error=0
[FileBrowser] move source=one.txt target=two.txt error=17
[FileBrowser] move source=one.txt target=first.txt error=0
[FileBrowser] watch changed generation=1 records=2 overflow=0
[FileBrowser] entry generation=2 type=f name=first.txt
[FileBrowser] entry generation=2 type=f name=two.txt
[FileBrowser] layout generation=2 path=/home/guest/Desktop/Work icons=2 error=0
[menu] opened by application controller
[menu] window worker joined PASS
[FileBrowser] version generation=2 inode=41 bytes=9
[FileBrowser] remove source=first.txt target=- error=116
[FileBrowser] entry generation=3 type=f name=first.txt
[FileBrowser] entry generation=3 type=f name=two.txt
[FileBrowser] layout generation=3 path=/home/guest/Desktop/Work icons=2 error=0
[menu] opened by application controller
[menu] window worker joined PASS
[FileBrowser] remove source=two.txt target=- error=0
[FileBrowser] watch changed generation=3 records=1 overflow=0
[FileBrowser] entry generation=4 type=f name=first.txt
[FileBrowser] layout generation=4 path=/home/guest/Desktop/Work icons=1 error=0
[menu] opened by application controller
[menu] window worker joined PASS
[Dock] dispatched action=43534c47 after menu join
[FileBrowser] watch detached generation=4
[FileBrowser] window worker joined and shared areas released PASS
[AppServer] paint credit=5 deferred=51 retries=0 passes=0
[linux-exec] execve path=/bin/cat transactional commit
"""


class EntryChecks(unittest.TestCase):
    def test_rename_and_delete(self):
        shell=[dict(keys=97,signal=1)]
        self.assertGreater(entries.receipts(TRACE,shell)["deferred"],0)
        for old,new in (("error=17","error=0"),("error=116","error=0"),
                        ("inode=41","inode=0"),("inode=41","inode=4294967296"),
                        ("bytes=9","bytes=0"),("version generation=2","version generation=1"),
                        ("remove source=two.txt","remove source=first.txt"),
                        ("watch changed generation=1 records=2","watch changed generation=1 records=1"),
                        ("name=first.txt","name=one.txt"),("generation=3","generation=2"),
                        ("watch detached","still watching"),("opened by","not opened by"),
                        ("paint credit=5","paint credit=0"),("passes=0","passes=2")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                entries.receipts(TRACE.replace(old,new,1),shell)
        for wrong in ([],[dict(keys=96,signal=1)],[dict(keys=97,signal=0)]):
            with self.assertRaises(RuntimeError):
                entries.receipts(TRACE,wrong)

    def test_delete_requires_confirmation(self):
        reference=json.loads(entries.ORACLE.read_text())["sha256"]
        def check():
            entries.check_scanouts({k:{"rgb":v} for k,v in reference.items()},reference)
        check()
        reference["readonly"]=reference["deleted"]
        with self.assertRaisesRegex(RuntimeError,"confirmation"):
            check()
        reference["readonly"]=reference["remove"]
        reference["stale"]=reference["deleted"]
        with self.assertRaisesRegex(RuntimeError,"scanouts"):
            check()
