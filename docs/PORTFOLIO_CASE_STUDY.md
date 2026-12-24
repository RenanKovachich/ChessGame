# ChessGame — portfolio case study / estudo de caso

**Repository:** https://github.com/RenanKovachich/ChessGame  
**Portfolio:** https://renankovachich.github.io/Portfolio/  
**Releases:** https://github.com/RenanKovachich/ChessGame/releases

## English

**Problem.** Turn a basic chess programming project into a maintainable desktop
application with a separately testable domain engine and a repeatable
distribution process.

**Solution.** Refactored move validation, board state, game sessions, persistence
and Pygame rendering into distinct layers. Implemented an offline computer
opponent with bounded alpha-beta/negamax, positional evaluation and
quiescence search. Added bilingual configuration, local game recovery, SAN/PGN
and a release pipeline that gates Windows packaging on cross-platform tests.

**Evidence.** Independent rule verification compared 640 positions and
81,920 attack-map queries; the historical perft depth-3 benchmark decreased
from 393.4 ms in Phase 1 to 92.0 ms in Phase 3 on the same Linux environment,
with different runs (not a universal speed claim). Both Phase 4 and Phase 5
passed all 30 tactical acceptance trials; the newer search did not demonstrate
a strength or speed advantage on that small set. See [validation results](../TEST_RESULTS.md).

**Technologies:** Python, Pygame, object-oriented programming, concurrency,
algorithms, unittest, JSON, GitHub Actions, PyInstaller.

**Project card:**  
Offline desktop chess with an original Python engine, asynchronous AI, a
bilingual interface, automated tests and a portable Windows release pipeline.

**Résumé bullet:**  
Developed a modular offline chess application with an independent Python rules
engine, bounded background AI, persistent sessions, automated regression
testing and a gated Windows packaging workflow.

## Português

**Desafio.** Transformar um projeto de programação em aplicativo de xadrez
desktop estruturado, testável e preparado para distribuição.

**Solução.** Separação de regras, sessão, persistência e interface; criação de
IA em segundo plano com algoritmos de busca e avaliação posicional, interface
bilíngue, recuperação de partidas, PGN e pipeline de empacotamento Windows.

**Evidências.** Validação diferencial de 640 posições e 81.920 consultas de
ataque no motor. O benchmark histórico perft de profundidade 3 passou de
393,4 ms (Fase 1) para 92,0 ms (Fase 3) no mesmo ambiente Linux em execuções
distintas. As duas versões da IA resolveram 30 de 30 verificações táticas;
isso não prova aumento de força ou Elo.

**Texto para o portfólio:**  
Aplicativo de xadrez offline com motor próprio em Python, IA em segundo plano,
interface bilíngue, testes automatizados e pipeline de distribuição Windows.

**Bullet de currículo:**  
Desenvolvimento de aplicação desktop modular em Python, com motor de regras
independente, IA com busca limitada em segundo plano, persistência de sessões,
testes de regressão e pipeline automatizado de empacotamento Windows.

Status público: o fluxo cria um rascunho sujeito à validação nativa Windows e
à revisão de direitos de distribuição. Não anuncie um executável como lançado
até a release pública existir.
