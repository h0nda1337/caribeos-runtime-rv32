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
    def test_gui_links_cannot_drop_worker_or_heap_guards(self):
        mod=auditor()
        guards=("caribe_heap_init","__wrap_spawn_thread","__wrap_free","__wrap_malloc")
        symbols="\n".join("0001abcd T "+item for item in guards)
        mod.check_gui_heap(symbols)
        for name in guards:
            with self.subTest(symbol=name), self.assertRaises(RuntimeError):
                mod.check_gui_heap(symbols.replace("T "+name,"U "+name))
        for name in ("spawn_thread","malloc","free","_Unwind_Find_FDE","__cxa_guard_acquire"):
            self.assertIn("--wrap="+name,mod.GUI_LINK_GUARDS.split(","))

    def test_png_requires_each_complete_pixel_receipt_in_order(self):
        spec = importlib.util.spec_from_file_location("png_gate",ROOT/"scripts/test-syllable-resources.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        pixels=[dict(name=f"{i}.png",width=i+1,height=2,crc32=i) for i in range(8)]
        lines=[f"[syllable-png] {i}.png {i+1}x2 BGRA bytes={(i+1)*8} crc={i:08x} PASS" for i in range(8)]
        lines.append("[syllable-png] factory selection, progressive decode and incomplete-input rejection PASS")
        self.assertEqual(mod.png_receipts(lines,pixels),lines)
        for bad in (lines[1:],lines[::-1],lines+lines[:1],[lines[0].replace("1x2","2x1"),*lines[1:]],
                    [lines[0].replace("00000000","ffffffff"),*lines[1:]]):
            with self.assertRaises(RuntimeError): mod.png_receipts(bad,pixels)

    def test_gallery_requires_independent_processes_and_clean_shutdown(self):
        spec = importlib.util.spec_from_file_location("gallery_gate",ROOT/"scripts/test-syllable-resources.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        lines=["execve path=/bin/appserver transactional commit pid=3 ok",
               "execve path=/bin/syllable-gallery transactional commit pid=4 ok",
               "[gui-heap] pid=3 musl locks enabled before first worker",
               "[gui-heap] pid=4 musl locks enabled before first worker",
               "[syllable-gallery] per-process views isolated from server lifetime PASS",
               "[syllable-gallery] ownership, size, single clone and release checks PASS",
               "[syllable-gallery] 1x1 shared, two views, last release reclaimed page PASS",
               "[syllable-gallery] eight original shared bitmaps painted",
               "[syllable-gallery] decoration close, bitmap cleanup and worker join PASS",
               "[AppServer] joined app worker owner=4"]
        self.assertEqual(mod.gallery_receipts(lines)["pids"],{"appserver":3,"syllable-gallery":4})
        for bad in (lines[1:],lines[:-1],lines[:2]+lines[3:],lines[:4]+lines[5:],lines+lines[-1:],lines+["forgot to delete"],
                    [lines[0].replace("pid=3","pid=4"),*lines[1:]]):
            with self.assertRaises(RuntimeError): mod.gallery_receipts(bad)

    def test_filebrowser_catalog_ids_and_link_diagnostics(self):
        spec = importlib.util.spec_from_file_location("filebrowser", ROOT / "scripts/syllable_filebrowser.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.catalog_ids(b"// test\nMSG_A first\nMSG_B=100 second\nMSG_C third"),
                         {"MSG_A":0,"MSG_B":100,"MSG_C":101})
        import struct
        source="MSG_A=100 \u00cdconos".encode()
        text="\u00cdconos\0".encode()
        self.assertEqual(mod.encode_catalog(source,{"MSG_A":100}),
                         struct.pack("<8I",0x0ca7a106,2,24,1,0,0,100,len(text))+text)
        with self.assertRaisesRegex(ValueError,"mismatched"):
            mod.encode_catalog(source,{"MSG_A":101})
        for bad in (b"MSG_A=0 a\nMSG_B=0 b", b"MSG_A a\nMSG_A b", b"MSG_A=2147483648 a", b"unrecognized"):
            with self.assertRaises(ValueError):
                mod.catalog_ids(bad)
        self.assertEqual(mod.undefined_symbols(b"undefined reference to `os::A()'\nundefined reference to 'os::B()'\n"
                                              b"undefined reference to `os::A()'"), ["os::A()", "os::B()"])

    def test_about_requires_ordered_paints_on_window_worker_and_real_close(self):
        spec = importlib.util.spec_from_file_location("about_evidence", ROOT / "tools/collect-syllable-raster.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        state = dict(client=11,worker=70,machine="riscv32",epochs=[0,1,2],decorationClose=True)
        rows = ["[syllable-label] client=11 server=3 worker=70 machine=riscv32",
                *[f"[syllable-label] paint=70 epoch={i}" for i in range(3)],
                "[syllable-label] decoration-close=1 detached=1 joined=1 PASS", "LABEL_STATUS=0"]
        self.assertEqual(mod.about_receipts(rows,"3",state), rows)
        for changed in (rows[:2]+rows[1:], rows[:2]+rows[3:], rows[:-2]+rows[-1:],
                        [rows[0],rows[1].replace("70","11"),*rows[2:]]):
            with self.assertRaises(RuntimeError):
                mod.about_receipts(changed,"3",state)

    def test_image_kernel_regression_compares_retained_frames(self):
        spec = importlib.util.spec_from_file_location("image_regression",ROOT/"scripts/test-syllable-resources.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        old = ROOT/"docs/evidence/syllable-server-label-20261129"
        prefix = "securesbi-smp2-imacsu-label-"
        scanouts = {p.name[len(prefix):]:mod.sha(p) for p in old.glob(prefix+"*.png")}
        self.assertEqual(mod.compare_about(scanouts),12)
        scanouts["11-about-closed.png"] = "0"*64
        with self.assertRaisesRegex(RuntimeError,"retained"):
            mod.compare_about(scanouts)

    def test_about_scanout_rejects_stale_detail_and_incomplete_close(self):
        from PIL import Image
        import runpy
        validate = runpy.run_path(str(ROOT / "scripts/test-graphics.py"))["validate_about"]
        prefix = ROOT / "docs/evidence/syllable-server-label-20261129"
        def frame(name):
            with Image.open(prefix / ("opensbi-smp2-imacsu-label-" + name + ".png")) as source:
                return source.convert("RGB")
        before,version,cpu,again,closed = map(frame, ("00-server-cursor","08-about-version","09-about-cpu",
                                                     "10-about-restored","11-about-closed"))
        self.assertEqual(validate(before,version,cpu,again,closed), [[130,160,282],[130,160,99],[130,160,282]])
        with self.assertRaises(RuntimeError):
            validate(before,version,version,again,closed)
        closed.putpixel((150,116), (255,0,255))
        with self.assertRaisesRegex(RuntimeError, "restore"):
            validate(before,version,cpu,again,closed)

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
