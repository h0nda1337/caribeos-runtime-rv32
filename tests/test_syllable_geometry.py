# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Geometry receipts accept coalescing but not stale bounds or stale builds."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
with patch.object(sys,"path",[str(ROOT/"scripts"),*sys.path]):
    import syllable_geometry as g
    from syllable_apps import PATCHES,sha
    runner=runpy.run_path(str(ROOT/"scripts/test-syllable-desktop.py"))

PIDS=dict(SyllableSession=3,AppServer=4,Dock=5,Desktop=6,Terminal=7,FileBrowser=9,AEdit=10)
PTY=[(64,20,512,352),(99,31,792,543),(64,20,512,352),(44,14,352,244)]


def transcript():
    lines=[f"[AppServer] size limits pid={pid} min={size} max=800x600"
           for pid,size in ((7,"240x100"),(9,"420x230"),(10,"430x250"))]
    for pid,frame in ((7,g.FULL),(7,g.TERM),(7,(260,44,699,367)),(7,g.SMALL),
                      (9,g.FULL),(9,g.BROWSER),(10,g.EDIT_MIN),(10,g.EDIT_WIDE),
                      (10,g.EDIT_MIN),(9,g.BROWSER_MIN),(9,g.BROWSER_WIDE),(9,g.BROWSER_MIN)):
        lines.append(f"[AppServer] frame acknowledged pid={pid} border="+",".join(map(str,frame)))
    lines+=["[AEdit] publish pid=10 name=test bytes=7 replace=0 error=0",
            "[FileBrowser] move source=test target=tiny error=0"]
    return "\r\n".join(lines)


class GeometryTests(unittest.TestCase):
    def test_coalesced_motion(self):
        g.receipts(transcript(),PIDS,PTY)
        g.receipts(transcript(),PIDS,PTY[:-1]+[(54,17,432,298)]+PTY[-1:])

    def test_reject_wrong_pty(self):
        for sizes in (PTY[1:],PTY[:-1],PTY[:-1]+[(44,14,512,352)],
                      PTY[:-1]+[(49,15,392,271),(54,17,432,298)]+PTY[-1:]):
            with self.subTest(sizes=sizes), self.assertRaises(RuntimeError):
                g.receipts(transcript(),PIDS,sizes)

    def test_reject_wrong_window_or_file(self):
        text=transcript()
        for old,new in [("min=420","min=12"),("max=800","max=4096"),("699,367","698,367"),
                        ("pid=9 border=","pid=10 border="),("frame acknowledged","frame lost"),
                        ("bytes=7","bytes=2"),("target=tiny","target=other"),("pid=9 min","pid=7 min")]:
            with self.subTest(old=old), self.assertRaises(RuntimeError):
                g.receipts(text.replace(old,new,1),PIDS,PTY)
        for extra in ("[AppServer] rejected render i=1","[AppServer] border timeout port=1",
                      text.splitlines()[-1],text.splitlines()[4]):
            with self.assertRaises(RuntimeError):
                g.receipts(text+"\n"+extra,PIDS,PTY)

    def test_scanouts(self):
        pixels=json.loads(g.ORACLE.read_text())["sha256"]
        frames={name:dict(rgb=value) for name,value in pixels.items()}
        g.check_scanouts(frames,pixels)
        for key in ("again","restored"):
            frames[key]["rgb"]=pixels[key]="different"
            with self.assertRaises(RuntimeError):
                g.check_scanouts(frames,pixels)
            pixels[key]=frames[key]["rgb"]=json.loads(g.ORACLE.read_text())["sha256"][key]

    def test_provider_hashes(self):
        native=ROOT/"ports/syllable/server-native"
        patches={name:sha(PATCHES/name) for name in ("desktop-geometry.patch","desktop-layout.patch",
                                                      "desktop-grip.patch","desktop-browser-limits.patch")}
        data=dict(saveBar=sha(native/"caribe_save_bar.h"),entryBar=sha(native/"caribe_entry_bar.h"),
                  server=dict(adapterSha256=sha(native/"caribe_window_service.cpp")),patches=patches)
        verify=runner["build_receipt"]
        with self.assertRaisesRegex(RuntimeError,"unverified Terminal clipboard"):
            verify(data,"geometry")
        for key in data:
            with self.subTest(key=key),self.assertRaisesRegex(RuntimeError,"unverified window geometry"):
                verify({**data,key:{}},"geometry")
        self.assertEqual(runner["profile_name"](["--geometry","--matrix"]),"geometry")


if __name__=="__main__":
    unittest.main()
