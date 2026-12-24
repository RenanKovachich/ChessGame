"""Version, artifact and integrity checks. Standard-library only.

The packager validates a native executable and its smoke report, records build
metadata and checksums every packaged file. The verifier does not run or extract
the ZIP; it checks contents via bounded streaming reads.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import struct
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED
import stat

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chessgame import __version__

SCHEMA = 1
TARGETS = {"windows-x64": ("Windows-x64", "ChessGame.exe"),
           "linux-x64": ("Linux-x64", "ChessGame")}
CHECKS = {"sprites", "render", "move", "preferences", "recovery", "PGN",
          "statistics", "background AI"}
MAX_FILE = 200 * 1024 * 1024
MAX_TOTAL = 250 * 1024 * 1024
MAX_JSON = 256 * 1024
MAX_ENTRIES = 100
HEX = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hash_stream(stream):
    digest = hashlib.sha256()
    length = 0
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        length += len(chunk)
        require(length <= MAX_FILE, "File exceeds size limit.")
        digest.update(chunk)
    return {"sha256": digest.hexdigest(), "bytes": length}


def hash_file(path):
    with Path(path).open("rb") as stream:
        return hash_stream(stream)


def version_check(root=ROOT, tag=None):
    version = __version__
    require(bool(re.fullmatch(r"\d+\.\d+\.\d+", version)), "Invalid version.")
    pe = (root / "scripts/windows_version.txt").read_text(encoding="utf-8")
    values = re.findall(r"(?:filevers|prodvers)=\(([^)]+)\)", pe)
    expected = tuple(map(int, version.split("."))) + (0,)
    require(len(values) == 2 and all(tuple(map(int, x.split(","))) == expected for x in values),
            "Windows numeric version mismatch.")
    for field in ("FileVersion", "ProductVersion"):
        require(f"StringStruct('{field}', '{version}')" in pe, "Windows string version mismatch.")
    for rel, prefix in (("QUICKSTART.txt", f"ChessGame {version}"),
                        ("README.md", f"# ChessGame — v{version}"),
                        ("docs/RELEASE_NOTES.md", f"# ChessGame v{version}")):
        require((root / rel).read_text(encoding="utf-8").startswith(prefix), f"Version mismatch: {rel}")
    if tag is not None:
        require(tag == "v" + version, f"Tag must match v{version}.")
    inventory = json.loads((root / "docs/asset_inventory.json").read_text(encoding="utf-8"))
    actual = {p.relative_to(root).as_posix() for p in (root / "data/imgs").glob("*.png")}
    require(len(actual) == 12 and set(inventory) == actual, "Sprite inventory mismatch.")
    for rel, checksum in inventory.items():
        require(hash_file(root / rel)["sha256"] == checksum, f"Sprite changed: {rel}")
    return version


def validate_smoke(report, version=__version__, target=None):
    require(isinstance(report, dict) and report.get("status") == "passed", "Smoke test failed.")
    require(report.get("version") == version, "Smoke report version mismatch.")
    checks = report.get("checks")
    require(isinstance(checks, list) and all(isinstance(x, str) for x in checks)
            and CHECKS.issubset(checks), "Smoke report lacks required checks.")
    require(isinstance(report.get("pygame"), str) and report["pygame"], "Missing Pygame version.")
    if target == "windows-x64":
        require(report.get("tk") not in (None, "", "unavailable"), "Windows Tk is required.")
    return report


def check_executable_header(stream, target):
    header = stream.read(64)
    if target == "windows-x64":
        require(len(header) == 64 and header[:2] == b"MZ", "Not a Windows PE executable.")
        offset = struct.unpack_from("<I", header, 60)[0]
        require(64 <= offset <= 1024 * 1024, "Invalid PE offset.")
        # Avoid relying on seek support or extracting a ZIP member to disk.
        tail = stream.read(offset - 64 + 26)
        pe = tail[offset - 64:]
        require(len(pe) >= 26 and pe[:4] == b"PE\0\0" and pe[4:6] == b"d\x86"
                and pe[24:26] == b"\x0b\x02", "Expected x64 PE32+ executable.")
    elif target == "linux-x64":
        require(len(header) >= 20 and header[:6] == b"\x7fELF\x02\x01"
                and header[18:20] == b">\0", "Expected x64 little-endian ELF.")
    else:
        raise ValueError("Unknown target.")


def native_target():
    system = platform.system()
    machine = platform.machine().lower()
    require(machine in ("amd64", "x86_64") and struct.calcsize("P") == 8, "Expected x64 host.")
    require(system in ("Linux", "Windows"), "Unsupported build host.")
    return system.lower() + "-x64"


def get_commit():
    try:
        value = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                        stderr=subprocess.DEVNULL, text=True, timeout=5).strip()
        return value if COMMIT.fullmatch(value) else None
    except (OSError, subprocess.SubprocessError):
        return None


def source_dirty():
    if get_commit() is None:
        return None
    try:
        changed = subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain",
                                           "--untracked-files=no"], text=True, timeout=5)
        return bool(changed.strip())
    except (OSError, subprocess.SubprocessError):
        return None


def json_bytes(data):
    return (json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def read_json(path):
    p = Path(path)
    require(p.stat().st_size <= MAX_JSON, "JSON too large.")
    return json.loads(p.read_bytes())


def bundled_license_files():
    """Copy available installed license/notice files, not an exhaustive audit."""
    found = {}
    for name in ("pygame", "pyinstaller"):
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        for item in dist.files or ():
            p = Path(dist.locate_file(item))
            # Pygame wheels may use LGPL.txt instead of LICENSE.
            if (p.is_file() and p.stat().st_size <= 1024 * 1024 and
                    re.match(r"(?i)^(license|licence|copying|notice|lgpl|gpl|copyright)", p.name)
                    and p.suffix.lower() in ("", ".txt", ".md", ".rst")):
                relative = PurePosixPath(str(item).replace("\\", "/"))
                if not relative.is_absolute() and not {"..", "."}.intersection(relative.parts):
                    found[f"licenses/{name}/{relative.as_posix()}"] = p
    candidates = (Path(sys.base_prefix) / "LICENSE.txt",
                  Path(sys.base_prefix) / "LICENSE",
                  Path(os.__file__).resolve().parent / "LICENSE.txt")
    for p in candidates:
        if p.is_file():
            found["licenses/python/LICENSE.txt"] = p
            break
    return found


def dependency_versions():
    wanted = ("pygame", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph",
              "packaging", "pefile", "pywin32-ctypes", "setuptools")
    result = {}
    for name in wanted:
        try:
            result[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    return result


def archive_name(target, version=__version__):
    return f"ChessGame-v{version}-{TARGETS[target][0]}.zip"


def create_bundle(executable, smoke_report, output_dir, target):
    version_check()
    require(native_target() == target, "Build host does not match target.")
    executable, smoke_report, output_dir = map(Path, (executable, smoke_report, output_dir))
    require(executable.is_file() and executable.stat().st_size <= MAX_FILE, "Missing or oversized executable.")
    require(executable.name == TARGETS[target][1], "Unexpected executable name.")
    with executable.open("rb") as stream:
        check_executable_header(stream, target)
    validate_smoke(read_json(smoke_report), target=target)
    files = {TARGETS[target][1]: executable, "QUICKSTART.txt": ROOT / "QUICKSTART.txt",
             "smoke-report.json": smoke_report, "NOTICE.md": ROOT / "NOTICE.md",
             "RELEASE_NOTES.md": ROOT / "docs/RELEASE_NOTES.md"}
    files.update(bundled_license_files())
    manifest = {"schema_version": SCHEMA, "version": __version__, "target": target,
                "source_commit": get_commit(), "source_dirty": source_dirty(),
                "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "python": platform.python_version(), "build_dependencies": dependency_versions(),
                "files": {name: hash_file(path) for name, path in sorted(files.items())}}
    if os.environ.get("GITHUB_ACTIONS") == "true":
        require(manifest["source_commit"] is not None and manifest["source_dirty"] is False,
                "CI build must originate from a clean checked-out commit.")
    output_dir.mkdir(parents=True, exist_ok=True)
    archive = output_dir / archive_name(target)
    # Stage both files; a failed build or verification never leaves a partial ZIP.
    with tempfile.TemporaryDirectory(prefix="release-", dir=output_dir) as temp:
        candidate = Path(temp) / archive.name
        with ZipFile(candidate, "w", ZIP_DEFLATED, compresslevel=6) as z:
            for name, path in sorted(files.items()):
                z.write(path, name)
            z.writestr("manifest.json", json_bytes(manifest))
        checksum = candidate.with_name(candidate.name + ".sha256")
        checksum.write_text(f"{hash_file(candidate)['sha256']}  {candidate.name}\n", encoding="ascii")
        verify_bundle(candidate, expected_target=target, expected_commit=manifest["source_commit"]
                      if os.environ.get("GITHUB_ACTIONS") == "true" else None)
        os.replace(candidate, archive)
        os.replace(checksum, archive.with_name(archive.name + ".sha256"))
    return archive


def verify_bundle(archive, expected_target=None, expected_commit=None):
    archive = Path(archive)
    require(archive.stat().st_size <= MAX_FILE, "Archive too large.")
    checksum = archive.with_name(archive.name + ".sha256")
    require(checksum.stat().st_size <= 512, "Checksum file too large.")
    raw = checksum.read_text(encoding="ascii").strip()
    expected_line = f"{hash_file(archive)['sha256']}  {archive.name}"
    require(raw == expected_line, "ZIP SHA-256 mismatch.")
    with ZipFile(archive) as z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        require(1 <= len(infos) <= MAX_ENTRIES and len({name.casefold() for name in names}) == len(names), "Invalid ZIP member count.")
        for item in infos:
            p = PurePosixPath(item.filename)
            require(not item.is_dir() and not p.is_absolute() and ".." not in p.parts
                    and "\\" not in item.filename and ":" not in item.filename
                    and p.as_posix() == item.filename and not (item.flag_bits & 1)
                    and not stat.S_ISLNK(item.external_attr >> 16)
                    and item.file_size <= MAX_FILE, "Unsafe or oversized ZIP entry.")
        require(sum(i.file_size for i in infos) <= MAX_TOTAL, "ZIP expansion exceeds limit.")
        require("manifest.json" in names and z.getinfo("manifest.json").file_size <= MAX_JSON, "Invalid manifest.")
        manifest = json.loads(z.read("manifest.json"))
        require(isinstance(manifest, dict) and manifest.get("schema_version") == SCHEMA,
                "Invalid manifest schema.")
        target = manifest.get("target")
        require(isinstance(target, str) and target in TARGETS and (expected_target is None or target == expected_target),
                "Target mismatch.")
        require(manifest.get("version") == __version__ and archive.name == archive_name(target), "Archive version mismatch.")
        commit = manifest.get("source_commit")
        require(commit is None or (isinstance(commit, str) and COMMIT.fullmatch(commit)), "Invalid commit.")
        require(expected_commit is None or (expected_commit == commit and manifest.get("source_dirty") is False),
                "Source commit mismatch or dirty source.")
        declared = manifest.get("files")
        required = {TARGETS[target][1], "QUICKSTART.txt", "smoke-report.json", "NOTICE.md", "RELEASE_NOTES.md"}
        require(isinstance(declared, dict) and required.issubset(declared)
                and set(names) == set(declared) | {"manifest.json"}, "Manifest file list mismatch.")
        require(all(n in required or n.startswith("licenses/") for n in declared), "Unexpected packaged file.")
        for name, record in declared.items():
            require(isinstance(record, dict) and isinstance(record.get("sha256"), str)
                    and HEX.fullmatch(record["sha256"]) and type(record.get("bytes")) is int
                    and record["bytes"] == z.getinfo(name).file_size, "Invalid file record.")
            with z.open(name) as stream:
                require(hash_stream(stream) == record, f"Payload checksum mismatch: {name}")
        with z.open(TARGETS[target][1]) as stream:
            check_executable_header(stream, target)
        require(z.getinfo("smoke-report.json").file_size <= MAX_JSON, "Smoke report too large.")
        validate_smoke(json.loads(z.read("smoke-report.json")), target=target)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("--tag")
    pack = sub.add_parser("pack")
    pack.add_argument("--target", required=True, choices=TARGETS)
    pack.add_argument("--executable", required=True, type=Path)
    pack.add_argument("--smoke-report", required=True, type=Path)
    pack.add_argument("--output-dir", type=Path, default=ROOT / "release")
    verify = sub.add_parser("verify")
    verify.add_argument("archive", type=Path)
    verify.add_argument("--target", choices=TARGETS)
    verify.add_argument("--commit")
    args = parser.parse_args()
    try:
        if args.command == "check":
            print(f"Version and assets verified: {version_check(tag=args.tag)}")
        elif args.command == "pack":
            print(create_bundle(args.executable, args.smoke_report, args.output_dir, args.target))
        else:
            manifest = verify_bundle(args.archive, args.target, args.commit)
            print(f"Verified {manifest['version']} {manifest['target']} {len(manifest['files'])} files")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, EOFError, BadZipFile) as exc:
        parser.exit(1, f"Release validation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
