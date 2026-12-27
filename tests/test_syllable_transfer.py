# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Fail closed on stale providers, misrouted selections and partial pastes."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
with patch.object(sys,"path",[str(ROOT/"scripts"),*sys.path]):
    import syllable_transfer as x
    from syllable_apps import PATCHES,sha
    runner=runpy.run_path(str(ROOT/"scripts/test-syllable-desktop.py"))

PIDS=dict(SyllableSession=3,AppServer=4,Dock=5,Desktop=6,Terminal=7,FileBrowser=9,AEdit=10)
TEXT="""[clipboard] set owner=7 bytes=6
[clipboard] get owner=10 message=77
[clipboard] set owner=10 bytes=11
[spaces] reveal session=3 owner=7 from=0 to=0 restore=0 active=1
[clipboard] get owner=7 message=82
[Terminal] paste queued bytes=11
[clipboard] set owner=7 bytes=6
[spaces] reveal session=3 owner=10 from=0 to=0 restore=0 active=1
[clipboard] get owner=10 message=77
[clipboard] set owner=10 bytes=18
[AEdit] publish pid=10 name=journey.txt bytes=18 replace=0 error=0
[spaces] reveal session=3 owner=7 from=0 to=0 restore=0 active=1
[clipboard] get owner=7 message=89
[Terminal] paste rejected non-printable"""


class TransferTests(unittest.TestCase):
    def test_receipts(self):
        self.assertEqual(x.receipts(TEXT,PIDS,False),18)
        for old,new in (("owner=7","owner=10"),("message=77","message=0"),("message=89","message=88"),
                        ("active=1","active=0"),("bytes=11","bytes=12"),("pid=10","pid=7"),
                        ("rejected non-printable","queued bytes=18"),("journey.txt","wrong.txt")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                x.receipts(TEXT.replace(old,new,1),PIDS,False)
        with self.assertRaises(RuntimeError):
            x.receipts(TEXT+"\n[Terminal] paste queued bytes=3",PIDS,False)
        with self.assertRaises(RuntimeError):
            x.receipts(TEXT,{**PIDS,"Terminal:2":12},False)

    def test_limit(self):
        steps=["[clipboard] set owner=7 bytes=11","[clipboard] get owner=10 message=82"]
        for n in (8,16,32,64,128,256):
            steps.extend([f"[clipboard] set owner=10 bytes={n}",f"[clipboard] get owner=10 message={n+71}"])
        data="\n".join(steps)+"""
[clipboard] set owner=10 bytes=512
[spaces] reveal session=3 owner=7 from=0 to=0 restore=0 active=1
[clipboard] get owner=7 message=583
[Terminal] paste queued bytes=512
[spaces] reveal session=3 owner=10 from=0 to=0 restore=0 active=1
[clipboard] set owner=10 bytes=513
[AEdit] publish pid=10 name=long.txt bytes=513 replace=0 error=0
[spaces] reveal session=3 owner=7 from=0 to=0 restore=0 active=1
[clipboard] get owner=7 message=584
[Terminal] paste rejected length=513"""
        self.assertEqual(x.receipts(data,PIDS,True),513)
        for old,new in (("length=513","length=512"),("queued bytes=512","queued bytes=511"),
                        ("rejected length=513","queued bytes=512")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                x.receipts(data.replace(old,new),PIDS,True)

    def test_full_scanouts(self):
        for edge,oracle in ((False,x.ORACLE),(True,x.LIMIT)):
            ref=json.loads(oracle.read_text())["sha256"]
            frames={name:{"rgb":value} for name,value in ref.items()}
            x.frames_ok(frames,ref,edge)
            frames["copy"]=frames["reverse" if edge else "select"]
            with self.assertRaises(RuntimeError):
                x.frames_ok(frames,ref,edge)

    def test_linked_object(self):
        self.assertEqual(runner["profile_name"](["--clipboard"]),"clipboard")
        patches={n:sha(PATCHES/n) for n in ("desktop-terminal.patch","desktop-selection.patch","desktop-editor.patch")}
        units={"native/syllable_terminal.cpp":{"sourceSha256":sha(ROOT/"userland/syllable_terminal.cpp")},
               "session/editor/util/clipboard.cpp":{"objectSha256":"obj"},"session/aterm/tview.cpp":{"objectSha256":"v"}}
        record=dict(patches=patches,units=units,terminalClipboard="obj",images={},sources={})
        with self.assertRaisesRegex(RuntimeError,"Switcher"):
            runner["build_receipt"](record,"clipboard")
        for change in ({"patches":{}},{"units":{}},{"terminalClipboard":"stale"}):
            with self.assertRaisesRegex(RuntimeError,"Terminal clipboard"):
                runner["build_receipt"]({**record,**change},"clipboard")
