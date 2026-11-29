#!/usr/bin/env python3
# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Collect compact evidence from three real boots. Never synthesizes a guest run."""
import hashlib
import json
from pathlib import Path
import runpy
import shutil

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
OUT = ROOT / "docs/evidence/syllable-server-raster-20261128"
SERVER = BUILD / "syllable-server-raster"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def collect():
    audit = load(SERVER / "audit.json")
    require(audit["sourcesModified"] and not audit["linked"] and not audit["appServerRunning"], "wrong server profile")
    units = audit["units"]
    require(len(units) == 27 and [r["unit"] for r in units] == audit["inventory"], "incomplete inventory")
    failed = [r["unit"] for r in units if r["exitCode"]]
    require(failed == ["vesadrv", "server"], "frontier changed; review the new compiler results")
    for row in units:
        if not row["exitCode"]:
            require(digest(SERVER / (row["unit"] + ".o")) == row["objectSha256"], "stale " + row["unit"])
    dd = next(row for row in units if row["unit"] == "ddriver")
    require(digest(ROOT / "ports/syllable/server-patches/ddriver-raster-rv32.patch") == dd["patchSha256"], "stale patch")
    require(digest(SERVER / "ddriver.cpp") == dd["sourceSha256"], "stale prepared driver")
    probe = digest(SERVER / "syllable-raster-probe.elf")
    require(probe == audit["probe"]["sha256"], "stale probe")
    kernel = ROOT.parent.parent / "xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-full-stage0.elf"
    old = {}
    for name in ("syllable-heap-v0.15", "syllable-dispatch-v0.16", "syllable-variant-v0.17"):
        after = load(ROOT / "docs/evidence" / name / "rebuild.json")["after"]
        for record in after:
            path = record["path"]
            require(digest(kernel if path == "xnu" else ROOT / path) == record["sha256"], "changed baseline " + path)
        old[name] = len(after)
    validate = runpy.run_path(str(ROOT / "scripts/test-graphics.py"))["validate_raster_tile"]
    cases = []
    files = []
    for name, smp in (("opensbi", 1), ("opensbi", 2), ("securesbi", 2)):
        case = f"{name}-smp{smp}-imacsu-raster"
        src = BUILD / "graphics-tests" / case
        report = load(src / "result.json")
        require(report["result"] == "PASS" and report["baseIsa"] == "rv32imac" and report["smp"] == smp and
                (report["bios"] == "default") == (name == "opensbi"), "wrong guest " + case)
        for key, want in (("rasterProbe", probe), ("xnu", digest(kernel)), ("cbx", digest(BUILD / "caribe_rv32.elf")),
                          ("initrd", digest(BUILD / "initrd-raster.img"))):
            require(report["artifactSha256"][key] == want, "stale guest input " + key)
        frame = src / "00-server-raster.png"
        require(digest(frame) == report["screenshots"][frame.name], "stale scanout")
        with Image.open(frame) as img:
            validate(img)
        uart = (src / "serial.txt").read_bytes()
        lines = uart.decode(errors="replace").splitlines()
        markers = ["[CaribeBootX] HFS+ native boot via virtio-blk", "[XNU-CaribeOS] riscv32_kernel_entry",
                   "[linux-exec] execve path=/bin/syllable-raster-probe transactional commit",
                   "[syllable-raster] overlap=7168 padded-rgb565=ok clip=ok blit=1 present=1 PASS",
                   "RASTER_STATUS=0", "[process-gate-11] Bash exited status=0 and PID1 reaped PID2 PASS"]
        if smp == 2:
            markers.append("[smp-gate-f] dual-processor kernel scheduler and RV32A locks PASS")
        excerpt = []
        for marker in markers:
            hits = [line for line in lines if line.startswith(marker)]
            require(len(hits) == 1, "missing/ambiguous UART: " + marker)
            excerpt.append(hits[0])
        cases.append({"case": case, "uartSha256": hashlib.sha256(uart).hexdigest(), "uartLines": excerpt,
                      "graphicsGates": report["gates"], "inputHashes": report["artifactSha256"],
                      "captureSha256": digest(frame)})
        files.append((frame, case + ".png"))
    OUT.mkdir(parents=True, exist_ok=True)
    for src, dst in files:
        shutil.copyfile(src, OUT / dst)
    summary = {"upstreamRevision": audit["upstreamRevision"],
               "compiledObjects": [{"unit": r["unit"], "elfSha256": r["objectSha256"]} for r in units if not r["exitCode"]],
               "unported": failed, "driver": {k: v for k, v in dd.items() if k.endswith("Sha256")},
               "baselineRecordsRechecked": old, "cases": cases, "appServerRunning": False}
    (OUT / "verification.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("PASS: 25 compiled units; three QMP captures, UART and baseline records verified")


if __name__ == "__main__":
    collect()
