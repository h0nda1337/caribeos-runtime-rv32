# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Clock receipt parser tests. The QEMU matrix is separate."""
from datetime import datetime, timezone
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    gate=runpy.run_path(str(SCRIPTS/"test-syllable-clock.py"))
    verify=gate["verify"]
    from syllable_panel import clock_change,verify_clock


def sample(utc):
    ns=f"{utc*1000000000:016x}"
    source=f"google,goldfish-rtc UTC ns={ns[:8]}:{ns[8:]}" if utc else "no virt RTC; uptime only"
    lines=["[XNU-CaribeOS] clock: "+source]
    if 0<utc<=0x7fffffff:
        lines.append(f"[XNU-CaribeOS] Mach calendar UTC seconds={utc}")
    for pid,path in enumerate(("/tests/clock","/bin/date"),3):
        lines.extend([f"[linux-process] fork child pid={pid} entered U-mode cpu=0",
                      f"[linux-exec] execve path={path} transactional commit pid={pid} generation=1 ok PASS",
                      f"[linux-process] pid={pid} state=ZOMBIE closed-fds=3"])
    status="EOVERFLOW" if utc>0x7fffffff else "OK"
    lines.extend([f"[clock] UTC={utc} boot={utc} mono=0 elapsed_ns=30000000 time32={status} PASS",
                  datetime.fromtimestamp(utc,timezone.utc).strftime("%Y-%m-%d,%H:%M:%S"),
                  f"CLOCK_STATUS=0,0,{utc}.500000"])
    return "\r\n".join(lines)+"\r\n"


class ClockReceipts(unittest.TestCase):
    def test_supported_calendar_and_overflow(self):
        for utc in (0,1709224200,0x7fffffff,0x80000000,2214132322):
            self.assertEqual(verify(sample(utc),utc,utc+1,not utc)["utc"],utc)

    def test_bad_timestamps_and_processes(self):
        utc=1709224200
        trace=sample(utc)
        for old,new in (("boot=1709224200","boot=0"),("mono=0","mono=100"),
                        ("time32=OK","time32=EOVERFLOW"),("30000000","29999999"),
                        ("cpu=0","cpu=1"),("0,0,","0,1,"),("2024-02-29","2024-03-01"),
                        ("seconds=1709224200","seconds=1709224300"),
                        ("pid=4","pid=3"),("google,","other,")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                verify(trace.replace(old,new),utc,utc+1,False)
        for bad in (trace*2,trace+"[clock] FAIL",sample(0)):
            with self.assertRaises(RuntimeError):
                verify(bad,utc,utc+1,False)

    def test_no_fallback_for_a_valid_device(self):
        with self.assertRaises(RuntimeError):
            verify(sample(0),0,10,False)
        with self.assertRaises(RuntimeError):
            verify(sample(1709224200),1709224200,1709224202,True)
        with self.assertRaises(RuntimeError):
            verify(sample(2214132322)+"[XNU-CaribeOS] Mach calendar UTC seconds=1\n",
                   2214132322,2214132323,False)


class PanelReceipts(unittest.TestCase):
    def test_passive_click_only_changes_widget(self):
        with patch("syllable_panel.ImageChops.difference") as diff:
            bbox=diff.return_value.getbbox
            bbox.return_value=(729,11,737,20)
            clock_change(None,None,seconds=True)
            for invalid in (None,(0,0,1,1),(650,0,800,31),(300,14,680,32)):
                bbox.return_value=invalid
                with self.assertRaises(RuntimeError):
                    clock_change(None,None)
            bbox.return_value=(671,9,779,20)
            clock_change(None,None)
            with self.assertRaises(RuntimeError):
                clock_change(None,None,seconds=True)

    def test_clock_lifecycle_and_date_parent(self):
        result={"shells":[dict(pid=8,keys=12,signal=1)],
                "editors":[dict(path="/usr/lib/caribe.note",bytes=65)]}
        trace="""[XNU-CaribeOS] Mach calendar UTC seconds=1709210710
[AppServer] WR_RENDER blits=70 presents=1
[linux-clone] real task/thread child pid=9 parent=8 affinity=cpu0
[linux-process] fork child pid=9 entered U-mode cpu=0
[linux-exec] execve path=/bin/date transactional commit pid=9 generation=1 ok PASS
[linux-process] pid=9 state=ZOMBIE closed-fds=3
[menu] opened by application controller
[DockClock] attached UTC=1709210713
[menu] window worker joined PASS
[Dock] dispatched action=43534f50 after menu join
[menu] opened by application controller
[menu] window worker joined PASS
[Dock] dispatched action=43534c47 after menu join
[DockClock] detached ticks=40 changes=10 switches=3
"""
        self.assertEqual(verify_clock(trace,result)["datePid"],9)
        self.assertEqual(verify_clock(trace,result)["firstBatchBlits"],70)
        with self.assertRaises(RuntimeError):
            verify_clock(trace+"AppServer: native scanout failed (errno 5)\n",result)
        for old,new in (("parent=8","parent=2"),("ticks=40","ticks=1"),("changes=10","changes=1"),
                        ("blits=70","blits=1"),("presents=1","presents=2"),
                        ("switches=3","switches=4"),("detached","missing"),("UTC=1709210713","UTC=0"),
                        ("window worker joined PASS","early action")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                verify_clock(trace.replace(old,new),result)
