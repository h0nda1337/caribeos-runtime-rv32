#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Boot the RV32 PTY probe and a second interactive GNU Bash beneath XNU."""
import re
from syllable_apps import sha
from syllable_probe import boot_banner, run
from syllable_session import guest

DISCIPLINE="[pty] discipline canonical/EOF raw echo vector-IO backpressure=8192 UART-isolated last-close PASS"
OFF="[pty] disabled ENOENT console preserved PASS"


def check_probe(text,enabled):
    records=[line for line in text.splitlines() if line.startswith("[pty]")]
    execs=re.findall(r"^\[linux-exec\] execve path=/bin/bash transactional commit pid=(\d+) generation=1 .* PASS\r?$",text,re.M)
    if re.search(r"PTY> |XNU-5\.3|panic\(cpu|fatal user signal|unexpected trap",text):
        raise RuntimeError("PTY text escaped to UART or guest fault")
    if not enabled:
        if records!=[OFF] or execs: raise RuntimeError("PTY available without opt-in")
        return None
    if len(execs)!=1 or int(execs[0])<=2: raise RuntimeError("no independent Bash exec")
    pid=int(execs[0])
    expected=["[pty] getdents ptmx pts relative slave inode PASS",DISCIPLINE,
              "[pty] ttyname typeahead NOW DRAIN FLUSH raw boundary EOF ring=2048 PASS",
              "[pty] poll VTIME and interbyte VMIN deadlines PASS",
              "[pty] SIGWINCH pselect blocking-read foreground signal=2 PASS",
              "[pty] SIGWINCH pselect blocking-read foreground signal=1 PASS",
              f"[pty] interactive GNU Bash 5.3.5 pid={pid} sid=pgid=child arithmetic=42 exit=7 PASS",
              DISCIPLINE,"[pty] reopened fresh pair, returned to UART PASS"]
    if records!=expected or not re.search(r"^\[linux\] exit status=7\r?$",text,re.M):
        raise RuntimeError("wrong PTY handoff, signal or child teardown")
    return pid


def boot(disk,out,smp,bios,enabled,rounds):
    name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"+("" if enabled else "-off")
    dest=out/name
    dest.mkdir(exist_ok=True)
    pids=[]
    with guest(disk,smp,bios,dest,None,native_pty=enabled) as (uart,wait,serial):
        banner=boot_banner(serial,name,smp,bios)
        for _ in range(rounds if enabled else 1):
            mark=len(serial)
            uart.sendall(b"/tests/pty"+(b"" if enabled else b" --off")+b"; echo PTY_STATUS=$?\n")
            result=wait(rb"^PTY_STATUS=(\d+)\r?\n",mark,45)
            if result[1]!=b"0": raise RuntimeError("PTY guest failure: "+name)
            pid=check_probe(serial[mark:result.start()].decode(errors="replace"),enabled)
            if enabled:
                if pid in pids: raise RuntimeError("unexpected Bash PID reuse")
                pids.append(pid)
            wait(rb"bash-5\.3\$ ",result.end())
        mark=len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",mark)
    print(name,"PASS",pids,flush=True)
    return dict(case=name,firmware=banner,shellPids=pids,serialSha256=sha(dest/"serial.txt"))


if __name__=="__main__":
    run("pty",boot)
