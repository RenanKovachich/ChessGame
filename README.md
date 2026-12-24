# ChessGame — v6.0.0

**Offline desktop chess with an original Python rules engine and a bilingual Pygame interface.**  
By [Renan Kovachich](https://github.com/RenanKovachich).

[English](#english) · [Português](#português) · [Architecture](docs/ARCHITECTURE.md) · [Validation](TEST_RESULTS.md) · [Release guide](docs/RELEASE_GUIDE.md)

![ChessGame quality gate](https://github.com/RenanKovachich/ChessGame/actions/workflows/tests.yml/badge.svg)
![ChessGame real game screen in English](docs/screenshots/ai-match-en.png)

## English

ChessGame began as a programming project and evolved into an offline desktop
application with independent rules, game-session, persistence and presentation
layers. The built-in computer opponent uses bounded iterative-deepening
negamax/alpha-beta, positional evaluation, quiescence and a history-aware cache.

- Standard chess: legal moves, castling, en passant, promotion, checkmate and supported draws.
- Two local players or three computer difficulty levels, clock presets and undo.
- Portuguese/English interface, board themes, move history, PGN import/export.
- Local autosave/resume, personal statistics and no external network dependency.
- Optional user-supplied UCI engine in Hard mode (experimental).
- Automated cross-platform quality gate and verified portable-release packaging.

### Run from source

Use Python **3.11 or 3.12**; Python 3.12 x64 is required for the Windows build.
In Windows CMD, from the repository root:

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

On Linux/macOS, use `python3 -m venv .venv` and `source .venv/bin/activate`.
The native PGN file chooser requires Tk/Tcl.

### Portable Windows distribution

Open [GitHub Releases](https://github.com/RenanKovachich/ChessGame/releases).
When v6 is published, download `ChessGame-v6.0.0-Windows-x64.zip` and its
`.sha256` file, compare the SHA-256, extract all files and run `ChessGame.exe`.
The package is unsigned; do not disable OS protections. No additional Python
installation is needed for the portable binary.

### Validate and reproduce

```cmd
python -m pip install -r requirements-dev.txt
python scripts/run_quality.py
python main.py --smoke-test --smoke-report ci/source-smoke.json
python benchmarks/measure.py
python benchmarks/ai_benchmark.py
```

See the [validation report](TEST_RESULTS.md) for measured results, limitations
and actual local test status. The CI badge reflects GitHub only after the
workflow runs there. The development-only `chess` package is an independent
test oracle and does not power the game.

### Engineering documentation

| Document | Contents |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Components, domain model, data flow, algorithms and design tradeoffs |
| [User guide](docs/USER_GUIDE.md) | Controls, settings, AI, data and limitations |
| [Validation](TEST_RESULTS.md) | Test suite, rules/perft, tactical benchmark and release checks |
| [Release guide](docs/RELEASE_GUIDE.md) | CI pipeline, Windows build and public release checklist |
| [Release notes](docs/RELEASE_NOTES.md) | Version 6.0.0 notes |
| [Portfolio case study](docs/PORTFOLIO_CASE_STUDY.md) | Bilingual project presentation and evidence |
| [Attribution and distribution review](NOTICE.md) | Asset provenance and third-party notices |
| [Changelog](CHANGELOG.md) | Project evolution |

### Screenshots

![Bilingual setup menu](docs/screenshots/menu-en.png)
![Settings — Portuguese](docs/screenshots/settings-pt.png)
![Statistics — illustrative data](docs/screenshots/stats-en-demo.png)

## Português

**ChessGame** é um jogo de xadrez desktop criado em Python, com motor de regras
próprio, interface Pygame bilíngue e inteligência artificial local.

- Dois jogadores locais ou computador em três dificuldades.
- Regras clássicas, promoção, roque, en passant, relógio, desfazer e empates suportados.
- Histórico SAN, importação/exportação de PGN, salvamento automático e retomada.
- Temas, idioma, estatísticas e diagnóstico de busca da IA.
- Busca alfa-beta com aprofundamento iterativo, avaliação posicional, quiescência e cache.
- Pipeline de qualidade e empacotamento portátil para Windows x64.

### Executar

No CMD, dentro da pasta do projeto:

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

### Compilar e publicar

O script `scripts/build_windows.ps1` prepara o executável, testa a versão
empacotada, monta o ZIP versionado e verifica o manifesto de integridade.
Também é possível disparar o workflow **Build and prepare Windows release**
manualmente pela aba Actions, sem publicar nada.

Após revisar e enviar os arquivos ao GitHub, a tag `v6.0.0` dispara a matriz de
testes e a compilação Windows. A automação cria **um rascunho de release**, não
uma publicação pública imediata. Valide a aplicação no Windows, revise a
atribuição e confirme a publicação conforme o [guia de release](docs/RELEASE_GUIDE.md).

Os dados locais permanecem em `%LOCALAPPDATA%\ChessGame\profile.json` no Windows.
A atualização não altera o formato de perfil da Fase 5. O aplicativo não
transmite os dados pela internet. Consulte o [guia de uso](docs/USER_GUIDE.md).

### Limitações

O Stockfish opcional não é incluído nem foi validado com um binário real.
A IA própria não possui classificação Elo certificada; os benchmarks são
controlados e não representam garantia de desempenho. O empacotamento Linux
foi validado neste ambiente; o executável e a pipeline nativa Windows ainda
devem ser validados no GitHub Actions ou no computador do autor. Nenhuma
nova licença é atribuída ao código ou aos recursos originais sem a decisão
do autor; veja [NOTICE.md](NOTICE.md).

[Portfólio profissional](https://renankovachich.github.io/Portfolio/).
