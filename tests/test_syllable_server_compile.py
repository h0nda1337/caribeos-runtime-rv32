# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Host-only inventory/source guards, never evidence of a running AppServer."""
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def auditor():
    spec = importlib.util.spec_from_file_location("server_compile_guards", ROOT / "scripts/audit-syllable-server-compile.py")
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


class ServerCompilationGuards(unittest.TestCase):
    @unittest.skipUnless(shutil.which("g++"), "native C++ compiler unavailable")
    def test_real_width_wire_reader(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "font-wire-cases.exe"
            subprocess.run(["g++", "-std=c++17", "-I", str(ROOT / "ports/syllable/server-native"),
                            str(ROOT / "tests/font_wire_cases.cpp"), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_peer_evidence_rejects_missing_wrong_or_duplicate_worker(self):
        spec = importlib.util.spec_from_file_location("peer_evidence", ROOT / "tools/collect-syllable-raster.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        normal = "[syllable-peer] client=4 server=3 channel=68 qualifiers=0 close=quit PASS"
        abrupt = "[syllable-peer] client=5 server=3 channel=132 qualifiers=0 close=abandon PASS"
        joins = ["[AppServer] joined app worker owner=4", "bash-5.3$ [AppServer] joined app worker owner=5"]
        lines = [joins[0], normal, "PEER_STATUS=0", abrupt, "PEER_STATUS=0", joins[1]]
        self.assertEqual(len(module.verified_workers(lines, "3")), 6)
        for changed in (lines[:-1], [*lines, joins[0]], [*lines[:3], abrupt.replace("server=3", "server=5"), *lines[4:]],
                        [*lines[:3], abrupt.replace("132", "68"), *lines[4:]], [*lines[:4], "PEER_STATUS=5", joins[1]]):
            with self.assertRaises(RuntimeError):
                module.verified_workers(changed, "3")

        app = "[syllable-app] client=6 server=3 channel=70 locale=es shift=1 callbacks=1/1/1 singleton=cleared PASS"
        live = [*lines, "Preferred Language: es (prio 0)", "Preferred Language: en (prio 1)",
                app, "APP_STATUS=0", "bash-5.3$ [AppServer] joined app worker owner=6"]
        self.assertIn(app, module.verified_workers(live, "3", application=True))
        for bad in (live[:-1], [*live[:6], *live[7:]], [*live[:8], app.replace("shift=1", "shift=0"), *live[9:]],
                    [*live[:8], app.replace("client=6", "client=3"), *live[9:]]):
            with self.assertRaises(RuntimeError):
                module.verified_workers(bad, "3", application=True)

        proof = "[syllable-type] client=7 server=3 i=4 W=13 W20=27 accent=8 mono=8 asc=13 asc20=25 rollback=1 stale=1 malformed=1 PASS"
        metrics = dict(i=4, W=13, W20=27, accent=8, mono=8, asc=13, asc20=25)
        type_lines = [*live, proof, "TYPE_STATUS=0", "[AppServer] joined app worker owner=7"]
        self.assertIn(proof, module.verified_workers(type_lines, "3", True, metrics))
        for changed in (type_lines[:-1], [*live, proof, "TYPE_STATUS=1", type_lines[-1]],
                        [*live, proof.replace("client=7", "client=6"), *type_lines[-2:]]):
            with self.assertRaises(RuntimeError):
                module.verified_workers(changed, "3", True, metrics)
        with self.assertRaisesRegex(RuntimeError, "metrics"):
            module.verified_workers(type_lines, "3", True, dict(metrics, W20=13))
        window_lines = list(type_lines)
        for pid, channel in ((8,73),(9,74)):
            window_lines.append(f"[syllable-window] client={pid} server=3 channel={channel} layer=4 paint=1 malformed=1 ready")
            if pid==8:
                window_lines.append("[syllable-window] close acknowledged; channel revoked PASS")
            window_lines.extend(["WINDOW_STATUS=0", f"[AppServer] joined app worker owner={pid}"])
        callbacks = ["[syllable-widget] client=10 server=3 worker=71 paint=71 rollback=1 ready",
                     "[syllable-widget] click=71", "[syllable-widget] detached=1 joined=1 events=revoked PASS",
                     "WIDGET_STATUS=0", "[AppServer] joined app worker owner=10"]
        state = dict(client=10, paintThread=71, clickThread=71, detached=1, eventsRevoked=True)
        self.assertIn(callbacks[1], module.verified_workers(window_lines+callbacks,"3",True,metrics,True,state))
        for mutated in (callbacks[:-1], callbacks[1:], [callbacks[0],callbacks[1].replace("71","10"),*callbacks[2:]],
                        [callbacks[0],callbacks[2],callbacks[1],*callbacks[3:]]):
            with self.assertRaises(RuntimeError):
                module.verified_workers(window_lines+mutated,"3",True,metrics,True,state)

    def test_read_only_locale_fixture_extent(self):
        import struct
        wire = auditor().locale_fixture()
        magic, offset, version, length = struct.unpack_from("<4I", wire)
        self.assertEqual((magic, offset, version), (0x53626c53, 16, 1))
        self.assertEqual(length, len(wire) - offset)
        self.assertEqual(struct.unpack_from("<I", wire, offset)[0], length)
        self.assertTrue(wire.endswith(b"LANG\x03\0\0\0es\0\x03\0\0\0en\0"))

    def test_real_link_rejects_unverified_client_inputs_before_launch(self):
        p = auditor()
        with tempfile.TemporaryDirectory() as temp:
            p.ROOT = Path(temp)
            client = p.ROOT / "build/syllable-client-native"
            client.mkdir(parents=True)
            receipt = client / "audit.json"
            for rev, units, error in [
                ("other", [], "another revision"),
                (p.REV, [{"unit": "../other"}], "inventory"),
                (p.REV, [{"unit": "view"}] * 6, "inventory"),
            ]:
                receipt.write_text(json.dumps({"upstreamRevision": rev, "units": units}))
                with self.assertRaisesRegex(RuntimeError, error):
                    p.link_server(p.ROOT, [], [], {}, "")

    def test_inventory_does_not_silently_skip_unported_x86_units(self):
        p = auditor()
        names = "ddriver ddline ddmemory event vesadrv server input config keyboard keymap defaultkeymap sapplication swindow layer toplayer render bitmap crdtrans sfont fontnode wndborder desktop winselect sprite clipboard windowdecorator defaultdecorator".split()
        # Host-only Makefile fixture, not a compilation or a fetched upstream file.
        separator = " " + chr(92) + "\n  "
        data = ("OBJS = " + separator.join(name + ".o" for name in names) + "\nOBJS += screenshot.o\n").encode()
        self.assertEqual(p.inventory(data), names)
        for changed in (names[:-1], names[:-1] + [names[0]], names[:-1] + ["../outside"]):
            with self.assertRaisesRegex(RuntimeError, "unexpected original AppServer inventory"):
                p.inventory(("OBJS = " + " ".join(name + ".o" for name in changed)).encode())

    def test_platform_header_is_declarations_only_not_a_backend(self):
        text = (ROOT / "ports/syllable/server-native/atheos/kernel.h").read_text()
        self.assertIn("SPDX-License-Identifier: BSD-2-Clause", text)
        self.assertIn("#define EOK 0", text)
        self.assertIn("#include <atheos/msgport.h>", text)
        self.assertNotIn("return ", text)
        self.assertNotIn("#include <atheos/v86.h>", text)

    def test_link_only_window_client_is_not_shipped_in_any_initrd(self):
        makefile = (ROOT / "Makefile").read_text()
        self.assertNotIn("syllable-window-client.elf", makefile)
        self.assertNotIn("window-frontier/", makefile)
        self.assertIn("bin/syllable-app-probe=build/syllable-server-app/syllable-app-probe.elf", makefile)

    def test_source_identity_and_incomplete_runtime_boundary_are_explicit(self):
        text = (ROOT / "scripts/audit-syllable-server-compile.py").read_text()
        for token in ("helpers.verify_header", "units = inventory(makefile)", '"sourcesModified": False',
                      '"displayBackendPorted": False', '"appServerRunning": False',
                      '"runtimeVerified": False', "return 0 if complete else 1", "licenseReviewRequired"):
            self.assertIn(token, text)
        self.assertNotIn('"build/syllable-port"', text)
        self.assertNotIn("-Wno-narrowing", text)
        self.assertNotIn("-fpermissive", text)


if __name__ == "__main__":
    unittest.main()
