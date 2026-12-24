"""Phase 6: version, integrity and portable packaging safeguards."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

from chessgame import __version__
from scripts import release_tools as rt


class ReleaseValidationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.exe = self.root / "ChessGame.exe"
        # Minimal PE32+ header fixture (not an executable or shipped artifact).
        header = bytearray(128+26)
        header[:2] = b"MZ"
        struct.pack_into("<I", header, 60, 128)
        header[128:132] = b"PE\0\0"
        struct.pack_into("<H", header, 132, 0x8664)
        struct.pack_into("<H", header, 152, 0x20b)
        self.exe.write_bytes(header)
        self.report = self.root / "smoke-report.json"
        self.smoke = {"status": "passed", "version": __version__,
                      "pygame": "2.6.1", "tk": "8.6",
                      "checks": sorted(rt.CHECKS)}
        self.report.write_text(json.dumps(self.smoke))
        self.commit = "a"*40

    def package(self):
        with patch.object(rt, "native_target", return_value="windows-x64"), \
             patch.object(rt, "get_commit", return_value=self.commit), \
             patch.object(rt, "source_dirty", return_value=False), \
             patch.object(rt, "dependency_versions", return_value={"pygame": "2.6.1"}), \
             patch.object(rt, "bundled_license_files", return_value={}):
            return rt.create_bundle(self.exe, self.report, self.root, "windows-x64")

    def rewrite_zip(self, archive, modify):
        # Replace the outer checksum as an adversarial/accidental rewrite;
        # inner manifest checks must still detect invalid contents.
        with ZipFile(archive) as z:
            entries = {i.filename: z.read(i) for i in z.infolist()}
        modify(entries)
        with ZipFile(archive, "w", ZIP_DEFLATED) as z:
            for name, content in entries.items():
                z.writestr(name, content)
        archive.with_name(archive.name+".sha256").write_text(
            hashlib.sha256(archive.read_bytes()).hexdigest()+"  "+archive.name+"\n")

    def test_versions_and_original_asset_inventory(self):
        self.assertEqual(rt.version_check(tag=f"v{__version__}"), __version__)
        with self.assertRaisesRegex(ValueError, "Tag"):
            rt.version_check(tag="v999.0.0")

    def test_smoke_requires_success_version_and_checks(self):
        for modification in ({"status":"failed"}, {"version":"0.0.0"},
                             {"checks":["render"]}, {"tk":"unavailable"}):
            with self.subTest(modification=modification), self.assertRaises(ValueError):
                rt.validate_smoke(self.smoke | modification,target="windows-x64")

    def test_windows_and_linux_header_validation(self):
        with self.exe.open("rb") as f:
            rt.check_executable_header(f,"windows-x64")
        with self.exe.open("rb") as f, self.assertRaises(ValueError):
            rt.check_executable_header(f,"linux-x64")
        linux = self.root / "ChessGame"
        header = bytearray(64)
        header[:6] = b"\x7fELF\x02\x01"
        header[18:20] = b">\0"
        linux.write_bytes(header)
        with linux.open("rb") as f:
            rt.check_executable_header(f,"linux-x64")

    def test_reject_32bit_pe(self):
        data = bytearray(self.exe.read_bytes())
        data[132:134] = b"L\x01"
        self.exe.write_bytes(data)
        with self.exe.open("rb") as f, self.assertRaises(ValueError):
            rt.check_executable_header(f,"windows-x64")

    def test_package_roundtrip_with_commit_and_manifest(self):
        z = self.package()
        manifest = rt.verify_bundle(z,"windows-x64",self.commit)
        self.assertEqual(manifest["version"],__version__)
        self.assertEqual(manifest["source_commit"],self.commit)
        self.assertFalse(manifest["source_dirty"])
        self.assertIn("ChessGame.exe",manifest["files"])
        self.assertEqual(manifest["files"]["ChessGame.exe"],rt.hash_file(self.exe))

    def test_reject_wrong_commit_target_and_dirty_source(self):
        z = self.package()
        for target, commit in (("linux-x64",self.commit),("windows-x64","b"*40)):
            with self.assertRaises(ValueError):
                rt.verify_bundle(z,target,commit)
        def change(entries):
            data = json.loads(entries["manifest.json"])
            data["source_dirty"] = True
            entries["manifest.json"] = json.dumps(data).encode()
        self.rewrite_zip(z,change)
        with self.assertRaisesRegex(ValueError,"dirty"):
            rt.verify_bundle(z,"windows-x64",self.commit)

    def test_reject_outer_checksum_change(self):
        z = self.package()
        z.with_name(z.name+".sha256").write_text("0"*64+"  "+z.name)
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            rt.verify_bundle(z)

    def test_detect_payload_tamper_even_if_outer_hash_replaced(self):
        z = self.package()
        self.rewrite_zip(z, lambda entries: entries.__setitem__("ChessGame.exe",
                         entries["ChessGame.exe"][:-1]+b"X"))
        with self.assertRaisesRegex(ValueError,"Payload checksum"):
            rt.verify_bundle(z)

    def test_reject_zip_traversal(self):
        z = self.package()
        self.rewrite_zip(z,lambda entries: entries.__setitem__("../escape.txt",b"no"))
        with self.assertRaisesRegex(ValueError,"Unsafe"):
            rt.verify_bundle(z)

    def test_reject_duplicate_casefolded_zip_entries(self):
        z = self.package()
        self.rewrite_zip(z,lambda entries: entries.__setitem__("quickstart.txt",b"duplicate"))
        with self.assertRaisesRegex(ValueError,"member count"):
            rt.verify_bundle(z)

    def test_reject_missing_required_file(self):
        z = self.package()
        self.rewrite_zip(z,lambda entries: entries.pop("QUICKSTART.txt"))
        with self.assertRaisesRegex(ValueError,"file list"):
            rt.verify_bundle(z)

    def test_failed_smoke_creates_no_package(self):
        self.report.write_text(json.dumps(self.smoke | {"status":"failed"}))
        with self.assertRaisesRegex(ValueError,"Smoke"):
            self.package()
        self.assertFalse((self.root/rt.archive_name("windows-x64")).exists())

    def test_reject_mismatched_host_before_create(self):
        with patch.object(rt,"native_target",return_value="linux-x64"), self.assertRaisesRegex(ValueError,"host"):
            rt.create_bundle(self.exe,self.report,self.root,"windows-x64")

    def test_reject_oversized_archive_member(self):
        z = self.package()
        with patch.object(rt,"MAX_TOTAL",100), self.assertRaisesRegex(ValueError,"expansion"):
            rt.verify_bundle(z)


if __name__ == "__main__":
    unittest.main()
