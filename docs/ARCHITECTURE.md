# Architecture / Arquitetura

## Context and boundaries

ChessGame is a desktop monolith intentionally divided into independently
testable Python modules. The rules engine has no UI dependency. Pygame is
used for events/rendering; Tk/Tcl supplies the native PGN file dialog.
No network service, account system or database server is needed.

```mermaid
flowchart TD
    U["Pygame event loop and renderer"] --> C["Desktop controller"]
    C --> S["Game session + clocks + SAN"]
    S --> B["Board / rules / legal moves"]
    C --> P["Profile store and checkpoint JSON"]
    P --> S
    C --> W["Cancellable AI worker"]
    W --> A["Negamax + evaluation + quiescence"]
    A --> B
    W -. optional .-> X["User-supplied UCI process"]
    C --> G["PGN import / export"]
    G --> S
    T["Independent test oracle (development only)"] -. checks .-> B
```

## Responsibilities

| Module | Responsibility |
|---|---|
| `chessgame/engine/board.py` | Position, legal moves, attack maps, simulated/committed moves, undo, game outcome |
| `engine/pieces.py`, `geometry.py` | Piece logic and precomputed board geometry |
| `engine/ai.py`, `evaluation.py` | Bounded negamax search, alpha-beta, quiescence, material/positional scoring |
| `engine/uci.py` | Optional subprocess transport; timeout/cancel, legal move validation, fallback |
| `game/session.py`, `clock.py` | Public game use cases, immutable game config, monotonic clock and history |
| `game/notation.py`, `pgn.py` | SAN formatting/parsing and bounded PGN exchange |
| `persistence/profile.py`, `checkpoint.py` | Versioned local JSON, atomic writes, validation, replay and statistics |
| `ui/desktop_app.py`, `desktop_controller.py` | Event dispatch, state orchestration, background search generation and cancellation |
| `ui/desktop_renderer.py`, `assets.py`, `i18n.py` | Rendering, cached resources and localized strings |
| `scripts/release_tools.py` | Version consistency, original asset hashes, archive assembly and integrity verification |
| `scripts/run_quality.py` | Automated test gate with machine-readable quality report |

## Move lifecycle

```mermaid
sequenceDiagram
    actor Player
    participant UI as Desktop controller
    participant S as Game session
    participant B as Rules board
    participant P as Profile store
    participant W as Background worker
    Player->>UI: Select / attempt move
    UI->>S: Submit move
    S->>B: Validate and commit
    B-->>S: New position and outcome
    S-->>UI: SAN and clock snapshot
    UI->>P: Update saved checkpoint / results
    opt Computer turn
        UI->>W: Copy board, token, time budget
        W-->>UI: Search result (same generation only)
        UI->>S: Revalidate legal move and commit
        UI->>P: Persist new state
    end
```

## Tradeoffs and validation

- The board's committed revision/history is distinct from speculative search.
  The worker uses a board copy and generation tokens; its result cannot commit
  after cancellation or an intervening game change.
- The positional search has bounded table size (12,000), quiescence depth,
  nominal time and clock constraints. Its repetition-aware key includes relevant
  history and halfmove count. Cached bounds are depth/context-sensitive; mate
  scores are normalized across ply.
- Static evaluation is intentionally heuristic rather than an external neural
  network. The optional UCI adapter does not ship a binary; FEN-only external
  transport cannot convey earlier repetition occurrences.
- JSON local storage keeps distribution simple. Writes replace files atomically
  and schema validation protects damaged or future profiles, but there is no
  multi-process transactional database.
- Standard-library unit tests, headless Pygame integration tests, perft and
  differential tests against the independent development oracle support
  regression testing. Benchmark results are historical controlled measurements
  rather than an Elo or general performance guarantee.

## Publication pipeline

```mermaid
flowchart LR
    A["Push / PR"] --> B["Quality matrix: Linux + Windows / Python 3.11 + 3.12"]
    T["Version tag or manual build"] --> B
    B -->|tag or manual build only, all pass| C["Windows x64: PyInstaller"]
    C --> D["Frozen smoke + manifest + SHA-256"]
    D --> E["Downloadable Actions artifact"]
    E -->|version tag| F["Verify commit, archive and members"]
    F --> G["Draft release"]
    G --> H["Maintainer review and Publish"]
```

The matrix workflow is reused by the release workflow; the release job receives
write access only for creating its draft. Actions are pinned to verified
upstream commit SHAs. The manifest links a verified build to the checked-out
commit and records dependency versions; process reproducibility does not mean
bit-for-bit identical PyInstaller output or signed authenticity.

The complete implementation history is summarized in [CHANGELOG](../CHANGELOG.md).
