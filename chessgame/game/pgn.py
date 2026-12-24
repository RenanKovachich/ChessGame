"""PGN mainline import/export for standard initial-position chess.

Bounded, transactional parsing: files never mutate the current session.
Comments, NAGs and variations are ignored on import; export writes the mainline.
"""
from pathlib import Path
import re
import textwrap
from .session import GameSession
from .notation import parse_san

MAX_BYTES = 512 * 1024
MAX_PLIES = 1200
RESULTS = {"1-0", "0-1", "1/2-1/2", "*"}
TAG = re.compile(r'^\s*\[([A-Za-z0-9_]+)\s+"((?:\\.|[^"\\])*)"\]\s*', re.MULTILINE)
MOVE_NUMBER = re.compile(r"^\d+\.(?:\.\.)?")


def export_pgn(session):
    config = session.config
    player = "Computador" if config.mode == "computer" else "Jogador"
    white = player if config.mode == "computer" and config.human_color == "black" else "Brancas"
    black = player if config.mode == "computer" and config.human_color == "white" else "Pretas"
    tags = {"Event": "ChessGame", "Site": "Local", "Date": "????.??.??", "Round": "-",
            "White": white, "Black": black, "Result": session.result}
    tags["TimeControl"] = "-" if config.seconds is None else f"{config.seconds}+{config.increment}"
    header = "\n".join(f'[{key} "{value}"]' for key, value in tags.items())
    tokens = []
    for i, record in enumerate(session.history):
        if i % 2 == 0:
            tokens.append(f"{i // 2 + 1}.")
        tokens.append(record.san)
    tokens.append(session.result)
    return header + "\n\n" + "\n".join(textwrap.wrap(" ".join(tokens), width=80)) + "\n"


def _mainline(text):
    output, depth, comment = [], 0, None
    for char in text:
        if comment:
            if (comment == "{" and char == "}") or (comment == ";" and char in "\r\n"):
                comment = None
                output.append(" ")
            continue
        if char in "{;":
            comment = char
            output.append(" ")
        elif char == "(":
            depth += 1
            output.append(" ")
        elif char == ")":
            depth -= 1
            if depth < 0:
                raise ValueError("Variação PGN inválida.")
        elif char == "}":
            raise ValueError("Comentário PGN inválido.")
        elif not depth:
            output.append(char)
    if depth or comment == "{":
        raise ValueError("Comentário ou variação não encerrado.")
    return "".join(output)


def import_pgn(text):
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("PGN maior que 512 KiB.")
    text = text.lstrip("\ufeff")
    tags = {}
    while match := TAG.match(text):
        key, value = match.groups()
        if key in tags:
            raise ValueError("Cabeçalhos repetidos ou múltiplas partidas.")
        tags[key] = value
        text = text[match.end():]
    if tags.get("SetUp") not in (None, "0") or "FEN" in tags or tags.get("Variant", "Standard").lower() not in ("standard", "chess"):
        raise ValueError("Apenas partidas clássicas a partir da posição inicial são aceitas.")
    if tags.get("Result", "*") not in RESULTS:
        raise ValueError("Resultado PGN inválido.")
    session = GameSession()
    result = None
    tokens = re.sub(r"\$\d+", " ", _mainline(text)).split()
    for token in tokens:
        token = MOVE_NUMBER.sub("", token)
        if not token or token == "...":
            continue
        if result is not None:
            raise ValueError("Há conteúdo após o resultado; importe somente uma partida.")
        if token in RESULTS:
            result = token
            continue
        if len(session.history) >= MAX_PLIES:
            raise ValueError("Limite de 1.200 meios-lances atingido.")
        if session.board.outcome:
            raise ValueError("Há lances após o fim da partida.")
        move = parse_san(session.board, token)
        if not session.play(move):
            raise ValueError("Lance não aceito: " + token)
    declared = tags.get("Result", result or "*")
    if result is not None and declared != result:
        raise ValueError("Resultados do cabeçalho e da partida divergem.")
    if session.board.outcome and declared != session.result:
        raise ValueError("O resultado declarado contradiz a posição final.")
    if session.board.outcome is None and declared != "*":
        winner = {"1-0": "white", "0-1": "black", "1/2-1/2": None}[declared]
        session.board.finish("recorded_result", winner)
    return session


def load_pgn(path):
    with Path(path).open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("PGN maior que 512 KiB.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    return import_pgn(text)


def save_pgn(session, path):
    Path(path).write_text(export_pgn(session), encoding="utf-8")
