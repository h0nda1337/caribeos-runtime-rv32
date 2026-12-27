# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Parser and accounting controls. These do not replace the QEMU matrix."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    from syllable_terminal import check_scanouts, verify_shells, ORACLE
    from syllable_dock import verify_menu_actions
    from syllable_probe import check_resources, pool_size


def transcripts():
    lines=[]
    def launch(pid,parent,command):
        lines.extend([f"[linux-clone] real task/thread child pid={pid} parent={parent} affinity=cpu0",
                      f"[linux-process] fork child pid={pid} entered U-mode cpu=0",
                      f"[linux-exec] execve path=/bin/{command} transactional commit pid={pid} generation=1 type=EXEC PASS"])
    for owner,keys,closed in [(7,90,0),(9,54,1),(11,143,0)]:
        pid=owner+1
        launch(pid,owner,"bash")
        lines.extend([f"[Terminal] controller={owner} worker={0x40000000+pid} shell={pid}",
                      "[Terminal] TermView columns=64 rows=20",
                      f"[Terminal] PTY geometry owner={owner} cells=64x20 pixels=512x352 readback=1",
                      f"[Terminal] PTY master child={pid} sid=pgid=child"])
        if owner==11:
            for cmd_pid,name in enumerate(("tty","uname","ls","ls","cat","wc","cat",
                                           "head","sleep","clear","caribectl"),start=13):
                launch(cmd_pid,pid,name)
                if name=="sleep": lines.append("[linux] exit signal=2")
                lines.append(f"[linux-process] pid={cmd_pid} state=ZOMBIE closed-fds=3")
            lines.append("[session] stop Terminal pid=11 via M_QUIT")
        lines.extend([f"[Terminal] reaped Bash pid={pid} exit={0 if owner==7 else -1} signal={int(owner!=7)}",
                      f"[Terminal] window worker joined paints=5 keys={keys} closed={closed} PASS"])
    return "\r\n".join(lines),{"Terminal":7,"Terminal:9":9,"Terminal:11":11}


class TerminalTests(unittest.TestCase):
    def test_menu_barrier(self):
        opened="[menu] opened by application controller"
        joined="[menu] window worker joined PASS"
        dispatched="[Dock] dispatched action=4353544d after menu join"
        actions=["4353544d"]
        verify_menu_actions("\r\n".join([opened,"[Dock] task removed target=83",joined,dispatched]),actions)
        for lines in ([opened,dispatched,joined],[opened,joined,dispatched,dispatched],
                      [opened,joined,dispatched.replace("4353544d","43534c47")],[opened,joined]):
            with self.subTest(lines=lines),self.assertRaises(RuntimeError):
                verify_menu_actions("\n".join(lines),actions)

    def test_shells(self):
        self.assertEqual([s["pid"] for s in verify_shells(*transcripts())],[8,10,12])

    def test_resize_and_restore_match_their_own_pty(self):
        data,pids=transcripts()
        extra=("[Terminal] TermView columns=99 rows=31\n"
               "[Terminal] PTY geometry owner=7 cells=99x31 pixels=792x543 readback=1\n"
               "[Terminal] TermView columns=64 rows=20\n"
               "[Terminal] PTY geometry owner=7 cells=64x20 pixels=512x352 readback=1\n")
        marker="[Terminal] reaped Bash pid=8"
        data=data.replace(marker,extra+marker)
        self.assertEqual([len(shell["geometry"]) for shell in verify_shells(data,pids)],[3,1,1])
        for old,new in [("cells=99","cells=98"),("owner=7 cells=99","owner=9 cells=99"),
                        ("readback=1","readback=0"),("512x352","792x543"),("792x543","0x0")]:
            with self.subTest(old=old), self.assertRaises(RuntimeError):
                verify_shells(data.replace(old,new,1),pids)

    def test_wrong_owner_or_affinity(self):
        data,pids=transcripts()
        for old,new in [("parent=7","parent=9"),("cpu=0","cpu=1"),("pid=15 parent=12","pid=15 parent=2"),
                        ("worker=1073741832","worker=7"),("1073741832","1073741834"),
                        ("child=10 sid","child=12 sid"),("execve path=/bin/bash","execve path=/bin/demo")]:
            with self.subTest(new=new),self.assertRaises(RuntimeError):
                verify_shells(data.replace(old,new,1),pids)

    def test_wrong_teardown_or_uart(self):
        data,pids=transcripts()
        for old,new in [("keys=90","keys=91"),("keys=54","keys=55"),("signal=1","signal=9"),("closed=1","closed=0"),
                        ("paints=5","paints=0"),("M_QUIT","SIGKILL"),("TermView","CaribeOS:~$")]:
            with self.subTest(new=new),self.assertRaises(RuntimeError):
                verify_shells(data.replace(old,new,1),pids)
        with self.assertRaises(RuntimeError):
            verify_shells(data+"\n5.3.5(1)-release\n",pids)

    def test_real_foreground_children(self):
        data,pids=transcripts()
        for old,new in [("/bin/tty ","/bin/ls "),("/bin/wc ","/bin/cat "),
                        ("child pid=19 entered U-mode cpu=0","child pid=19 entered U-mode cpu=1"),
                        ("pid=23 parent=12","pid=23 parent=11"),("exit signal=2","exit signal=9"),
                        ("pid=21 state=ZOMBIE","pid=19 state=ZOMBIE"),("keys=143","keys=144")]:
            with self.subTest(new=new),self.assertRaises(RuntimeError):
                verify_shells(data.replace(old,new,1),pids)
        for leak in ("/dev/pts/0","NAME=CaribeOS","cat caribe.note"):
            with self.subTest(leak=leak),self.assertRaises(RuntimeError):
                verify_shells(data+"\n"+leak+"\n",pids)

    def test_rgb(self):
        expected=json.loads(ORACLE.read_text())["sha256"]
        frames={name:{"rgb":value} for name,value in expected.items()}
        check_scanouts(frames,expected)
        with self.assertRaises(RuntimeError):
            bad=dict(expected,cleared=expected["sigint"])
            check_scanouts({name:{"rgb":value} for name,value in bad.items()},bad)
        frames["start3"]["rgb"]=expected["minimized"]
        with self.assertRaises(RuntimeError): check_scanouts(frames,expected)
        with self.assertRaises(RuntimeError): check_scanouts(frames,dict(expected,start3=expected["minimized"]))

    def test_ownership_balance(self):
        ok=dict(version=1,process_live=2,zombies=0,exec_arenas=2,user_pages=47,
                backing_alloc=71,backing_free=24,pipes=0,signal_frames=0,signal_failures=0,
                image_loans=0,image_frames=256,image_free=3712,image_loans_peak=464)
        self.assertEqual(check_resources(ok)["image_loans_peak"],464)
        prefix=b"[linux-exec] pooled image slots="
        self.assertEqual(pool_size(prefix+b"12 frames=3968\n"),3968)
        desktop=pool_size(prefix+b"16 frames=3840\r\n")
        self.assertEqual(check_resources(dict(ok,image_free=3584),True,desktop)["image_loans_peak"],464)
        with self.assertRaises(RuntimeError): check_resources(ok,True,desktop)
        for invalid in (b"",prefix+b"16 frames=3968",prefix+b"12 frames=3840",
                        (prefix+b"16 frames=3840\n")*2):
            with self.assertRaises(RuntimeError): pool_size(invalid)
        for key in ("zombies","process_live","exec_arenas","image_loans","image_frames",
                    "image_free","user_pages","pipes","signal_frames","signal_failures"):
            with self.subTest(key=key),self.assertRaises(RuntimeError):
                check_resources(dict(ok,**{key:ok[key]+1}))
        with self.assertRaises(RuntimeError): check_resources(ok,False)
