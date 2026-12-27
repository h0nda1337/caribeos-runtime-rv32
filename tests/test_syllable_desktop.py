# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Synthetic receipt parser tests, not evidence of a running GUI."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    receipt=runpy.run_path(str(SCRIPTS/"test-syllable-desktop.py"))["session_receipt"]
    from syllable_dock import session_receipt as dock_receipt


def lifecycle(dock=False,apps=("FileBrowser","About"),stacked=False):
    lines=["OpenSBI v1.9-securesbi", "dual-processor kernel scheduler and RV32A locks PASS",
           "HFS+ native boot via virtio-blk","MMU Sv32","config=read-only-initrd; pid=4",
           "[AppServer] native request port 66 ready","[session] verified AppServer pid=5 port=66",
           "[session] registered Desktop pid=6"]
    programs=[("caribe-session",4,1),("SyllableSession",4,2),("appserver",5,1)]
    if dock:
        programs.extend([("Dock",8,1),("Desktop",6,1)])
        programs.extend((app,pid,1) for pid,app in enumerate(apps,10))
        sample="ports=0/32 messages=0/64 sync=1/112 objects=0 views=0"
        lines.extend(["[session] registered Dock pid=8","[Dock] window worker joined PASS",
                      "[syllable-label] client=11 server=5 worker=47 machine=riscv32",
                      "[syllable-label] paint=47 epoch=0",
                      "[session] capacity ports=32 sync=112 objects=32 views=64",
                      "[session] baseline "+sample,
                      "[session] sampled-high ports=20/32 messages=4/64 sync=78/112 objects=20 views=40",
                      "[session] final "+sample])
        for action in ("43534f50","43534142","43534c47"):
            lines.extend(["[menu] opened by application controller","[menu] window worker joined PASS",
                          f"[Dock] dispatched action={action} after menu join"])
    else:
        programs.extend([("Desktop",6,1),("FileBrowser",7,1)])
    for image,pid,gen in programs:
        lines.append(f"[linux-exec] execve path=/bin/{image} transactional commit pid={pid} generation={gen} type=EXEC PASS")
        if pid==4: continue
        name="AppServer" if pid==5 else image
        lines.append(f"[gui-heap] pid={pid} musl locks enabled before first worker")
        lines.extend([f"child pid={pid} parent=4 affinity=cpu0",f"fork child pid={pid} entered U-mode cpu=0",
                      f"[session] started {name} pid={pid}"])
        if stacked and name in apps:
            lines.append(f"[session] registered {name} pid={pid}")
            continue
        lines.append(f"[session] reaped {name} pid={pid} exit=0")
        if pid!=5: lines.append(f"[AppServer] joined app worker owner={pid}")
    if stacked:
        lines.extend(["[AppServer] frame acknowledged pid=10 border=273,150,781,560",
                      "[AppServer] frame acknowledged pid=11 border=60,306,415,493",
                      "[syllable-label] paint=47 epoch=1",
                      "[FileBrowser] layout generation=2 path=/usr/lib icons=3 error=0"])
        for entry in ("caribe.note","process-fd-fixture","bash-smoke.sh"):
            lines.append("[FileBrowser] entry generation=2 type=f name="+entry)
        for pid,name in enumerate(apps,10):
            lines.extend([f"[session] stop {name} pid={pid} via M_QUIT",
                          f"[AppServer] joined app worker owner={pid}",
                          f"[session] reaped {name} pid={pid} exit=0"])
        lines.append("[syllable-label] decoration-close=0 detached=1 joined=1 PASS")
    for entry in ("CaribeOS","Documents"):
        lines.append(f"[Desktop] entry generation=1 type=d name={entry}")
    for entry in (("d name=lib","d name=bin") if dock else ("f name=os-release","f name=caribe-release")):
        lines.append("[FileBrowser] entry generation=1 type="+entry)
    lines.extend(["[FileBrowser] window worker joined and shared areas released PASS"]*
                 (apps.count("FileBrowser") if dock else 1))
    lines.extend(["[Desktop] window worker joined PASS",
                  "[session] all clients reaped, shared areas back to baseline PASS",
                  "[AppServer] request port closed","Bash exited status=0 and PID1 reaped PID2 PASS"])
    return "\r\n".join(lines).encode()


class DesktopGuards(unittest.TestCase):
    def test_distinct_children_and_same_selector_pid(self):
        self.assertEqual(receipt(lifecycle(),2,True)["pids"],
                         dict(SyllableSession=4,AppServer=5,Desktop=6,FileBrowser=7))

    def test_incomplete_or_misattributed_logs_cannot_pass(self):
        trace=lifecycle()
        for old,new in ((b"owner=7",b"owner=77"),(b"port=66",b"port=660"),(b"pid=6 exit=0",b"pid=6 exit=4"),
                        (b"generation=2",b"generation=1"),(b"affinity=cpu0",b"affinity=cpu1"),
                        (b"dual-processor",b"missing"),(b"caribe-release",b"stale"),
                        (b"shared areas back",b"not back")):
            with self.subTest(marker=old),self.assertRaises(RuntimeError):
                receipt(trace.replace(old,new),2,True)
        with self.assertRaises(RuntimeError):
            receipt(trace,2,False)
        with self.assertRaises(RuntimeError):
            receipt(trace+b"\n[AppServer] rejected render",2,True)
        with self.assertRaises(RuntimeError):
            receipt(trace+b"\nIconView: label measurement failed errno=110",2,True)

    def test_dock_launch_receipt_and_optional_live_clients(self):
        proof=dock_receipt(lifecycle(True),2,True)
        self.assertEqual(proof["menus"],3)
        self.assertEqual(proof["sampledHigh"]["sync"],78)
        self.assertEqual(proof["pids"]["About"],11)
        for apps in ((),("About",),("About","FileBrowser","About","FileBrowser")):
            with self.subTest(apps=apps):
                live=dock_receipt(lifecycle(True,apps),2,True,True)
                self.assertEqual(len(live["pids"]),4+len(apps))

    def test_desktop_limits_are_boot_specific(self):
        trace=lifecycle(True)
        with self.assertRaises(RuntimeError):
            dock_receipt(trace,2,True,expanded=True)
        trace=(trace.replace(b"ports=32 sync=112 objects=32 views=64",b"ports=56 sync=192 objects=63 views=126")
               .replace(b"/32 ",b"/56 ").replace(b"/112 ",b"/192 "))
        self.assertEqual(dock_receipt(trace,2,True,expanded=True)["capacity"]["views"],126)
        with self.assertRaises(RuntimeError):
            dock_receipt(trace,2,True)
        for old,new in ((b"20/56",b"20/32"),(b"20/56",b"57/56"),(b"4/64",b"65/64"),
                        (b"78/192",b"193/192"),(b"objects=20",b"objects=64"),(b"views=40",b"views=127")):
            with self.subTest(incorrect=new),self.assertRaises(RuntimeError):
                dock_receipt(trace.replace(old,new),2,True,expanded=True)

    def test_workspace_requires_owned_moves_input_and_managed_exit(self):
        trace=lifecycle(True,stacked=True)
        self.assertEqual(dock_receipt(trace,2,True,stacked=True)["pids"]["About"],11)
        for old,new in ((b"pid=10 border",b"pid=11 border"),(b"60,306",b"60,310"),
                        (b"paint=47 epoch=1",b"paint=46 epoch=1"),(b"caribe.note",b"other"),
                        (b"path=/usr/lib",b"path=/usr/bin"),(b"decoration-close=0",b"decoration-close=1"),
                        (b"via M_QUIT",b"via M_QUIT_NACK"),(b"registered About",b"unregistered About")):
            with self.subTest(marker=old),self.assertRaises(RuntimeError):
                dock_receipt(trace.replace(old,new,1),2,True,stacked=True)

    def test_task_events_require_the_registered_dock_and_real_window_owners(self):
        events=b"""[tasks] registered Dock pid=8 supervisor=4
[tasks] add target=201 visible=1 minimized=0
[tasks] update target=201 visible=0 minimized=1
[tasks] activate target=201 owner=10 restore=1 visible=1
[tasks] update target=201 visible=1 minimized=0
[tasks] add target=220 visible=1 minimized=0
[tasks] activate target=201 owner=10 restore=0 visible=1
[tasks] activate target=220 owner=11 restore=0 visible=1
[tasks] update target=220 visible=0 minimized=1
[tasks] activate target=220 owner=11 restore=1 visible=1
[tasks] update target=220 visible=1 minimized=0
[tasks] activate target=201 owner=10 restore=0 visible=1
[tasks] remove target=201 visible=0 minimized=0
[tasks] remove target=220 visible=0 minimized=0
[Dock] task target=201 minimized=0 title=/usr
[Dock] task target=201 minimized=1 title=/usr
[Dock] task target=201 minimized=0 title=/usr
[Dock] task target=220 minimized=0 title=Acerca de CaribeOS
[Dock] task target=220 minimized=1 title=Acerca de CaribeOS
[Dock] task target=220 minimized=0 title=Acerca de CaribeOS
[Dock] task removed target=201
[Dock] task removed target=220
"""
        trace=lifecycle(True)+b"\n"+events
        proof=dock_receipt(trace,2,True,tasks=True)
        self.assertEqual(proof["taskTargets"],{"FileBrowser":201,"About":220})
        self.assertEqual((proof["activations"],proof["restores"]),(5,2))
        for old,new in ((b"supervisor=4",b"supervisor=6"),(b"add target=220",b"add target=201"),
                        (b"owner=11 restore=1",b"owner=10 restore=1"),(b"restore=1",b"restore=0"),
                        (b"minimized=1 title=/usr",b"minimized=0 title=/usr"),
                        (b"task removed target=201",b"missing"),(b"remove target=220",b"remove target=201")):
            with self.subTest(marker=old),self.assertRaises(RuntimeError):
                dock_receipt(trace.replace(old,new,1),2,True,tasks=True)
        with self.assertRaises(RuntimeError):
            dock_receipt(trace+b"[tasks] activate target=201 owner=10 restore=1 visible=1\n",2,True,tasks=True)


    def test_untrusted_or_incomplete_dock_receipt(self):
        trace=lifecycle(True)
        for old,new in ((b"registered Dock pid=8",b"registered Dock pid=9"),
                        (b"sync=78/112",b"sync=113/112"),(b"final ports=0",b"final ports=1"),
                        (b"views=40",b"views=65"),(b"joined app worker owner=10",b"no worker"),
                        (b"[menu] window worker joined PASS",b"menu left open"),
                        (b"reaped About pid=11",b"reaped About pid=10"),
                        (b"paint=47",b"paint=48"),
                        (b"[gui-heap] pid=5",b"[gui-heap] pid=17"),
                        (b"[Dock] window worker joined PASS",b"input event loss")):
            with self.subTest(marker=old),self.assertRaises(RuntimeError):
                dock_receipt(trace.replace(old,new,1),2,True)
        with self.assertRaises(RuntimeError):
            dock_receipt(trace+b"\nfailed to load keymap",2,True)
