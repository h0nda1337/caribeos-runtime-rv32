# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""FileBrowser -> AEdit: guard the native message and scanout oracles."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
with patch.object(sys,"path",[str(ROOT/"scripts"),*sys.path]):
    import syllable_drop as drop
    import syllable_graphical as graphical
    from syllable_desktop import drop_inputs
    runner=runpy.run_path(str(ROOT/"scripts/test-syllable-desktop.py"))

PIDS={"SyllableSession":3,"AppServer":4,"Dock":5,"Desktop":6,
      "Terminal":7,"FileBrowser":9,"AEdit":10}
START="[drop] source=9 valid=1 started=1"
END="[drop] release target=10"
VERSION="[FileBrowser] version generation=1 inode="
READ="[drop] read editor=10 inode="
HEADER=["[drop] bind session=3 browser=9","[FileBrowser] layout generation=1",
        "[drop] bind session=3 editor=10"]
NORMAL="\r\n".join(HEADER+[
    START,"[drop] cancelled by Escape",START,START,END,READ+"41 bytes=6 error=0",
    START,END,"[AEdit] publish pid=10 name=one.txt bytes=11 replace=1 error=0",
    VERSION+"43 bytes=11",START,END,READ+"42 bytes=5 error=0",
    "[AEdit] publish pid=10 name=two.txt bytes=9 replace=1 error=0",
    VERSION+"44 bytes=9","[linux-exec] execve path=/bin/cat transactional commit"])
RACE="\r\n".join(HEADER+[
    START,VERSION+"41 bytes=6",END,READ+"41 bytes=6 error=116",
    START,END,READ+"41 bytes=6 error=0",
    "[AEdit] publish pid=10 name=one.txt bytes=10 replace=1 error=0",
    VERSION+"43 bytes=10",START,END,READ+"43 bytes=10 error=0"])


class WorkDrop(unittest.TestCase):
    def test_bind_cancel_save_and_external_read(self):
        self.assertEqual(drop.verify_route(NORMAL,PIDS,False)["reads"],[41,42])
        for old,new in (("session=3","session=9"),("source=9","source=8"),
                        ("target=10","target=7"),("by Escape","by mouse"),
                        ("42 bytes","41 bytes"),("44 bytes","43 bytes"),
                        ("two.txt","one.txt"),("/bin/cat","/bin/sleep"),
                        ("generation=1 inode","generation=2 inode")):
            with self.subTest(old=old), self.assertRaises(RuntimeError):
                drop.verify_route(NORMAL.replace(old,new),PIDS,False)

    def test_no_extra_read_or_layout(self):
        for line in (READ+"41 bytes=6 error=0","[FileBrowser] layout generation=2",
                     "[AEdit] drop completion delivery failed",END):
            with self.assertRaises(RuntimeError):
                drop.verify_route(NORMAL+"\r\n"+line,PIDS,False)

    def test_change_must_occur_between_pickup_and_release(self):
        self.assertEqual(drop.verify_route(RACE,PIDS,True)["reads"],[41,41,43])
        changed=VERSION+"41 bytes=6"
        for old,new in (("error=116","error=0"),("43 bytes","41 bytes"),
                        (READ+"41 bytes=6 error=0",READ+"42 bytes=6 error=0"),
                        (changed+"\r\n"+END,END+"\r\n"+changed),
                        (START+"\r\n"+changed,changed+"\r\n"+START)):
            with self.subTest(old=old), self.assertRaises(RuntimeError):
                drop.verify_route(RACE.replace(old,new),PIDS,True)

    def test_scanout_and_undo_isolation(self):
        for path,race in ((drop.ORACLE,False),(drop.RACE,True)):
            hashes=json.loads(path.read_text())["sha256"]
            frames={k:{"rgb":v} for k,v in hashes.items()}
            drop.check_scanouts(frames,hashes,race=race)
            with self.assertRaises(RuntimeError):
                drop.check_scanouts({**frames,"closed":frames["ready"]},hashes,race=race)
            if not race:
                bad={**hashes,"undo":hashes["dirty"]}
                with self.assertRaises(RuntimeError):
                    drop.check_scanouts({**frames,"undo":frames["dirty"]},bad,race=False)

    def test_require_all_participants(self):
        self.assertEqual(runner["profile_name"](["--drop","--matrix"]),"drop")
        groups={part:drop_inputs(part) for part in ("services","entries","editor")}
        for group in groups.values():
            self.assertIn("caribe_drop.h",group)
        for profile in ("drop","graphical"):
            with self.assertRaisesRegex(RuntimeError,"unverified drag support"):
                runner["build_receipt"]({"dropInputs":{**groups,"entries":{}}},profile)
        with self.assertRaises(ValueError):
            drop.session(None,None,2,"default",True)

    def test_direct_boot_work_and_new_console(self):
        pids=dict(SyllableSession=2,AppServer=3,Dock=4,Desktop=5,Terminal=6,FileBrowser=8,AEdit=9)
        result=dict(pids=pids,consolePid=11,editors=[dict(path="(new)")],
                    privateBuffers=dict(pages=629,rasters=3),
                    shells=[dict(owner=6,pid=7,keys=75,signal=1)])
        resources=dict(work_nodes=2,work_bytes=20,work_open=0,image_loans=0,image_loans_peak=431)
        serial=NORMAL
        for token in ("editor","pid","target"):
            serial=serial.replace(token+"=10",token+"=9")
        serial=serial.replace("session=3","session=2").replace("browser=9","browser=8").replace("source=9","source=8")
        menu=("[menu] opened by application controller\n[menu] window worker joined PASS\n"
              "[Dock] dispatched action={} after menu join\n")
        serial=(menu.format("43534544")+"child pid=10 parent=7 affinity=cpu0\n"+
                serial.replace("transactional commit","transactional commit pid=10 generation=1 PASS")+
                "\n"+menu.format("43534c47")+graphical.READY+"\nDROPPED=From Alpha:New Beta\n")
        self.assertEqual(graphical.verify_work(serial,result,resources)["reads"],[41,42])
        for old,new in (("parent=7","parent=2"),("pid=10 generation","pid=11 generation"),
                        ("From Alpha","Old Alpha"),(graphical.READY,"cat one.txt two.txt\n"+graphical.READY),
                        (graphical.READY,"CaribeOS:~$ "+graphical.READY)):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                graphical.verify_work(serial.replace(old,new),result,resources)
        for field,value in (("work_open",1),("work_nodes",1),("image_loans",1),("image_loans_peak",0)):
            with self.assertRaises(RuntimeError):
                graphical.verify_work(serial,result,{**resources,field:value})
        with self.assertRaises(RuntimeError):
            graphical.verify_work(serial,{**result,"consolePid":7},resources)

    def test_direct_boot_scanout_set(self):
        hashes=json.loads(graphical.WORK_ORACLE.read_text())["sha256"]
        standard=json.loads(drop.ORACLE.read_text())["sha256"]
        self.assertEqual(set(hashes),set(standard)-{"closed"})
        self.assertEqual(len(set(hashes.values())),18)
        for a,b in (("dragcancel","dragfirst"),("outside","cancel"),("undo","second")):
            self.assertEqual(hashes[a],hashes[b])
        self.assertTrue(all(hashes[k]!=standard[k] for k in hashes))
