# User guide / Guia de uso

The modern Pygame interface is the default. Use Settings / Configurações
to choose Portuguese or English, Sage, Wood or Blue board theme, legal-square
hints, autosave and personal statistics. Use Resume game / Continuar partida
to reopen an unfinished session. The computer plays on a separate board in a
background worker. Clock time is not consumed while the program is closed.

## Controls / Controles

| Input / Entrada | Action / Ação |
|---|---|
| Left click / Clique | Select a piece, move, activate a button / Selecionar peça, mover ou acionar botão |
| Q / R / B / N | Promotion: queen, rook, bishop, knight / Promoção |
| U | Undo last move or human/computer pair / Desfazer |
| D | Draw claim / Reivindicar empate |
| R | Restart game (confirm) / Reiniciar |
| S | Save PGN / Salvar PGN |
| Esc | Cancel selection or dialog / Cancelar |
| Mouse wheel or arrows | Scroll move history / Rolar histórico |
| Enter | Start or confirm / Iniciar ou confirmar |

Against the computer as Black, the board rotates automatically. Available
clocks: untimed, 5+0, 10+5 and 15+10. The clock pauses during the native PGN
file chooser; this is a casual game, not a tournament clock.

## AI / Inteligência artificial

| Level / Nível | Algorithm | Nominal budget |
|---|---|---:|
| Easy / Fácil | Random legal moves | 0.30 s (normally immediate) |
| Medium / Médio | Iterative negamax depth up to 3, quiescence cap 2 | 1.20 s |
| Hard / Difícil | Depth up to 6, quiescence cap 4, transposition table | 3.00 s |

Depth counts half-moves, not full moves. Quiescence can extend lines. The budget
is cooperative and adapts to available clock time; it is not a strict realtime
guarantee. The UI shows completed depth, nodes and time. A cancelled or stale
worker cannot commit its result. An interrupted search uses the best legal move
from the last completed iteration or a legal fallback. The engine is not
Elo-rated and has no opening book, tablebases or neural networks.

## Optional Stockfish / Stockfish opcional

A separate trusted Stockfish executable may be selected via an explicit
command line path:

```cmd
python main.py --stockfish "C:\path\to\stockfish.exe"
ChessGame.exe --stockfish "C:\path\to\stockfish.exe"
```

Select Hard / Difícil. Failed, cancelled, timed-out or illegal external replies
fall back to the built-in engine as appropriate. The adapter was verified with a
synthetic UCI subprocess, not an actual Stockfish binary. It sends FEN only,
without prior repetition history. Hard statistics combine both engines.
Nothing is downloaded, discovered automatically or bundled.

## Local data / Dados locais

- Windows: `%LOCALAPPDATA%\ChessGame\profile.json`
- Linux/macOS: see `chessgame/persistence/profile.py` (`XDG_DATA_HOME` or user data directory).
- One unfinished game and up to 5,000 completed result records are retained.
  Imported PGNs do not count toward statistics. Undo updates recorded outcomes.
  Reset requires confirmation.
- Versioned JSON is validated; invalid files are quarantined where possible.
  A newer unsupported schema is not overwritten.
- Back up the profile before manual modifications; there is no cloud sync.
  Avoid simultaneous independent instances writing the same profile.

PGN: standard initial position, one mainline, SAN, comments/NAGs/ignored
variations, maximum 512 KiB and 1,200 plies. Import loads a local untimed game.
Custom FEN and variants are not supported. Comments and variation trees are not
round-tripped. The game recognizes common dead positions, not every possible
theoretical blocked position; it is not a certified tournament adjudicator.

Classic mode: `python main.py --classic` opens the original compact Phase 2
window; it does not expose the modern session and statistics features.

## Português

O menu Configurações permite ajustar o idioma, tema, dicas de movimentos e
salvamento. Em Estatísticas, consulte as partidas concluídas e o desempenho.
Selecione Continuar partida para retomar a sessão interrompida. O jogo é
offline e não transmite os dados locais. As tabelas acima descrevem os
controles, níveis e limites. O modo clássico preserva a interface compacta
sem os recursos modernos de sessão. O Stockfish é opcional e experimental.
