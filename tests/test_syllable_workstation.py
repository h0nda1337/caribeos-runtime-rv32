# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Independent launch, media selection and repeated desktop accounting."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
with patch.object(sys,"path",[str(ROOT/"scripts"),*sys.path]):
    wm=runpy.run_path(str(ROOT/"scripts/test-syllable-workstation.py"))


def snapshot(i):
    return dict(process_created=10+9*i,process_removed=8+9*i,process_reaped=8+9*i,
                process_exited=8+9*i,process_entries=2,pmaps=6,pmap_created=26+19*i,
                pmap_destroyed=20+19*i,pt_alloc=125+104*i,pt_free=105+104*i,
                pt_pages=14,kernel_pt_pages=6,work_nodes=1,work_bytes=9,work_open=0,
                ofds=4,fd_refs=8,ofd_alloc=62+58*i,ofd_free=58+58*i,
                pipe_alloc=2*i,pipe_release=2*i,image_loans_peak=131,image_loans=0,
                memfds=0,memfd_views=0,memfd_pages=0,tty_overruns=0)


class Workstation(unittest.TestCase):
    def test_reap_every_session(self):
        samples=[snapshot(i) for i in range(3)]
        wm["verify_resources"](samples)
        for k,v in samples[1].items():
            with self.subTest(k=k),self.assertRaises(RuntimeError):
                changed=0 if k=="image_loans_peak" else v+1
                wm["verify_resources"]([samples[0],{**samples[1],k:changed},samples[2]])
        with self.assertRaises(RuntimeError): wm["verify_resources"](samples[:2])

    def test_media_cannot_be_substituted(self):
        cases=wm["CASES"]
        digest="a"*64
        rows=[dict(case=name,smp=n,diskSha256=digest,work={"diskSha256":digest},
                   localImage=f"caribeos-graphical-smp{n}-aaaaaaaaaaaa.img") for name,n,bios in cases]
        report=dict(result="PASS",runs=rows,live=False)
        for change in ({"result":"RUNNING"},{"live":True},{"runs":rows[::-1]},{"runs":rows[:2]}):
            with self.assertRaises(RuntimeError): wm["checked_disk"]({**report,**change},cases[0])
        for change in ({"localImage":"../user.img"},{"diskSha256":"A"*64},{"smp":2},
                       {"work":{"diskSha256":"b"*64}}):
            with self.assertRaises(RuntimeError):
                wm["checked_disk"]({**report,"runs":[{**rows[0],**change},*rows[1:]]},cases[0])
        with self.assertRaises(RuntimeError):
            wm["checked_disk"](report,("opensbi-smp1",1,"different.bin"))

    def test_standalone_has_no_host_control_channel(self):
        for n in (1,2):
            cmd=wm["command"](Path("example.img"),n)
            for option,value in (("-bios","default"),("-kernel",str(wm["BOOT"])),("-smp",str(n)),
                                 ("-serial","stdio"),("-monitor","none"),("-display","sdl")):
                self.assertEqual(cmd[cmd.index(option)+1],value)
            self.assertIn("-snapshot",cmd)
            self.assertNotIn("-append",cmd)
            self.assertNotIn("-qmp",cmd)
            self.assertFalse(any(s.startswith("tcp:") for s in cmd))

    def test_same_files_new_session(self):
        frames=json.loads(wm["REFERENCE"].read_text())["sha256"]
        self.assertEqual((len(frames),len(set(frames.values()))),(15,9))
        for name in ("start","file","open","read","menu"):
            self.assertEqual(frames["1"+name],frames["2"+name])
            self.assertEqual(frames["0"+name]==frames["1"+name],name=="start")

    def test_secure_firmware_requires_the_verified_pair(self):
        firmware=str(wm["SECURE"])
        cmd=wm["command"](Path("example.img"),2,firmware)
        self.assertEqual(cmd[cmd.index("-bios")+1],firmware)
        for n,bios in ((1,firmware),(2,"caribe_rv32.bin"),(4,"default")):
            with self.assertRaises(ValueError):
                wm["command"](Path("example.img"),n,bios)
