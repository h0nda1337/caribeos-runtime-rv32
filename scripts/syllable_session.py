# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Shared private-disk QEMU console for the Syllable guest gates."""
from contextlib import contextmanager
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/"build"


@contextmanager
def private_disk(kernel,initrd):
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        disk=shutil.copyfile(ROOT/"hfsplus.img",Path(tmp)/"private.img")
        update=[sys.executable,ROOT/"scripts/update-hfs-kernel.py",disk]
        subprocess.run([*update,kernel,"--allow-grow"],check=True)
        subprocess.run([*update,initrd,"--path","/initrd.img","--allow-grow"],check=True)
        yield disk


@contextmanager
def guest(disk,smp,bios,dest,display,visible=False,*,summarize=True,native_heap=True,native_pty=False,
          exec_pool=False,desktop_limits=False,legacy_areas=False,rtc_base=None,dtb=None,work=False,
          native_surfaces=False,on_disk=False):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        listener.listen()
        port=listener.getsockname()[1]
        flags=(["smp-start","smp-gate-f"] if smp==2 else [])+["native-threads","native-futex"]
        if native_heap: flags.append("native-heap")
        if native_pty: flags.append("native-pty")
        if exec_pool: flags.append("native-exec-pool")
        if desktop_limits: flags.append("native-desktop")
        if work: flags.append("native-work")
        flags.append("process-gate-11")
        if (display or native_surfaces) and not legacy_areas: flags.append("native-surfaces")
        if summarize: flags.append("cbx-blk-summary")
        cmd=["qemu-system-riscv32","-M","virt","-cpu","rv32,f=false,d=false,h=false,zfa=false","-m","256",
             "-smp",str(smp),"-bios",bios,"-kernel",BUILD/"caribe_rv32.elf","-display","sdl" if visible else "none","-monitor","none",
             "-serial",f"tcp:127.0.0.1:{port}","-drive",f"if=none,file={disk},format=raw,id=vd0",
             "-device","virtio-blk-device,drive=vd0","-snapshot","-no-reboot"]
        if not on_disk:
            cmd+=["-append"," ".join(flags)]
        serial=bytearray()
        if rtc_base is not None:
            cmd+=["-rtc",f"base={rtc_base},clock=vm"]
        if dtb is not None:
            cmd+=["-dtb",dtb]
        if display: cmd+=display.options()
        with (dest/"qemu.log").open("wb") as log, (dest/"serial.txt").open("wb") as trace, \
                subprocess.Popen(cmd,cwd=ROOT,stdout=log,stderr=log) as proc:
            try:
                listener.settimeout(15)
                uart,_=listener.accept()
                with uart:
                    uart.settimeout(1)
                    def wait(pattern,start=0,seconds=60):
                        deadline=time.monotonic()+seconds
                        matcher=re.compile(pattern,re.M)
                        cursor=start
                        while time.monotonic()<deadline:
                            match=matcher.search(serial,cursor)
                            if match:
                                trace.flush()
                                return match
                            # UART markers are short. Don't rescan the entire HFS+ boot
                            # transcript for each TCP fragment received from QEMU.
                            cursor=max(start,len(serial)-4096)
                            try: data=uart.recv(32768)
                            except socket.timeout: continue
                            if not data: break
                            serial.extend(data)
                            trace.write(data)
                            if start: trace.flush()
                            if any(s in serial[max(0,len(serial)-len(data)-100):] for s in
                                   (b"panic(cpu",b"fatal user signal",b"unexpected trap")):
                                # XNU prints the fault, sepc and stval in separate UART writes.
                                # Retain the rest of the diagnostic without waiting on a dead CPU.
                                stop=time.monotonic()+1
                                while time.monotonic()<stop:
                                    try: tail=uart.recv(8192)
                                    except socket.timeout: break
                                    if not tail: break
                                    serial.extend(tail)
                                    trace.write(tail)
                                trace.flush()
                                raise RuntimeError("guest failure: "+str(dest/"serial.txt"))
                        raise RuntimeError("UART marker missing: "+repr(pattern))
                    wait(rb"^\[startup\] " if on_disk else rb"bash-5\.3\$ ",seconds=150)
                    yield uart,wait,serial
            finally:
                if display: display.close()
                if proc.poll() is None: proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait()
