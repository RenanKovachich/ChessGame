"""Optional UCI process adapter. Only a user-supplied local executable is run.

No downloads, shell, network, or bundled engine. Every returned move is checked
against ChessGame's own legal moves. Failures fall back to the internal engine.
"""
from dataclasses import replace
from pathlib import Path
from queue import Empty, Full, Queue
import subprocess
from threading import Event, Thread
from time import monotonic

from .ai import SearchResult, analyze

MAX_LINE = 4096
MAX_LINES = 256


class UCIError(Exception):
    pass


def fen(board):
    ranks = []
    for y in range(8):
        row, empty = "", 0
        for x in range(8):
            piece = board.get_piece_from_pos((x, y))
            if piece is None:
                empty += 1
                continue
            if empty:
                row += str(empty)
                empty = 0
            row += piece.notation if piece.color == "white" else piece.notation.lower()
        if empty:
            row += str(empty)
        ranks.append(row)
    rights = set(board._castling_rights())
    castling = "".join(symbol for color, side, symbol in
                       (("white", "K", "K"), ("white", "Q", "Q"), ("black", "K", "k"), ("black", "Q", "q"))
                       if (color, side) in rights)
    ep = board.en_passant_target
    ep_text = chr(97+ep[0]) + str(8-ep[1]) if ep else "-"
    return f'{"/".join(ranks)} {"w" if board.turn == "white" else "b"} {castling or "-"} {ep_text} {board.halfmove_clock} {board.fullmove_number}'


def uci_move(move):
    def square(pos):
        return chr(97+pos[0]) + str(8-pos[1])
    return square(move.origin) + square(move.target) + (move.promotion or "").lower()


def _reader(stream, queue, done):
    try:
        while not done.is_set():
            line = stream.readline(MAX_LINE+1)
            if not line or len(line) > MAX_LINE:
                break
            line = line.decode("ascii", errors="replace").strip()
            # Ignore unsolicited text and diagnostic lines (avoid unbounded
            # buffering). Only the three protocol replies we need are kept.
            if line in ("uciok", "readyok") or line.startswith("bestmove "):
                try:
                    queue.put(line, timeout=.05)
                except Full:
                    break
    except (OSError, ValueError):
        pass
    finally:
        done.set()


def _external(board, executable, budget, stop):
    start = monotonic()
    deadline = start + budget
    path = Path(executable).expanduser().resolve()
    if not path.is_file():
        raise UCIError("Engine executable not found.")
    if stop.is_set():
        raise UCIError("Cancelled.")
    queue, done = Queue(MAX_LINES), Event()
    # Direct executable path, no command parsing or shell. Suppress console
    # flash for the optional Windows child process. Stderr is discarded.
    process = subprocess.Popen([str(path)], cwd=str(path.parent), stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    reader = Thread(target=_reader, args=(process.stdout, queue, done), daemon=True,
                    name="ChessGame-UCI-reader")
    reader.start()
    try:
        def send(command):
            process.stdin.write((command+"\n").encode("ascii"))
            process.stdin.flush()

        def wait_for(prefix):
            while not stop.is_set():
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                try:
                    line = queue.get(timeout=min(.04, remaining))
                except Empty:
                    if done.is_set():
                        break
                    continue
                if line == prefix or line.startswith(prefix + " "):
                    return line
            raise UCIError("Engine stopped or timed out.")

        send("uci")
        wait_for("uciok")
        send("setoption name Threads value 1")
        send("setoption name Hash value 16")
        send("isready")
        wait_for("readyok")
        send("position fen " + fen(board))
        # Reserve some time for transport/cleanup and a legal fallback.
        milliseconds = int((deadline-monotonic()-0.12)*1000)
        if milliseconds <= 0:
            raise UCIError("Insufficient engine time.")
        send(f"go movetime {milliseconds}")
        reply = wait_for("bestmove").split()
        if len(reply) < 2:
            raise UCIError("Invalid bestmove.")
        legal = {uci_move(m): m for m in board.legal_moves()}
        move = legal.get(reply[1])
        if move is None or stop.is_set():
            raise UCIError("Illegal bestmove or cancelled.")
        return SearchResult(move, None, 0, 0, 0, 0, 0, monotonic()-start,
                            "external", "stockfish")
    finally:
        # Terminate even on invalid protocol, timeout, cancellation or exit.
        done.set()
        try:
            process.kill() if process.poll() is None else None
            process.wait(timeout=.5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        reader.join(timeout=.25)
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass


def analyze_with_engine(board, difficulty, *, stop=None, budget=None, executable=None):
    """Hard may use a manually supplied UCI engine; all other levels stay local.

    At most the original thinking budget is available for both attempts,
    excluding bounded process cleanup and individual OS calls.
    """
    from .ai import SETTINGS
    stop = stop if stop is not None else Event()
    seconds = SETTINGS[difficulty][1] if budget is None else min(SETTINGS[difficulty][1], max(0.0, budget))
    start = monotonic()
    if not executable or difficulty != "hard" or seconds < .35 or board.outcome or stop.is_set():
        return analyze(board, difficulty, stop=stop, budget=seconds)
    try:
        return _external(board, executable, seconds, stop)
    except (UCIError, OSError, ValueError, subprocess.SubprocessError):
        result = analyze(board, difficulty, stop=stop, budget=max(0.0, seconds-(monotonic()-start)))
        return replace(result, elapsed=monotonic()-start, engine="internal_fallback")
