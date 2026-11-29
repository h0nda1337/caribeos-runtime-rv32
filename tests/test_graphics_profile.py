# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Host-only runner guards: no kernel behavior is simulated or claimed here."""
import importlib.util
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("graphics_runner", ROOT / "scripts/test-graphics.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

class ProfileGuards(unittest.TestCase):
    def test_window_requires_client_damage_decorations_and_clean_close(self):
        before = runner.Image.new("RGB", (800,600))
        opened = before.copy()
        opened.paste((30,125,144), (144,128,384,256))
        opened.paste((235,190,72), (168,156,238,196))
        for x in range(5):
            opened.putpixel((150+x,120),(x+1,0,0))
        runner.validate_server_window(before, opened, before)
        clicked = opened.copy()
        clicked.paste((92,219,161), (168,156,238,196))
        runner.validate_server_window(before, clicked, before, (92,219,161))
        with self.assertRaisesRegex(RuntimeError,"damage"):
            runner.validate_server_window(before, opened, before, (92,219,161))
        for point in ((144,128),(237,195),(399,128)):
            wrong = opened.copy()
            wrong.putpixel(point,(122,33,222))
            with self.assertRaises(RuntimeError):
                runner.validate_server_window(before, wrong, before)
        no_title = opened.copy()
        no_title.paste((0,0,0),(144,100,384,128))
        with self.assertRaisesRegex(RuntimeError,"title"):
            runner.validate_server_window(before,no_title,before)
        with self.assertRaisesRegex(RuntimeError,"restore"):
            runner.validate_server_window(before,opened,opened)

    def test_server_cursor_requires_exact_translation_and_clean_background(self):
        img = runner.Image.new("RGB", (800, 600))
        img.paste((125, 125, 125), (0, 0, 10, 14))
        moved = runner.Image.new("RGB", img.size)
        moved.paste(img.crop(img.getbbox()), (359, 269))
        runner.validate_server_pointer(img, moved)
        for point in ((0, 0), (359, 269), (110, 110)):
            bad = moved.copy()
            bad.putpixel(point, (255, 255, 255))
            with self.assertRaisesRegex(RuntimeError, "stale pixels"):
                runner.validate_server_pointer(img, bad)

    def test_display_damage_preserves_last_presented_pixels_outside_overlap(self):
        image = runner.Image.new("RGB", (800, 600))
        image.paste((23, 64, 91), (90, 80, 154, 128))
        image.paste((238, 179, 62), (90, 84, 154, 85))
        image.paste(image.crop((90, 82, 126, 86)), (98, 83))
        runner.validate_display_tile(image)
        image.putpixel((140, 110), (18, 238, 18))
        with self.assertRaisesRegex(RuntimeError, "native display mismatch"):
            runner.validate_display_tile(image)

    def test_raster_oracle_rejects_a_single_wrong_pixel(self):
        # Construct the reference by moving a snapshot, not by reversing the address mapping.
        image = runner.Image.new("RGB", (800, 600))
        tile = runner.Image.new("RGB", (64, 48))
        tile.putdata([(3*x+1, 5*y+2, x^y) for y in range(48) for x in range(64)])
        tile.paste(tile.crop((0, 0, 48, 32)), (7, 9))
        image.paste(tile, (20, 30))
        runner.validate_raster_tile(image)
        image.putpixel((27, 39), (0, 0, 0))
        with self.assertRaisesRegex(RuntimeError, "mismatch"):
            runner.validate_raster_tile(image)
        with self.assertRaisesRegex(RuntimeError, "geometry"):
            runner.validate_raster_tile(tile)

    def test_raster_cannot_use_the_shared_disk(self):
        with patch.object(sys, "argv", ["test-graphics", "--raster-disk", str(ROOT / "hfsplus.img")]), \
                patch.object(runner.subprocess, "Popen") as qemu:
            with self.assertRaises(SystemExit):
                runner.main()
            qemu.assert_not_called()

    def test_looper_terminal_failure_is_detected_without_waiting_for_timeout(self):
        for status in (1, 2, 127, 139):
            self.assertTrue(runner.guest_failure(f"\r\nSYLLABLE_LOOPER_STATUS={status}\r\n"))
        self.assertFalse(runner.guest_failure("\r\nSYLLABLE_LOOPER_STATUS=0\r\n"))
        self.assertFalse(runner.guest_failure("echo SYLLABLE_LOOPER_STATUS=$?\r\n"))
        self.assertFalse(runner.guest_failure("expected child exit status=139\r\n"))

    def test_guest_sync_failure_is_detected_without_waiting_for_timeout(self):
        self.assertTrue(runner.guest_failure("[native-sync] FAIL line=1 errno=14"))
        self.assertFalse(runner.guest_failure("[native-sync-gate-E] sleep EINTR/remainder=3 PASS"))
        self.assertTrue(runner.guest_failure("[smp-gate-f] lock test FAIL\n"))
        self.assertTrue(runner.guest_failure("panic: unhandled exception"))

    def check_rejected(self, elf, expected):
        with tempfile.TemporaryDirectory(dir=ROOT / "build", prefix="profile-guard-") as directory:
            root = Path(directory)
            probe = root / "build/cxx-runtime-probe.elf"
            library = root / "build/cxx-rv32-sysroot/usr/lib/rv32imac/ilp32/libstdc++.a"
            library.parent.mkdir(parents=True)
            library.write_bytes(b"host-only fixture")
            probe.write_bytes(elf)
            result = root / "build/graphics-tests/opensbi-smp1-native-cxx/result.json"
            result.parent.mkdir(parents=True)
            result.write_text('{"result":"PASS","stale":true}\n')
            with patch.object(runner, "ROOT", root), patch.object(runner, "verify_abi"), \
                    patch.object(runner, "build_hashes", return_value={"xnu": "fixture"}), \
                    patch.object(sys, "argv", ["test-graphics.py", "--native-cxx"]), \
                    patch.object(runner.subprocess, "check_output", return_value=""), \
                    patch.object(runner.subprocess, "Popen") as qemu:
                with self.assertRaisesRegex(RuntimeError, expected):
                    runner.run()
                qemu.assert_not_called()
            record = json.loads(result.read_text())
            self.assertEqual(record["result"], "FAIL")
            self.assertNotIn("stale", record)
            self.assertIn("error", record)
            runner.RUN_RESULT_PATH = None

    def test_wrong_elf_does_not_leave_previous_pass(self):
        self.check_rejected(b"not ELF", "not static RV32")

    def test_hard_float_profile_is_rejected_before_qemu(self):
        elf = bytearray(84)
        elf[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HH", elf, 16, 2, 243)
        struct.pack_into("<I", elf, 36, 4)
        self.check_rejected(elf, "not static RV32")

    def test_missing_tls_runtime_is_not_claimed_as_tls(self):
        elf = bytearray(84)
        elf[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HH", elf, 16, 2, 243)
        struct.pack_into("<I", elf, 28, 52)
        struct.pack_into("<HH", elf, 42, 32, 1)
        struct.pack_into("<I", elf, 52, 1)
        self.check_rejected(elf, "neither native TLS")

    def test_unported_message_delivery_is_not_claimed_as_available(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "build", prefix="message-profile-guard-") as directory:
            root = Path(directory)
            for name in ("syllable-message-probe.elf", "libcaribe-syllable-message.a", "syllable-message/sources.json"):
                path = root / "build" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"host-only fixture")
            with patch.object(runner, "ROOT", root), patch.object(runner, "verify_abi"), \
                    patch.object(runner, "build_hashes", return_value={"xnu": "fixture"}), \
                    patch.object(sys, "argv", ["test-graphics.py", "--syllable-message"]), \
                    patch.object(runner.subprocess, "check_output", return_value="os::Message::SendReply"), \
                    patch.object(runner.subprocess, "Popen") as qemu:
                with self.assertRaisesRegex(RuntimeError, "native thread gates required"):
                    runner.run()
                qemu.assert_not_called()
            result = root / "build/graphics-tests/opensbi-smp1-syllable-message/result.json"
            self.assertEqual(json.loads(result.read_text())["result"], "FAIL")
            runner.RUN_RESULT_PATH = None

    def test_semaphore_abi_mismatch_is_rejected_before_qemu(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "build", prefix="sync-profile-guard-") as directory:
            root = Path(directory)
            probe = root / "build/native-sync-probe.elf"
            kernel = root / "xnu-2050.48.11/osfmk/riscv32/native_sync.h"
            user = root / "include/uapi/caribe_sync.h"
            for path in (probe, kernel, user):
                path.parent.mkdir(parents=True, exist_ok=True)
            probe.write_bytes(b"host-only fixture")
            kernel.write_text("#ifndef CARIBE_NATIVE_SYNC_H\n#define CARIBE_SYNC_ABI 1\n#ifdef KERNEL\n#endif\n")
            user.write_text("#ifndef CARIBE_NATIVE_SYNC_H\n#define CARIBE_SYNC_ABI 2\n#endif\n")
            with patch.object(runner, "ROOT", root), patch.object(runner, "WORKSPACE", root), \
                    patch.object(runner, "verify_abi"), \
                    patch.object(runner, "build_hashes", return_value={"xnu": "fixture"}), \
                    patch.object(sys, "argv", ["test-graphics.py", "--native-sync", "--sync-gate", "A"]), \
                    patch.object(runner.subprocess, "Popen") as qemu:
                with self.assertRaisesRegex(RuntimeError, "semaphore kernel/userspace ABI mismatch"):
                    runner.run()
                qemu.assert_not_called()
            result = root / "build/graphics-tests/opensbi-smp1-native-sync-a-native-areas/result.json"
            self.assertEqual(json.loads(result.read_text())["result"], "FAIL")
            runner.RUN_RESULT_PATH = None

if __name__ == "__main__":
    unittest.main()
