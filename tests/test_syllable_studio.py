# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Control-plane checks, independent of the QEMU scanout matrix."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    from syllable_apps import Build, git_blob_id
    from syllable_studio import ORACLE, check_scanouts, verify_editors
    from syllable_dock import verify_menu_actions
    inventory=runpy.run_path(str(SCRIPTS/"test-syllable-desktop.py"))["build_receipt"]


class InventoryTests(unittest.TestCase):
    def test_inventory_validated_for_selected_profile(self):
        record={"images":{},"sources":{"a":"digest"},"patches":{}}
        for profile in ("desktop","dock","tasks","workspace"):
            self.assertEqual(inventory(record,profile)["sources"],[{"path":"a","sha256":"digest"}])
        for profile in ("terminal","studio"):
            with self.assertRaisesRegex(RuntimeError,"unverified"):
                inventory(record,profile)
        record["images"]["Terminal.elf"]="digest"
        inventory(record,"terminal")
        with self.assertRaisesRegex(RuntimeError,"Studio"):
            inventory(record,"studio")
        record["images"]["AEdit-session.elf"]="digest"
        self.assertEqual(inventory(record,"studio")["images"],record["images"])


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.build=Build.__new__(Build)
        self.a=b"\0x\n\r\n"
        self.oid=git_blob_id(self.a)
        self.build.blobs={"a":self.oid,"alias":self.oid}
        self.frame=self.oid.encode()+b" blob 5\n"+self.a+b"\n"

    def test_binary_sources_deduplicated(self):
        self.build.prefetched={}
        with patch("subprocess.check_output",return_value=self.frame) as git:
            self.build.prefetch(["a","alias","a"])
            self.build.prefetch(["alias"])
            self.assertEqual(git.call_count,1)
            self.assertEqual(git.call_args.kwargs["input"],(self.oid+"\n").encode())
        self.assertEqual(self.build.prefetched,{self.oid:self.a})

    def test_reject_wrong_kind_size_extra_or_changed_body(self):
        data=self.frame
        for bad in [b"",data[:-1],data+data,data.replace(b"blob",b"tree"),
                    data.replace(b"5\n",b"00005a\n"),data.replace(b"5\n",b"50000\n"),
                    data.replace(b"x",b"y"),b"z"+data[1:]]:
            self.build.prefetched={}
            with self.subTest(bad=bad),patch("subprocess.check_output",return_value=bad):
                with self.assertRaises(ValueError): self.build.prefetch(["a"])
                self.assertFalse(self.build.prefetched)


class EditorTests(unittest.TestCase):
    owners={"AEdit":12,"AEdit:13":13,"AEdit:15":15}
    events="""[AEdit] controller=12 worker=1073741866 bytes=65 path=/usr/lib/caribe.note
[clipboard] set owner=12 bytes=65
[AEdit] window worker joined PASS
[session] reaped AEdit pid=12 exit=0
[session] started AEdit pid=13
[AEdit] controller=13 worker=1073741867 bytes=0 path=(new)
[clipboard] get owner=13 message=136
[clipboard] set owner=13 bytes=102
[clipboard] get owner=13 message=173
[AEdit] window worker joined PASS
[session] reaped AEdit pid=13 exit=0
[session] declined unsupported document
[session] started AEdit pid=15
[AEdit] controller=15 worker=1073741868 bytes=1275 path=/home/guest/Desktop/Documents/LICENSE
[session] stop AEdit pid=15 via M_QUIT
[AEdit] window worker joined PASS
[session] reaped AEdit pid=15 exit=0
"""

    def test_separate_processes_and_verified_transfer(self):
        editors=verify_editors(self.events,self.owners)
        self.assertEqual([e["pid"] for e in editors],[12,13,15])
        self.assertEqual(verify_editors("",{},True),[])
        self.assertEqual(verify_editors(self.events.replace("\n","\r\n"),self.owners),editors)

    def test_registration_cannot_interrupt_the_license_path(self):
        mixed=self.events.replace("/LICENSE\n","/LICENSE[session] registered AEdit pid=15\n\n")
        with self.assertRaisesRegex(RuntimeError,"incorrect editor documents"):
            verify_editors(mixed,self.owners)

    def test_missing_or_misattributed_transfer_cannot_pass(self):
        for before,after in [("owner=13","owner=12"),("bytes=102","bytes=100"),("message=136","message=0"),
                             ("worker=1073741866","worker=12"),("1073741867","1073741868"),
                             ("path=(new)","path=/bin/tty"),("bytes=65","bytes=4097"),("declined","ignored"),
                             ("via M_QUIT","via kill"),("joined PASS","not joined"),("controller=12","controller=17")]:
            with self.subTest(before=before),self.assertRaises(RuntimeError):
                verify_editors(self.events.replace(before,after,1),self.owners)
        with self.assertRaises(RuntimeError):
            verify_editors(self.events+"[clipboard] get owner=15 message=173\n",self.owners)

    def test_editor_popup_does_not_dispatch_a_dock_action(self):
        pair="[menu] opened by application controller\n[menu] window worker joined PASS\n"
        dispatch="[Dock] dispatched action=43534544 after menu join\n"
        verify_menu_actions(pair+dispatch+pair,("43534544",None))
        with self.assertRaises(RuntimeError): verify_menu_actions(pair+pair+dispatch,("43534544",None))

    def test_scanouts_require_real_restorations(self):
        expected=json.loads(ORACLE.read_text())["sha256"]
        def run(values):
            check_scanouts({key:{"rgb":v} for key,v in values.items()},values)
        run(expected)
        for wrong,right in [("undo","redo"),("all","edited"),("bottom","top"),("line","right"),
                            ("raised","minimized"),("consoleAgain","note")]:
            with self.subTest(wrong=wrong),self.assertRaises(RuntimeError):
                run({**expected,wrong:expected[right]})
