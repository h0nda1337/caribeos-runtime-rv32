# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Direct CBX configuration, no host launcher, and PID 1 recovery receipts."""
from pathlib import Path
import json
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
with patch.object(sys,"path",[str(ROOT/"scripts"),*sys.path]):
    import syllable_graphical as g
    runner=runpy.run_path(str(ROOT/"scripts/test-syllable-desktop.py"))


def receipt(smp=2,fallback=None):
    rows=["MMU Sv32 activa","[CaribeBootX] HFS+ native boot via virtio-blk",
          "[Boot.plist] flags="+g.boot_flags(smp),"[Boot.plist] kernel=/kernel.elf",
          "[Boot.plist] initrd=/initrd.img","[boot] cargando /kernel.elf",
          "[boot] initrd cargado /initrd.img","[boot-report] bootloader CaribeBootX v=2",
          "[linux-exec] pooled image slots=16 frames=3840",
          "execve path=/sbin/interactive-init transactional commit pid=1 generation=1",
          "PID 1 interactive init started tty=1 pgid=1 sid=1 PASS"]
    pid=2 if fallback else 12
    rows.extend([fallback] if fallback else [
        g.LAUNCH,"child pid=2 parent=1 affinity=cpu0",
        "execve path=/bin/caribe-session transactional commit pid=2 generation=1",
        "execve path=/bin/SyllableSession transactional commit pid=2 generation=2",
        "[Terminal] PTY master child=7 sid=pgid=child",
        "[session] all clients reaped, shared areas back to baseline PASS",g.REAP])
    rows.extend([g.READY,"CaribeOS login shell",f"child pid={pid} parent=1 affinity=cpu0",
                 f"execve path=/bin/bash transactional commit pid={pid} generation=1",
                 "bash-5.3$ echo test",f"GRAPHICAL_CONSOLE={pid}:5.3.5(1)-release",
                 f"[startup] Bash exited status=0 and PID1 reaped pid={pid} PASS",
                 "[process-gate-11] Gate 11 persistent interactive Bash PASS"])
    return "\r\n".join(rows)+"\r\n"


class Graphical(unittest.TestCase):
    def test_separate_initial_and_manual_logouts(self):
        extra=(g.CLEAN+"\r\n")*2
        repeated=receipt().replace("GRAPHICAL_CONSOLE",extra+"GRAPHICAL_CONSOLE")
        self.assertEqual(g.verify_boot(repeated,2,manual_sessions=2),12)
        with self.assertRaises(RuntimeError): g.verify_boot(repeated,2)
        with self.assertRaises(RuntimeError): g.verify_boot(repeated,2,manual_sessions=1)
        with self.assertRaises(RuntimeError):
            g.verify_boot(receipt().replace(g.REAP,extra+g.REAP),2,manual_sessions=2)

    def test_graphical_receipts(self):
        self.assertEqual(runner["profile_name"](["--graphical","--matrix"]),"graphical")
        with self.assertRaises(RuntimeError): runner["build_receipt"]({},"graphical")
        images=json.loads(g.ORACLE.read_text())["sha256"]
        self.assertEqual(set(images),{"date","bash","closed","work","prefs","menu"})
        self.assertEqual(len(set(images.values())),6)
        for smp in (1,2):
            raw=receipt(smp)
            self.assertEqual(g.verify_boot(raw,smp),12)
            for before,after in (("foreground=1","foreground=2"),("generation=2","generation=1"),
                                 ("pid=2 parent=1","pid=2 parent=3"),("reaped pid=12","reaped pid=2"),
                                 ("cbx-blk-summary","cbx-blk"),("initrd=/initrd.img",""),
                                 ("5.3.5(1)-release","old"),(g.LAUNCH,"bash-5.3$ \r\n"+g.LAUNCH),
                                 (g.READY,g.READY+"\r\n"+g.READY)):
                with self.assertRaises(RuntimeError): g.verify_boot(raw.replace(before,after),smp)
            for extra in ("[DTB] bootargs=anything","SESSION_STATUS=0","fork setup FAIL"):
                with self.assertRaises(RuntimeError): g.verify_boot(raw+extra,smp)
            with self.assertRaises(RuntimeError): g.verify_boot(raw,3-smp)
        for _,why in g.RECOVERY.values():
            raw=receipt(fallback=why)
            self.assertEqual(g.verify_boot(raw,2,fallback=why),2)
            with self.assertRaises(RuntimeError): g.verify_boot(raw+"[AppServer] started",2,fallback=why)
            with self.assertRaises(RuntimeError): g.verify_boot(raw,2)

    def test_no_append_or_legacy_firmware(self):
        class End(Exception): pass
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)
            for direct in (True,False):
                with patch("syllable_session.subprocess.Popen",side_effect=End) as start:
                    with self.assertRaises(End),g.guest(dest/"test.img",2,"default",dest,None,on_disk=direct):
                        self.fail("unexpected guest")
                args=start.call_args.args[0]
                self.assertIn("-snapshot",args)
                self.assertEqual(args[args.index("-bios")+1],"default")
                self.assertEqual(args[args.index("-kernel")+1],g.BUILD/"caribe_rv32.elf")
                self.assertEqual("-append" in args,not direct)
        with self.assertRaises(ValueError): g.boot_flags(0)
        with self.assertRaises(ValueError): g.configure_plist(ROOT/"hfsplus.img",2)

    def test_fail_closed_fixtures(self):
        newc=runpy.run_path(str(ROOT/"scripts/make-newc-initrd.py"))
        self.assertEqual((ROOT/"userland/stage1"/"etc/caribe/graphical.conf").read_bytes(),g.DESKTOP_CONF)
        data=bytearray()
        for ino,(name,payload) in enumerate(((g.CONF,g.DESKTOP_CONF),("bin/DesktopPrefs",b"elf"),
                                            ("TRAILER!!!",b"")),1):
            newc["append_entry"](data,name,payload,0 if not payload else 0o100755,ino)
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/"source"
            target=Path(temp)/"target"
            source.write_bytes(data)
            g.fixture(source,target,{})
            self.assertEqual(target.read_bytes(),data)
            for changes,_ in g.RECOVERY.values():
                g.fixture(source,target,changes)
                modified=target.read_bytes()
                self.assertNotEqual(modified,data)
                self.assertEqual(source.read_bytes(),data)
                if g.CONF in changes: self.assertIn(changes[g.CONF],modified)
                else: self.assertNotIn(b"bin/DesktopPrefs",modified)
            with self.assertRaises(ValueError): g.fixture(source,target,{"not-there":b"1"})
            for invalid in (data[1:],data[:-1],data+data,data.replace(b"session=",b"unknown=")):
                source.write_bytes(invalid)
                with self.assertRaises(ValueError): g.fixture(source,target,{})


if __name__=="__main__":
    unittest.main()
