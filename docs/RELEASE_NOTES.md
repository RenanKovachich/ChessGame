# ChessGame v6.0.0 — Professional publication

## Highlights

- Original Python rules engine, modular Pygame UI and bounded background AI.
- Portuguese/English interface, local two-player and computer modes, themes,
  clocks, PGN import/export, local statistics, autosave and resume.
- Reusable cross-platform quality gate (Linux/Windows, Python 3.11/3.12).
- Versioned portable Windows x64 archive, smoke report, build manifest and SHA-256
  verification of the archive and its payload.
- Release draft is created only after the matrix and Windows packaged smoke
  pass. Review the rights/third-party notices and test the visible Windows app
  before publishing. Executable is unsigned.
- Technical architecture, reproducible benchmarks and portfolio case study.

Download the ZIP built by the workflow, verify its adjacent checksum, and extract
all contents. Run `ChessGame.exe` on Windows x64. No separate Python installation
is needed for the packaged application. Stockfish is an optional external
experimental integration; the core engine runs offline.

## Português

Versão de consolidação do projeto: motor próprio, IA em segundo plano,
interface bilíngue, sessões persistentes e pipeline reutilizável de testes.
O ZIP Windows contém relatório de smoke test, manifesto e checksum SHA-256.
A release é criada como rascunho após os testes; valide o aplicativo no Windows,
revise a atribuição e confirme manualmente a publicação. Não há assinatura
digital nem Stockfish incluído.
