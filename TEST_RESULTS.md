# ChessGame — Phase 6 validation report

## Environment and result

Python 3.12.16, Pygame 2.6.1, chess 2.0.0 (reference oracle, development-only), Linux with SDL dummy video/audio.

**118 automated tests passed** (0 failures, 0 errors, 0 skipped). All 104 Phase 5 tests are retained. Phase 6 adds 14 tests for version and sprite integrity, smoke validation, host/architecture validation, manifest round-trip, commit checks, archive/payload alteration, unsafe ZIP paths, duplicate paths and missing members. Source and frozen Linux smoke checks passed.

The actual structured local evidence is stored in [docs/VALIDATION_EVIDENCE.json](docs/VALIDATION_EVIDENCE.json). Native Windows, cloud CI and public publication are not verified in this environment.

## Phase 6 publication gate

| Check | Local result |
|---|---|
| Version 6.0.0 matched application, quickstart, README, Windows resources and release notes | Passed |
| 12 original sprite hashes matched the preserved inventory | Passed |
| Full automated suite (118 tests) | Passed |
| Source smoke test | Passed |
| Actual Linux x64 PyInstaller build and frozen smoke test (8 checks) | Passed |
| Local Linux ZIP generation, executable-header check, manifest, outer + inner hashes | Passed |
| Workflow YAML parsing / pinned action references | Passed (static validation only) |
| Windows PE fixture and archive tampering tests | Passed (synthetic fixtures, not native build) |
| GitHub Actions matrix, Windows binary, draft release / public release | Prepared; not executed remotely |
| Portfolio HTML references, unique IDs, image, original PDFs and assets preserved | Passed |
| Portfolio JavaScript PT/EN, theme and filters in simulated DOM | Passed |
| Portfolio visual render in a real browser | Not completed (browser binary unavailable) |

The new source snapshot does not change the game engine or profile schema.
Local fixture tests do not prove that the Windows build works. The release
workflow creates a draft after all checks, not an automatically published
release. The Linux ZIP is validation evidence only; the supplied deliverable
is the source project, with native Windows build configured.

### Rules & correctness

| Test | Result |
|---|---:|
| Initial perft depth 1 / 2 / 3 / 4 | 20 / 400 / 8,902 / 197,281 |
| Kiwipete perft depth 1 / 2 / 3 | 48 / 2,039 / 97,862 |
| Reference differential positions | 640 |
| Attack-map queries (64 squares × 2 colors × 640 positions) | 81,920 |
| SAN differential | Four seeded games of up to 75 plies |
| Undo | Ordinary move, capture, castling, en passant, underpromotion, repetition and terminal-state restoration |
| Clocks | Fake monotonic time: increment, pause, undo, flag and bare-king timeout draw |
| PGN | Real UTF-8 file roundtrip, comments/NAGs/variations, mate and legal moves, invalid/oversized/contradictory input rejection |
| AI | Legal moves at all levels, mate in one, bounded/cancelled search, stale-worker rejection |
| Modern Pygame | Menu, input, clock configuration, undo, modal promotion, flipped coordinates, simulated file chooser + real PGN, cache/idle, queued input and quit |

The tests use actual Pygame with a simulated display. GUI screenshots under `docs/screenshots/` were rendered from the actual project and visually reviewed.

## Phase 5 AI validation

| Check | Result |
|---|---|
| Material/position evaluation and color symmetry | Passed |
| Queen capture, defended capture avoidance, promotion, mate in one | Passed |
| Unique forced mate in two (verified with the independent reference) | Passed |
| Node budget, zero-time fallback, time budget, cancellation, immutable committed board | Passed |
| Transposition bounds with repetition/clock context and normalized mate scores | Passed |
| Simulated UCI process: legal/illegal reply, missing executable, timeout, cancel, process cleanup, FEN | Passed |
| Worker generation isolation, bilingual diagnostic strings, updated UI | Passed |
| Frozen Linux smoke with a real background AI move | Passed |
| Physical Stockfish binary and native Windows workflow | Not executed |

### Tactical benchmark

Fixed ten tactical cases, three repetitions each in separate processes, hard mode with the same 0.15 s nominal search budget. Four unique mate-in-two positions were generated using a seeded KQK sample and checked exhaustively using the development reference. The six other cases assess mates, hanging queens, avoiding a defended rook and promotion. The criterion for the defended rook is avoiding that specific unsound capture, not proof of the globally best move.

| Measure | v4.0.0 | v5.0.0 |
|---|---:|---:|
| Acceptance checks passed | 30/30 | 30/30 |
| Legal moves | 30/30 | 30/30 |
| Median wall time | 37.98 ms | 114.28 ms |

The newer search spends more time on some cases due to tactical extensions and a deeper maximum. Both versions solve this small set; it does not establish a strength increase, performance speedup, or an Elo rating. Raw trials including depth, nodes, quiescence nodes, table hits and cutoffs (v5) are in `benchmarks/ai_results.json`. Timings vary with hardware/load; the budget is cooperative.

Reproduce: `python benchmarks/ai_benchmark.py --budget 0.15 --repeats 3`. To compare older releases, use `--project PATH_TO_V4_ROOT` in a separate process.

## Retained Phase 4 distribution and persistence

| Check | Result |
|---|---|
| JSON profile roundtrip, invalid input, corrupt-file quarantine and future version protection | Passed |
| Resume replay, clocks, per-move snapshots, persistence across application instances | Passed |
| Outcome tracking, undo, import exclusion and reset | Passed |
| Bilingual settings, theme, hints and statistics rendering | Passed |
| Source smoke test (SDL dummy, actual Pygame) | Passed |
| PyInstaller 6.20.0 Linux x86-64 one-file build | Passed |
| Frozen binary smoke test | Passed: sprites, render, move, preferences, recovery, PGN, statistics, background AI; Tk 9.0 |
| Windows x64 PowerShell build and GitHub Actions release | Configured; not executed here |

The example statistics screenshots contain illustrative data and are not a user's actual game history.

Reproduce the source smoke test: `python main.py --smoke-test --smoke-report smoke-report.json`.

## Historical comparable benchmark (Phases 1–3)

Same fixed workload as Phase 2: median of five initial-position perft depth-3 runs (8,902 leaf positions). Classic renderer is used for comparable frame hashes and asset-I/O metrics; this is not a modern-UI FPS measurement.

| Measure | Phase 1 | Phase 2 | Phase 3 |
|---|---:|---:|---:|
| Perft depth 3 | 393.4 ms | 98.3 ms | 92.0 ms |
| Classic startup image loads | 32 | 12 | 12 |
| Additional classic loads after move and restart | 32 | 0 | 0 |
| Classic display flips in 120 unchanged requests | 120 | 0 | 0 |
| Classic legal-move calls in 120 unchanged requests | 120 | 0 | 0 |

The comparison is measured in the same Linux environment but different runs; small timing differences are not proof of a new speedup. Raw samples and classic frame hashes are in `benchmarks/results.json`. The modern renderer separately passes tests for 12 initial cached images, zero new loads when restarting and no drawing when the view is unchanged. A timed match wakes periodically for clock updates; an active computer search wakes for polling. All 12 original PNG files remain byte-identical.

## Reproduce

```text
python -m pip install -r requirements-dev.txt
python scripts/run_quality.py
python main.py --smoke-test --smoke-report ci/source-smoke.json
python benchmarks/measure.py
```

## Limitations and CI

Native Windows UI and OS file chooser were not exercised interactively. The chooser was mocked for integration tests; real PGN disk reads/writes were tested. GitHub Actions workflow is supplied but has not run on the user's actual GitHub repository. The Windows PowerShell script and Windows executable were not run in this Linux environment. The frozen Linux smoke test is not proof of Windows compatibility. No full dead-position proof, certified Elo, complete PGN dialect support, CPU/FPS claim or network multiplayer is asserted. The optional UCI adapter was tested with simulated subprocesses, not an installed Stockfish engine; it sends FEN only. Search depth and time are adaptive, and the maximum quiescence depth is an approximation.
