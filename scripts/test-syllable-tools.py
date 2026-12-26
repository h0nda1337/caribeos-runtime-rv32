#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Native command and path conformance using the actual interactive guest Bash."""
import re
from syllable_apps import sha
from syllable_probe import boot_banner, resource_snapshot, run
from syllable_session import guest

CASES=(
    ("uname -m","uname",0,["riscv32"]),
    ("tty","tty",0,["/dev/console"]),
    ("id","id",0,["uid=0 gid=0"]),
    ("CARIBE_NAME=native printenv CARIBE_NAME","printenv",0,["native"]),
    ("printenv NO_SUCH_CARIBE_FLAG","printenv",1,[]),
    ("ls -a1 /usr/lib/.","ls",0,[".","..","bash-smoke.sh","caribe.note","process-fd-fixture"]),
    ("ls -lF /usr","ls",0,["drwxr-xr-x  1 0 0        0 bin/","drwxr-xr-x  1 0 0        0 lib/"]),
    ("ls -1 /usr/lib/../..","ls",0,["bin","caribe","dev","etc","init","lib","proc","sbin","tests","usr"]),
    ("ls -1 /usr/lib/../.. | wc -l","ls wc",0,["10"]),
    ("cat /usr/lib/caribe.note","cat",0,["initrd-walker=cpio-derived-directories","path=/usr/lib/caribe.note"]),
    ("cat /usr/lib/caribe.note | wc","cat wc",0,["2 2 65"]),
    ("ls /usr/lib | head -n 2 | wc -l","ls head wc",0,["2"]),
    ("head -n 1 /etc/os-release","head",0,["NAME=CaribeOS"]),
    ("head -n 0 /etc/os-release","head",0,[]),
    ("head -n bad","head",2,["usage: head [-n lines] [file ...]"]),
    ("ls /missing","ls",1,["ls: /missing: No such file or directory"]),
    ("cat /missing","cat",1,["cat: /missing: No such file or directory"]),
    ("printf 'one two\\nthree' | wc -w","wc",0,["3"]),
    ("clear | wc -c","clear wc",0,["7"]),
    ("sleep 0","sleep",0,[]),
    ("printf 'a\\nb\\n' | head -n 1 - -","head",0,
     ["==> standard input <==","a","==> standard input <==","b"]),
    ("printf '%5000s' 1 | wc -c","wc",0,["5000"]),
    ("printf '%05000d' 1 | wc -w","wc",0,["1"]),
    ("cat /etc/os-release | head -n 1","cat head",0,["NAME=CaribeOS"]),
    (": | tty","tty",1,["not a tty"]),
    ("ls -1 /etc/os-release/","ls",1,["ls: /etc/os-release/: Not a directory"]),
    ("ls -1 /proc/self/../caribe/","ls",0,["devices","memmap","resources","sbi"]),
    ("uname -snm","uname",0,["Linux caribeos riscv32"]),
    ("/bin/../bin/ls -1 /usr","ls",0,["bin","lib"]),
    ("wc -l /usr/lib/caribe.note /usr/lib/caribe.note","wc",0,
     ["2 /usr/lib/caribe.note","2 /usr/lib/caribe.note","4 total"]),
)


def verify_abi(text):
    lines=text.splitlines()
    if (lines.count("[tools-abi] cwd openat stat root dot parent long-path console PASS")!=1 or
            lines.count("[tools-abi] sysinfo meminfo private pages +32 -32 PASS")!=1 or
            "[tools-abi] FAIL" in text):
        raise RuntimeError("missing kernel ABI test")
    samples=[(int(free),int(private)) for free,private in re.findall(
        r"^\[tools-abi\] vm pages=(\d+) private=(\d+) live=3\r?$",text,re.M)]
    if (len(samples)!=3 or text.count("[tools-abi] vm ")!=3 or
            [n for _,n in samples]!=[samples[0][1]+d for d in (0,32,0)] or
            any(not 0<free<65536 for free,_ in samples)):
        raise RuntimeError("inconsistent VM statistics")
    return [dict(freePages=free,privatePages=private) for free,private in samples]


def output(trace):
    # Readline can redraw a long command. Only skip the echo up to its final suffix.
    echo=re.search(r"; echo TOOL_STATUS=\$\? *\x08*\r?\n",trace)
    if not echo: raise RuntimeError("missing shell echo")
    logs=("[pmap] ","[vm-bootstrap] ","[process-gate-11] ","[linux-clone] ",
          "[linux-process] ","[linux-exec] ","[linux-waitid] ","[linux] exit status=")
    return [s for s in trace[echo.end():].splitlines() if s and not s.startswith(logs)]


def execute(uart,wait,serial,command,expected,status=0):
    start=len(serial)
    uart.sendall(f"{command}; echo TOOL_STATUS=$?\n".encode())
    hit=wait(rb"^TOOL_STATUS=(\d+)\r?\n",start,20)
    wait(rb"bash-5\.3\$ ",hit.end())
    trace=serial[start:hit.start()].decode(errors="replace")
    commits=re.findall(r"^\[linux-exec\] execve path=/(?:bin|tests)/(\S+) transactional commit pid=(\d+) generation=1 .* PASS\r?$",trace,re.M)
    if (int(hit[1])!=status or sorted(name for name,_ in commits)!=sorted(expected.split()) or
            "[linux] exit signal=" in trace):
        raise RuntimeError("wrong status or committed programs: "+command)
    lines=trace.splitlines()
    for name,pid in commits:
        if (lines.count(f"[linux-process] fork child pid={pid} entered U-mode cpu=0")!=1 or
                lines.count(f"[linux-clone] real task/thread child pid={pid} parent=2 affinity=cpu0")!=1 or
                trace.count(f"[linux-process] pid={pid} state=ZOMBIE ")!=1):
            raise RuntimeError("missing process: "+name)
    return trace,[int(pid) for _,pid in commits]


def boot(disk,out,smp,bios,enabled,rounds):
    name=("opensbi" if bios=="default" else "securesbi")+f"-smp{smp}"+("" if enabled else "-off")
    dest=out/name
    dest.mkdir(exist_ok=True)
    samples=[]
    with guest(disk,smp,bios,dest,None,native_pty=enabled,desktop_limits=enabled,exec_pool=enabled) as (uart,wait,serial):
        banner=boot_banner(serial,name,smp,bios)
        before=resource_snapshot(uart,wait,serial,enabled)
        for _ in range(rounds):
            trace,pids=execute(uart,wait,serial,"/tests/desktop-abi","desktop-abi")
            memory=verify_abi(trace)
            for command,images,status,expected in CASES:
                text,children=execute(uart,wait,serial,command,images,status)
                pids.extend(children)
                actual=output(text)
                if actual!=expected: raise RuntimeError(f"{command}: {actual!r}")
            if len(set(pids))!=len(pids): raise RuntimeError("duplicate command pid")
            after=resource_snapshot(uart,wait,serial,enabled)
            if enabled and after["image_free"]!=before["image_free"]: raise RuntimeError("unreturned image frames")
            samples.append(dict(processes=len(pids),commands=len(CASES),memory=memory,final=after))
        start=len(serial)
        uart.sendall(b"exit 0\n")
        wait(rb"Bash exited status=0 and PID1 reaped PID2 PASS",start)
    print(name,"PASS",len(CASES),"commands x",rounds,flush=True)
    return dict(case=name,firmware=banner,cycles=samples,baseline=before,serialSha256=sha(dest/"serial.txt"))


if __name__=="__main__":
    run("tools",boot)
