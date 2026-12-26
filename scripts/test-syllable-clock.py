#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Clock/calendar checks across real CBX boots. Never changes the host clock."""
import argparse
from datetime import datetime, timezone
import json
import re
import subprocess
import sys
import time

from syllable_apps import sha
from syllable_probe import KERNEL, SECURE, boot_banner, resource_snapshot
from syllable_session import BUILD, ROOT, guest, private_disk


def fixture_dtb(path,properties):
    subprocess.run(["qemu-system-riscv32","-M",f"virt,dumpdtb={path}",
                    "-cpu","rv32,f=false,d=false,h=false,zfa=false","-smp","1","-m","256",
                    "-bios","default","-kernel",BUILD/"caribe_rv32.elf",
                    "-display","none","-serial","none"],check=True,cwd=ROOT)
    read=["dtc","-q","-I","dtb","-O","dts",path]
    dts=subprocess.check_output(read)+("\n&{/soc/rtc@101000} { "+properties+" };\n").encode()
    subprocess.run(["dtc","-q","-I","dts","-O","dtb","-o",path,"-"],input=dts,check=True)
    subprocess.check_output(read)


def epoch(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp())


def verify(trace,expected,until,disabled):
    def one(pattern):
        hits=re.findall("^"+pattern+r"\r?$",trace,re.M)
        if len(hits)!=1:
            raise RuntimeError("ambiguous or missing clock marker: "+pattern)
        return hits[0]

    values=one(r"\[clock\] UTC=(\d+) boot=(\d+) mono=(\d+) elapsed_ns=(\d+) time32=(OK|EOVERFLOW) PASS")
    utc,btime,mono,elapsed=map(int,values[:4])
    bash=int(one(r"CLOCK_STATUS=0,0,(\d+)\.\d{6}"))
    date=epoch(one(r"(\d{4}-\d\d-\d\d,\d\d:\d\d:\d\d)").replace(",","T"))
    if (not expected<=utc<=date<=bash<=until or abs(utc-btime-mono)>1 or
            mono>60 or elapsed<30000000 or "[clock] FAIL" in trace):
        raise RuntimeError("inconsistent RTC, uptime, Bash or date")
    overflow=utc>0x7fffffff
    if (values[-1]=="EOVERFLOW")!=overflow:
        raise RuntimeError("legacy time32 result")
    source=one(r"\[XNU-CaribeOS\] clock: (.*\S)")
    calendars=re.findall(r"^\[XNU-CaribeOS\] Mach calendar UTC seconds=(\d+)\r?$",trace,re.M)
    if disabled:
        if source!="no virt RTC; uptime only" or btime or calendars:
            raise RuntimeError("unusable RTC must not initialize calendar")
    else:
        sample=re.fullmatch(r"google,goldfish-rtc UTC ns=([0-9a-f]{8}):([0-9a-f]{8})",source)
        if not sample:
            raise RuntimeError("missing Goldfish sample")
        seconds=int("".join(sample.groups()),16)//1000000000
        if not expected<=seconds<=utc or abs(seconds-btime)>3:
            raise RuntimeError("sample and epoch mismatch")
        if overflow:
            if calendars: raise RuntimeError("wrapped legacy Mach calendar")
        elif len(calendars)!=1 or not seconds<=int(calendars[0])<=utc:
            raise RuntimeError("missing or inconsistent Mach calendar")
    execs=re.findall(r"^\[linux-exec\] execve path=(/tests/clock|/bin/date) transactional commit pid=(\d+) generation=1 .* PASS\r?$",trace,re.M)
    if [path for path,pid in execs]!=["/tests/clock","/bin/date"] or len({pid for _,pid in execs})!=2:
        raise RuntimeError("missing independent processes")
    for _,pid in execs:
        if (trace.count(f"[linux-process] fork child pid={pid} entered U-mode cpu=0")!=1 or
                trace.count(f"[linux-process] pid={pid} state=ZOMBIE ")!=1):
            raise RuntimeError("wrong CPU or child lifecycle")
    return dict(utc=utc,btime=btime,monotonic=mono,bash=bash,date=date,elapsedNs=elapsed,
                time32=values[-1],source=source,machSeconds=None if not calendars else int(calendars[0]))


def boot(disk,out,name,smp,bios,base,properties=None):
    dest=out/name
    dest.mkdir(exist_ok=True)
    dtb=None
    if properties:
        if smp!=1 or bios!="default": raise ValueError("alternate DTB is single-hart virt")
        dtb=dest/"virt.dtb"
        fixture_dtb(dtb,properties)
    start=int(time.time())
    with guest(disk,smp,bios,dest,None,native_pty=True,desktop_limits=True,exec_pool=True,
               rtc_base=base,dtb=dtb) as (uart,wait,serial):
        firmware=boot_banner(serial,name,smp,bios)
        before=resource_snapshot(uart,wait,serial)
        mark=len(serial)
        uart.sendall(b"/tests/clock; rc=$?; date -u +%F,%T; echo CLOCK_STATUS=$rc,$?,$EPOCHREALTIME\n")
        hit=wait(rb"^CLOCK_STATUS=[^\r\n]*\r?\n",mark,20)
        wait(rb"bash-5\.3\$ ",hit.end())
        after=resource_snapshot(uart,wait,serial)
        if after["image_free"]!=before["image_free"]:
            raise RuntimeError("unreturned clock image frames")
        mark=len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",mark)
        if properties: low,high=0,60
        elif base: low,high=epoch(base)-1,epoch(base)+60
        else: low,high=start-2,int(time.time())+2
        result=verify(serial.decode(errors="replace"),low,high,dtb is not None)
    print(name,"PASS",result["utc"],result["time32"],flush=True)
    return dict(case=name,rtcBase=base,firmware=firmware,dtb=None if not dtb else sha(dtb),
                serialSha256=sha(dest/"serial.txt"),**result)


def run(matrix,kernel):
    initrd=BUILD/"initrd-tools.img"
    out=BUILD/("syllable-clock-gates" if matrix else "syllable-clock-dev")
    out.mkdir(exist_ok=True)
    report=out/"verification.json"
    report.write_text('{"result":"RUNNING"}\n')
    try:
        subprocess.run(["make","build/initrd-tools.img","PYTHON="+sys.executable.replace("\\","/")],
                       cwd=ROOT,check=True)
        cases=[("host",1,"default",None),("time64",2,"default","2040-02-29T12:45:22")]
        if matrix:
            cases+=[
                ("secure",2,str(SECURE),"2024-02-29T16:30:00"),
                ("disabled",1,"default",None,'status="disabled";'),
                ("high-address",1,"default",None,"reg=<1 0x101000 0 0x1000>;"),
                ("high-size",1,"default",None,"reg=<0 0x101000 1 0x1000>;"),
                ("wrong-base",1,"default",None,"reg=<0 0x100000 0 0x1000>;"),
                ("wrong-device",1,"default",None,'compatible="caribe,test-rtc";'),
                ("absent-reg",1,"default",None,"/delete-property/ reg;"),
            ]
        with private_disk(kernel,initrd) as disk:
            images=dict(kernel=kernel,boot=BUILD/"caribe_rv32.elf",initrd=initrd,disk=disk)
            if matrix: images["secureFirmware"]=SECURE
            hashes={k:sha(v) for k,v in images.items()}
            runs=[boot(disk,out,*case) for case in cases]
            if any(sha(v)!=hashes[k] for k,v in images.items()):
                raise RuntimeError("clock inputs changed")
        report.write_text(json.dumps(dict(result="PASS",runs=runs,**hashes),indent=2)+"\n")
    except Exception as exc:
        report.write_text(json.dumps(dict(result="FAIL",errorType=type(exc).__name__))+"\n")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--matrix",action="store_true")
    run(parser.parse_args().matrix,KERNEL)
