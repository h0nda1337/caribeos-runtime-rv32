# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Constrain retained windows, selector ownership and teardown independently."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
with patch.object(sys,"path",[str(ROOT/"scripts"),*sys.path]):
    import syllable_compose as c
    from syllable_apps import PATCHES,sha
    runner=runpy.run_path(str(ROOT/"scripts/test-syllable-desktop.py"))

PIDS=dict(Terminal=7,FileBrowser=9,AEdit=10)
ALLOC="""[buffer] private owner=7 size=530x388 pages=201
[buffer] private owner=9 size=519x421 pages=214
[buffer] private owner=10 size=530x412 pages=214
[buffer] allocated=629 released=629 objects=0 views=0 pages=0"""
ACTIONS="""open count=3 owner=9 reverse=0 minimized=0 preview=1
step owner=7 reverse=0 minimized=0 preview=1
step owner=9 reverse=1 minimized=0 preview=1
cancel owner=10
open count=3 owner=9 reverse=0 minimized=0 preview=1
commit owner=9 restore=0 active=1
open count=3 owner=10 reverse=0 minimized=0 preview=1
commit owner=10 restore=0 active=1
minimize owner=10 next=9
open count=3 owner=10 reverse=1 minimized=1 preview=1
cancel owner=9
open count=3 owner=7 reverse=0 minimized=0 preview=1
cancel owner=9
open count=3 owner=7 reverse=0 minimized=0 preview=1
commit owner=7 restore=0 active=1
open count=3 owner=10 reverse=0 minimized=1 preview=1
commit owner=10 restore=1 active=1
workspace from=0 to=1
empty desktop
workspace from=1 to=0"""


def trace():
    rows=[f"[tasks] add target={n} visible=1 minimized=0" for n in (13,22,43)]
    for line in ACTIONS.splitlines():
        rows.append("[selector] "+line)
        if line.startswith("minimize "): rows.append("[tasks] update target=43 visible=0 minimized=1")
        if "restore=1 " in line: rows.append("[tasks] update target=43 visible=1 minimized=0")
    rows.extend(f"[tasks] remove target={n} visible=0 minimized=0" for n in (43,13,22))
    return "\r\n".join(rows)


class Composition(unittest.TestCase):
    def test_retained_pages(self):
        self.assertEqual(c.verify_buffers(ALLOC,PIDS),dict(pages=629,rasters=3,peakRasterPages=214))
        for old,new in [("private","direct"),("released=629","released=628"),("owner=10","owner=4"),
                        ("pages=201","pages=200"),("530x388","529x388"),("views=0","views=1")]:
            with self.subTest(change=new),self.assertRaises(RuntimeError):
                c.verify_buffers(ALLOC.replace(old,new,1),PIDS)
        for extra in ("[AppServer] rejected frame","[AppServer] border timeout port=1",ALLOC.splitlines()[-1]):
            with self.assertRaises(RuntimeError):
                c.verify_buffers(ALLOC+"\n"+extra,PIDS)
        with self.assertRaises(RuntimeError):
            c.verify_buffers(ALLOC,PIDS,resize=True)

    def test_resize_correspondence(self):
        zoom=("[buffer] private owner=7 size=810x579 pages=458\n"
              "[AppServer] frame acknowledged pid=7 border=0,31,799,599\n")
        events=ALLOC.replace("[buffer] allocated",zoom+"[buffer] allocated").replace("629","1087")
        self.assertEqual(c.verify_buffers(events,PIDS,resize=True)["pages"],1087)
        for old,new in [("pid=7","pid=9"),("0,31","0,32"),("799,599","801,599")]:
            with self.assertRaises(RuntimeError):
                c.verify_buffers(events.replace(old,new),PIDS,resize=True)

    def test_ownership_and_restore(self):
        full=trace()
        self.assertEqual(len(c.verify_selector(full,PIDS)),20)
        for old,new in [("next=9","next=10"),("preview=1","preview=0"),("restore=1","restore=0"),
                        ("active=1","active=0"),("update target=43","update target=22"),
                        ("step owner=7","step owner=9"),("empty desktop","empty"),
                        ("remove target=13","remove target=9"),("cancel owner=9","cancel owner=10")]:
            with self.subTest(change=new),self.assertRaises(RuntimeError):
                c.verify_selector(full.replace(old,new,1),PIDS)
        with self.assertRaises(RuntimeError):
            c.verify_selector(full+"\r\n[selector] empty desktop",PIDS)

    def test_cancel_restores_exact_pixels(self):
        pixels=json.loads(c.ORACLE.read_text())["sha256"]
        def check(data):
            c.check_scanouts({name:{"rgb":v} for name,v in data.items()},data)
        check(pixels)
        for key in ("onecancel","cancel","out","empty","home","twofirst","editorFront"):
            with self.assertRaises(RuntimeError):
                check({**pixels,key:pixels["typed"]})

    def test_provider_hashes(self):
        native=ROOT/"ports/syllable/server-native"
        inputs=(native/"caribe_backbuffer.h",native/"caribe_session.h",native/"caribe_surface.h",
                ROOT/"include/uapi/caribe_area.h")
        units={"session/"+name+".cpp":{"objectSha256":"present"}
               for name in ("server","toplayer","winselect","swindow")}
        units["native/syllable_session.cpp"]=dict(sourceSha256=sha(ROOT/"userland/syllable_session.cpp"))
        data=dict(patches={p:sha(PATCHES/p) for p in ("desktop-backbuffer.patch","desktop-winselect.patch")},
                  composition={p.name:sha(p) for p in inputs},units=units)
        verify=runner["build_receipt"]
        with self.assertRaisesRegex(RuntimeError,"unverified window geometry"):
            verify(data,"compose")
        for key in data:
            for name in data[key]:
                stale={**data,key:{k:v for k,v in data[key].items() if k!=name}}
                with self.subTest(source=name),self.assertRaisesRegex(RuntimeError,"unverified AppServer"):
                    verify(stale,"compose")
        self.assertEqual(runner["profile_name"](["--compose","--matrix"]),"compose")


if __name__=="__main__":
    unittest.main()
