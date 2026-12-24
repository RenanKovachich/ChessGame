"""Launch ChessGame (modern by default, classic interface optional)."""
import argparse
import json
import os
from pathlib import Path
from chessgame import __version__


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--classic", action="store_true", help="Use the original Phase 2 window")
    parser.add_argument("--stockfish", type=Path, help="Optional trusted local UCI executable for hard mode")
    parser.add_argument("--smoke-test", action="store_true", help="Run non-interactive executable verification")
    parser.add_argument("--smoke-report", type=Path, help="Write a JSON verification result")
    args = parser.parse_args()
    if args.smoke_test:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
        try:
            from chessgame.ui.smoke import run
            result = run()
            code = 0
        except Exception as exc:
            result = {"status": "failed", "version": __version__, "error": repr(exc)}
            code = 1
        if args.smoke_report:
            args.smoke_report.write_text(json.dumps(result, indent=2), encoding="utf-8")
        elif __import__("sys").stdout is not None:
            print(json.dumps(result))
        return code
    if args.classic:
        from chessgame.ui.app import main as run
        run()
    else:
        from chessgame.ui.desktop_app import main as run
        run(stockfish_path=args.stockfish)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
