# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Cross-check the identities and order of actual Syllable workspace events."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    import syllable_spaces as spaces
    import syllable_reveal as reveal
    import syllable_desktop as desktop
    runner=runpy.run_path(str(SCRIPTS/"test-syllable-desktop.py"))

ROUTE="""[spaces] switch dock=5 from=0 to=1 focus=6
[spaces] switch dock=5 from=1 to=0 focus=7
[FileBrowser] watch changed generation=1 records=1 overflow=0
[FileBrowser] entry generation=2 type=f name=page.txt
[FileBrowser] layout generation=2 path=/home/guest/Desktop/Work icons=1 error=0
[spaces] switch dock=5 from=0 to=1 focus=9
[spaces] switch dock=5 from=1 to=2 focus=6
[spaces] switch dock=5 from=2 to=3 focus=6
[spaces] switch dock=5 from=3 to=31 focus=6
[Dock] desktop=1 active
[Dock] desktop=0 active
[Dock] desktop=1 active
[Dock] desktop=2 active
[Dock] desktop=3 active
[Dock] desktop=31 active
[spaces] switch dock=5 from=31 to=1 focus=10
[Dock] desktop=1 active
"""


class SpacesTests(unittest.TestCase):
    def test_reveal(self):
        pids=dict(SyllableSession=3,AppServer=4,Dock=5,Desktop=6,Terminal=7,FileBrowser=9,AEdit=10)
        trace="""[spaces] switch dock=5 from=0 to=1 focus=6
[Dock] desktop=1 active
[spaces] switch dock=5 from=1 to=0 focus=9
[Dock] desktop=0 active
[session] logout requested by Dock pid=5
[session] logout review editor=10 ticket=1
[session] logout cancelled editor=10 ticket=1
[spaces] reveal session=3 owner=10 from=0 to=1 restore=1 active=1
[Dock] desktop=1 active
[AEdit] publish pid=10 name=return.txt bytes=6 replace=0 error=0
[spaces] reveal session=3 owner=7 from=1 to=0 restore=0 active=1
[Dock] desktop=0 active
[spaces] reveal session=3 owner=10 from=0 to=1 restore=0 active=1
[Dock] desktop=1 active
[session] logout requested by Dock pid=5
[session] logout review editor=10 ticket=2
[session] logout approved editor=10 ticket=2"""
        reveal.transitions(trace,pids)
        for old,new in (("session=3","session=4"),("owner=10","owner=7"),("owner=7","owner=9"),
                        ("restore=1","restore=0"),("active=1","active=0"),("cancelled","approved"),
                        ("ticket=2","ticket=1"),("desktop=1","desktop=3"),("bytes=6","bytes=0")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                reveal.transitions(trace.replace(old,new,1),pids)
        with self.assertRaises(RuntimeError):
            reveal.transitions(trace,{**pids,"AEdit:2":11})

    def test_reveal_scanouts(self):
        ref=json.loads(reveal.ORACLE.read_text())["sha256"]
        def check():
            reveal.frames_ok({k:{"rgb":v} for k,v in ref.items()},ref)
        check()
        ref["edited"],ref["back"]=ref["back"],ref["edited"]
        with self.assertRaises(RuntimeError):
            check()

    def test_focus_identity_and_notifications(self):
        pids={"Dock":5,"Desktop":6,"Terminal":7,"FileBrowser":9,"AEdit":10}
        self.assertEqual(spaces.switches(ROUTE,pids),7)
        for old,new in (("dock=5","dock=4"),("from=31","from=3"),("to=31","to=0"),
                        ("desktop=31","desktop=32"),("focus=10","focus=7"),
                        ("page.txt","lost.txt"),("overflow=0","overflow=1")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                spaces.switches(ROUTE.replace(old,new,1),pids)
        lines=ROUTE.splitlines()
        lines.insert(6,lines.pop(2))
        with self.assertRaisesRegex(RuntimeError,"inactive"):
            spaces.switches("\n".join(lines),pids)

    def test_pressure(self):
        trace="".join(f"[spaces] dock bitmap={n} size={size}\n" for n,size in enumerate(
            ["24x24","5x8"]+["24x24"]*8,17))
        trace+="".join(f"[tasks] update target={n} visible=0 minimized=1\n" for n in (2,1,3,4))
        targets=list("1234")
        self.assertEqual(spaces.icon_budget(trace,targets),10)
        for old,new in (("5x8","24x24"),("bitmap=26","bitmap=27"),("target=3","target=4")):
            with self.assertRaises(RuntimeError):
                spaces.icon_budget(trace.replace(old,new),targets)

    def test_scanouts(self):
        for oracle,stress in ((spaces.ORACLE,False),(spaces.PRESSURE,True)):
            ref=json.loads(oracle.read_text())["sha256"]
            def check():
                spaces.frames_ok({k:{"rgb":v} for k,v in ref.items()},ref,stress)
            check()
            ref["all" if stress else "again"]=ref["desktop"]
            with self.assertRaises(RuntimeError):
                check()

    def test_build_inputs(self):
        self.assertEqual(runner["profile_name"](["--spaces","--matrix"]),"spaces")
        required=("desktop-clock.patch","desktop-spaces.patch","desktop-switcher.patch",
                  "desktop-switcher-local.patch")
        record=dict(images={"Dock-session.elf":"a","appserver.elf":"b"},
                    sources={desktop.SWITCHER+name:value for name,value in desktop.SWITCHER_INPUTS.items()},
                    patches={name:desktop.sha(desktop.PATCHES/name) for name in required})
        with self.assertRaisesRegex(RuntimeError,"Studio"):
            runner["build_receipt"](record,"spaces")
        for group in ("sources","patches"):
            for name in record[group]:
                changed=dict(record[group])
                changed[name]="stale"
                with self.subTest(name=name),self.assertRaisesRegex(RuntimeError,"unverified Switcher"):
                    runner["build_receipt"]({**record,group:changed},"spaces")

    def test_plugin_insertion_only(self):
        lines=(desktop.PATCHES/"desktop-switcher-local.patch").read_text().splitlines()
        self.assertEqual(lines[:2],["--- a/dock_plugins/Switcher/Switcher.cpp",
                                    "+++ b/dock_plugins/Switcher/Switcher.cpp"])
        self.assertGreater(len(lines),2)
        for line in lines[2:]:
            self.assertRegex(line,r"^(\+(?!\+\+ )|@@ -[0-9]+,0 \+[0-9]+,[0-9]+ @@$)")
