# Changelog

## v6.0.0 — Phase 6: Professional publication

- Reuse a cross-platform CI matrix as a mandatory gate for Windows packaging.
- Pin workflow actions to verified upstream commit SHAs and restrict repository write access to draft-release creation.
- Add version consistency checks, original sprite inventory, structured quality results, release manifest, per-file SHA-256 and archive verification.
- Create versioned Windows artifacts and draft releases for maintainer review rather than immediate public publication.
- Add bilingual user/release documentation, architecture, portfolio case study, attribution inventory and contribution templates.
- Preserve the Phase 5 engine, interface, profile schema and existing features.

## v5.0.0 — Phase 5: Advanced computer opponent

- Introduce tapered positional evaluation (material, pawn structure, piece placement, king activity and other classic heuristics).
- Add bounded quiescence, capture/promotion ordering, deeper iterative-deepening alpha-beta/negamax, normalized mate scores and bounded history-aware transposition entries.
- Track automatic repetition and 75-move draws in speculative nodes; preserve committed board state on interruption.
- Adapt time budgets to the remaining game clock; retain the last completed iteration or a legal fallback, and discard stale/cancelled results.
- Display bilingual difficulty descriptions and actual last-search depth, node count and elapsed time.
- Add optional explicitly supplied local UCI engine for hard mode, no bundled binary; validate moves, handle timeout, cancel and fall back to the built-in opponent.
- Retain the Phase 4 profile schema, three difficulty identifiers, offline modes and release automation.
- Add 24 tests, reproducible tactical comparison, AI smoke check and version 5.0.0 Windows metadata.

## v4.0.0 — Phase 4: Professionalization and distribution

- Add Portuguese/English localization to the modern UI and PGN dialog feedback.
- Add three board themes, legal-move indicator preference and autosave settings.
- Save a versioned local JSON profile with atomic writes, corrupt-file recovery and future-version protection.
- Resume unfinished games, preserving move history, undo snapshots, game configuration and clocks.
- Add local statistics and confirmation before replacing a checkpoint or clearing results. Imported PGNs are excluded; outcomes are updated idempotently when undoing.
- Include a portable single-file PyInstaller specification, Windows icon/version metadata, build script, smoke checks, distribution ZIP and checksum generation.
- Add a GitHub Actions Windows build/release workflow, version-tag validation and separate publish permissions.
- Extend the suite to 80 automated tests, add bilingual screenshots and document local data and release workflow.

## Phase 3 — Modern desktop, AI and game features

- Add modern 1120 × 760 Pygame UI with configuration menu, board orientation, history, status, clocks, confirmations and click-based promotion.
- Add offline AI with easy/medium/hard levels, iterative-deepening negamax/alpha-beta for medium/hard, private board copy and cancellation-safe worker.
- Add game sessions, optional monotonic clocks, per-move increments, resignations, clock expiry and undo.
- Persist exact engine undo records and repetition counts without changing the Phase 2 simulation path.
- Add SAN history, bounded standard-position, single-mainline PGN import/export and an example game.
- Keep the classic UI available using `python main.py --classic`; preserve all 12 PNG sprites.
- Add actual UI screenshots, extended regression tests and a least-privilege Linux/Windows GitHub Actions workflow.

## Phase 2 — Architecture and performance

- Separate the standard-library engine from controller, Pygame renderer, assets and event loop.
- Replace repeated per-piece ray construction with shared precomputed geometry and target-centric attack queries.
- Cache immutable legal-move results only for committed positions; invalidate on a committed move and restore on failure. Bypass caches in nested simulations.
- Keep the game state revision separate from transient UI state; invalidate stale selections on external commits.
- Reuse 12 scaled images and one static board background per renderer, including after restart/promotion.
- Render on visual changes or window exposure; wait for events while idle rather than redraw every frame.
- Preserve the original 600 × 600 board, sprites, controls, promotion and result overlays.
- Extend perft to depth 4 (initial) and depth 3 (Kiwipete), reference attack-map checks, architectural/cache tests and actual Pygame smoke tests.
- Add reproducible Phase 1/2 benchmark and bilingual migration documentation.
- Remove the old mixed `data/classes/` implementation; all new engine modules are under `chessgame/engine/`.

## Phase 1 — Rules and stability

- Correct false checkmate, castling legality, pawn attack maps, and coordinate/bounds handling.
- Implement en passant, all four promotion choices, stalemate, supported draw rules and terminal-state lock.
- Use transactional simulation and commit rollback.
- Add regression tests, test-only reference oracle and project documentation.
