# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Negative cases for desktop Work receipts, without a QEMU dependency."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import Mock, patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    import syllable_writer as writer
    runner=runpy.run_path(str(SCRIPTS/"test-syllable-desktop.py"))


class WorkTests(unittest.TestCase):
    def test_profile_requires_verified_session_and_file_commands(self):
        self.assertEqual(runner["profile_name"](["--matrix","--writer"]),"writer")
        record={"images":{"Terminal.elf":"x","AEdit-session.elf":"y"},"sources":{},"patches":{}}
        for patch_name in ("desktop-work.patch","desktop-flow.patch"):
            with self.assertRaisesRegex(RuntimeError,"unverified Work"):
                runner["build_receipt"](record,"writer")
            record["patches"][patch_name]="sha"
        with self.assertRaisesRegex(RuntimeError,"file commands"):
            runner["build_receipt"](record,"writer")
        record["images"]["WorkBrowser-session.elf"]="z"
        for name in ("desktop-entries.patch","desktop-paint.patch","desktop-logout.patch"):
            with self.assertRaisesRegex(RuntimeError,"file commands"):
                runner["build_receipt"](record,"writer")
            record["patches"][name]="sha"
        watch="browser-watch.patch"
        provider={"patches":{watch:runner["sha"](runner["PATCHES"]/watch)},
                  "browserAdapter":runner["browser_adapter"]()}
        runner["build_receipt"](record,"writer",provider)
        for changed in (None,{},dict(provider,patches={}),dict(provider,browserAdapter={})):
            with self.assertRaisesRegex(RuntimeError,"unverified FileBrowser"):
                runner["build_receipt"](record,"writer",changed)

    def test_shortcut_order(self):
        display=Mock()
        with patch("time.sleep"):
            writer.Keyboard(display).tap("s",("ctrl","shift"))
        keys=[[(e["data"]["key"]["data"],e["data"]["down"]) for e in call.kwargs["events"]]
              for call in display.qmp.call.call_args_list]
        self.assertEqual(keys,[[("ctrl",True),("shift",True),("s",True)],
                               [("s",False),("shift",False),("ctrl",False)]])

    def test_only_expected_states_can_repeat(self):
        expected=json.loads(writer.ORACLE.read_text())["sha256"]
        def check():
            writer.check_scanouts({k:{"rgb":v} for k,v in expected.items()},expected)
        check()
        expected["conflict"]=expected["copied"]
        with self.assertRaisesRegex(RuntimeError,"unchanged"):
            check()

    def test_accounting_rejects_open_or_lost_files(self):
        baseline=dict.fromkeys(("work_nodes","work_open","work_bytes","fd_refs","ofds","pipes",
                                "process_live","zombies","memfds","memfd_views","memfd_pages","ofd_alloc",
                                "ofd_free","ofd_retain","ofd_release","pmap_created","pmap_destroyed",
                                "process_created","process_removed","process_exited","process_reaped"),0)
        final=dict(baseline,work_nodes=3,work_bytes=62)
        writer.check_accounting(baseline,final,False)
        for field in final:
            with self.subTest(field=field),self.assertRaises(RuntimeError):
                writer.check_accounting(baseline,{**final,field:final[field]+1},False)
        writer.check_accounting(baseline,dict(final,work_nodes=1,work_bytes=8),True)
        with self.assertRaises(RuntimeError):
            writer.check_accounting(baseline,dict(final,work_open=1),True)

    def test_expected_collisions_are_not_successes(self):
        trace="""[AEdit] publish pid=10 name=demo.txt bytes=31 replace=0 error=0
[FileBrowser] watch armed generation=1
[FileBrowser] entry generation=1 type=f name=demo.txt
[FileBrowser] layout generation=1 path=/home/guest/Desktop/Work icons=1 error=0
[AEdit] publish pid=12 name=demo.txt bytes=46 replace=1 error=0
[AEdit] publish pid=12 name=demo.txt bytes=47 replace=1 error=116
[AEdit] publish pid=12 name=demo.txt bytes=47 replace=0 error=17
[AEdit] publish pid=12 name=copy.txt bytes=47 replace=0 error=0
[FileBrowser] watch changed generation=1 records=1 overflow=0
[FileBrowser] entry generation=2 type=f name=copy.txt
[FileBrowser] entry generation=2 type=f name=demo.txt
[FileBrowser] layout generation=2 path=/home/guest/Desktop/Work icons=2 error=0
[FileBrowser] entry generation=3 type=f name=copy.txt
[FileBrowser] entry generation=3 type=f name=demo.txt
[FileBrowser] layout generation=3 path=/home/guest/Desktop/Work icons=2 error=0
[FileBrowser] watch changed generation=3 records=1 overflow=0
[FileBrowser] entry generation=4 type=f name=copy.txt
[FileBrowser] entry generation=4 type=f name=demo.txt
[FileBrowser] entry generation=4 type=f name=shell.txt
[FileBrowser] layout generation=4 path=/home/guest/Desktop/Work icons=3 error=0
[FileBrowser] watch detached generation=4
[FileBrowser] entry generation=5 type=d name=CaribeOS
[FileBrowser] entry generation=5 type=d name=Documents
[FileBrowser] entry generation=5 type=d name=Work
[FileBrowser] layout generation=5 path=/home/guest/Desktop icons=3 error=0
"""+"[linux-exec] execve path=/bin/cat transactional commit\n"*3
        editors=[dict(pid=10,bytes=0,path="(new)"),dict(pid=12,bytes=31,path=writer.WORK+"/demo.txt")]
        def check(text):
            with patch.object(writer,"verify_menu_actions"):
                return writer.receipts(text,editors,[dict(keys=110,signal=1)])
        self.assertEqual([p["error"] for p in check(trace)],[0,0,116,17,0])
        for mutated in (trace+trace.splitlines()[0],trace.replace("error=116","error=0"),
                        trace.replace("error=17","error=0"),trace.replace("icons=2","icons=1"),
                        trace.replace("records=1","records=2"),trace.replace("watch detached","stale"),
                        trace.replace("generation=3 records","generation=1 records"),
                        trace.replace("name=shell.txt","name=demo.txt"),
                        trace.replace("pid=12","pid=10"),trace.replace("bin/cat","bin/echo")):
            with self.assertRaises(RuntimeError):
                check(mutated)


if __name__=="__main__":
    unittest.main()
