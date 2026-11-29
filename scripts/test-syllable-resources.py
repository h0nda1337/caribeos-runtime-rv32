#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Verify actual resource streams from the current XNU process image."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
WS=ROOT.parent.parent
KERNEL=WS/"xnu-2050.48.11"
BUILD=ROOT/"build"
STAGE=BUILD/"syllable-filebrowser-frontier/filebrowser"
KIMAGE=KERNEL/"BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-self-image.elf"
MARKERS=("[syllable-resource] original File/Resources/Catalog: 8 PNG, 10 catalogs, English and Spanish PASS",
         "[syllable-resource] exec: distinct image, spoofed argv ignored, no resource section PASS",
         "[syllable-resource] inherited image before exec, parent image unchanged after wait PASS")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare_about(scanouts):
    old=ROOT/"docs/evidence/syllable-server-label-20261129"
    prefix="securesbi-smp2-imacsu-label-"
    files=sorted(old.glob(prefix+"*.png"))
    if len(files)!=12 or any(scanouts.get(p.name[len(prefix):])!=sha(p) for p in files):
        raise RuntimeError("graphics regression differs from retained guest frames")
    return len(files)


def boot(disk, smp, bios, dest):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        listener.listen()
        port=listener.getsockname()[1]
        flags=(["smp-start","smp-gate-f"] if smp==2 else [])+["native-threads","native-futex","native-heap","process-gate-11"]
        cmd=["qemu-system-riscv32","-M","virt","-cpu","rv32,f=false,d=false,h=false,zfa=false","-m","256",
             "-smp",str(smp),"-bios",bios,"-kernel",BUILD/"caribe_rv32.elf","-display","none","-monitor","none",
             "-serial",f"tcp:127.0.0.1:{port}","-drive",f"if=none,file={disk},format=raw,id=vd0",
             "-device","virtio-blk-device,drive=vd0","-snapshot","-no-reboot","-append"," ".join(flags)]
        serial=bytearray()
        with (dest/"qemu.log").open("wb") as log, subprocess.Popen(cmd,cwd=ROOT,stdout=log,stderr=log) as proc:
            try:
                listener.settimeout(15)
                uart,_=listener.accept()
                with uart:
                    uart.settimeout(1)
                    def wait(pattern, start=0, seconds=60):
                        deadline=time.monotonic()+seconds
                        while time.monotonic()<deadline:
                            match=re.search(pattern,serial[start:],re.M)
                            if match: return match
                            try: data=uart.recv(32768)
                            except socket.timeout: continue
                            if not data: break
                            serial.extend(data)
                        raise RuntimeError("UART marker missing: "+repr(pattern))
                    wait(rb"bash-5\.3\$ ")
                    start=len(serial)
                    uart.sendall(b"/bin/resource-reader; echo RESOURCE_STATUS=$?\n")
                    if wait(rb"^RESOURCE_STATUS=(\d+)\r?$",start)[1]!=b"0":
                        raise RuntimeError("resource reader failed: "+serial[start:].decode(errors="replace")[-1700:])
                    uart.sendall(b"exit 0\n")
                    wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",start)
            finally:
                if proc.poll() is None: proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait()
                (dest/"serial.txt").write_bytes(serial)
    lines=serial.decode(errors="replace").splitlines()
    hits=[l for l in lines if l.startswith("[syllable-resource]")]
    if hits!=list(MARKERS) or not any("HFS+ native boot via virtio-blk" in l for l in lines) or not any(
            "MMU Sv32" in l for l in lines) or (smp==2 and not any("dual-processor kernel scheduler and RV32A locks PASS" in l for l in lines)):
        raise RuntimeError("guest proof incomplete")
    banner=next(l for l in lines if l.startswith("OpenSBI v"))
    if ("securesbi" in banner.lower())!=(bios!="default"): raise RuntimeError("wrong firmware banner")
    return {"markers":hits,"serialSha256":sha(dest/"serial.txt"),"bashExit":0,"banner":banner}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--no-build",action="store_true",help="use already built local artifacts")
    p.add_argument("--with-about",action="store_true",help="also boot the existing graphical regression on the new kernel")
    args=p.parse_args()
    os.environ["PATH"]=os.pathsep.join([str(WS/"msys64/ucrt64/bin"),str(WS/"msys64/usr/bin"),os.environ["PATH"]])
    for k in ("TEMP","TMP","TMPDIR"): os.environ[k]=str(WS/"tmp")
    out=BUILD/"syllable-resource-gates"; out.mkdir(parents=True,exist_ok=True)
    result=out/"verification.json"
    result.write_text('{"result":"RUNNING"}\n')
    def run(cmd): subprocess.run(cmd,cwd=ROOT,check=True)
    if not args.no_build:
        for script,opts in (("riscv32-make-osfmk.ps1",["-ForceRiscv32Sources","linux_syscall,native_ipc","-Target","linux_syscall.o"]),
                            ("riscv32-link-full-stage0.ps1",["-Variant","self-image","-SkipObjectRefresh"])):
            run(["powershell","-NoProfile","-File",KERNEL/"tools"/script,*opts])
        run([sys.executable,ROOT/"scripts/audit-syllable-server-compile.py","--filebrowser-resources"])
        if args.with_about:
            run([sys.executable,ROOT/"scripts/audit-syllable-server-compile.py","--label-session"])
    run(["make","build/initrd-resources.img","PYTHON="+Path(sys.executable).as_posix()])
    info=json.loads((STAGE/"frontier.json").read_text())
    if sha(STAGE/"resource-session.elf")!=info["resources"]["imageSha256"]:
        raise RuntimeError("reader not from recorded build")
    evidence={"result":"RUNNING","upstream":info["revision"],"entries":info["resources"]["entries"],
              "artifacts":{p.name:sha(p) for p in (KIMAGE,STAGE/"resource-session.elf",STAGE/"resource-reader.elf",
                            BUILD/"caribe_rv32.elf",BUILD/"initrd-resources.img")},"runs":[]}
    with tempfile.TemporaryDirectory(dir=BUILD) as folder:
        disk=Path(folder)/"private.img"
        shutil.copyfile(ROOT/"hfsplus.img",disk)
        updater=[sys.executable,ROOT/"scripts/update-hfs-kernel.py",disk]
        run([*updater,KIMAGE,"--allow-grow"])
        run([*updater,BUILD/"initrd-resources.img","--path","/initrd.img","--allow-grow"])
        secure=WS/"securesbi/build/platform/generic/firmware/fw_dynamic.bin"
        for smp,bios in ((1,"default"),(2,"default"),(2,str(secure))):
            firmware="opensbi" if bios=="default" else "securesbi"
            dest=out/f"{firmware}-smp{smp}"; dest.mkdir(exist_ok=True)
            row=boot(disk,smp,bios,dest)
            evidence["runs"].append(dict(row,firmware=firmware,smp=smp,
                                         **({"firmwareSha256":sha(secure)} if bios!="default" else {})))
            print(dest.name,"PASS",flush=True)
        if args.with_about:
            run(["make","build/initrd-label.img","PYTHON="+Path(sys.executable).as_posix()])
            run([*updater,BUILD/"initrd-label.img","--path","/initrd.img","--allow-grow"])
            run([sys.executable,ROOT/"scripts/test-graphics.py","--smp","2","--bios",secure,
                 "--cpu","rv32,f=false,d=false,h=false,zfa=false","--label-disk",disk,"--self-image-kernel"])
            case="securesbi-smp2-imacsu-label-self-image"
            report=json.loads((BUILD/"graphics-tests"/case/"result.json").read_text())
            if report["result"]!="PASS" or report["artifactSha256"]["xnu"]!=sha(KIMAGE):
                raise RuntimeError("graphical self-image regression did not pass on the same kernel")
            evidence["aboutRegression"]={"case":case,"scanouts":report["screenshots"],"about":report["originalAppServer"]["about"],
                                         "identicalBaselineFrames":compare_about(report["screenshots"])}
    evidence["result"]="PASS"
    result.write_text(json.dumps(evidence,indent=2)+"\n")


if __name__=="__main__":
    try: main()
    except Exception as exc:
        result=BUILD/"syllable-resource-gates/verification.json"
        if result.parent.exists():
            result.write_text(json.dumps({"result":"FAIL","errorType":type(exc).__name__})+"\n")
        raise
