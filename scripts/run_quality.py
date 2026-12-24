"""Run all unit/integration tests; write a portable CI quality report."""
import argparse
import json
import os
from pathlib import Path
import platform
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chessgame import __version__
from scripts.release_tools import version_check

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / "ci/quality-report.json")
    args = parser.parse_args()
    for key, value in {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy",
                       "PYGAME_HIDE_SUPPORT_PROMPT": "1"}.items():
        os.environ[key] = value
    version_check()
    start = time.monotonic()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = result.wasSuccessful() and not result.skipped and result.testsRun >= 118
    report = {"status": "passed" if passed else "failed", "version": __version__,
              "platform": platform.system(), "python": platform.python_version(),
              "tests": result.testsRun, "failures": len(result.failures),
              "errors": len(result.errors), "skipped": len(result.skipped),
              "seconds": round(time.monotonic()-start, 3)}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report))
    return 0 if passed else 1

if __name__ == "__main__":
    raise SystemExit(main())
