# ChessGame — attribution and distribution review / atribuição e distribuição

Project author: Renan Kovachich. This version preserves the original project
assets and the prior game's source. No new source-code license has been chosen
on the author's behalf. The provenance and distribution permission of the 12
original piece images have not been independently verified. Their exact hashes
are documented in `docs/asset_inventory.json`. The application icon is derived
from the original king sprite. Confirm the rights to these assets and choose a
project license (if desired) before promoting the release draft to public.

The runtime embeds Python, Pygame and bundled native libraries (including SDL
components and, on Windows, Tcl/Tk). PyInstaller packages the runtime. Their own
terms and notices apply separately. The packaging script copies available
installed Python/Pygame/PyInstaller license/notice files into the archive; this
is an inventory aid, not a comprehensive review of all linked binaries or
license obligations. The author must review the exact versions and build
contents before public distribution. See the official upstream repositories and
their license files:

- Python: https://www.python.org/
- Pygame: https://github.com/pygame/pygame
- PyInstaller: https://github.com/pyinstaller/pyinstaller
- SDL: https://github.com/libsdl-org/SDL
- Tcl/Tk: https://www.tcl-lang.org/

The independent `chess` reference package is development-only and excluded from
the frozen game. Stockfish is an optional separate user-supplied executable and
is not shipped by ChessGame.

## Português

O autor do projeto é Renan Kovachich. Nenhuma licença de código-fonte foi
escolhida em seu nome; não há confirmação independente da procedência ou da
permissão de redistribuição das imagens originais. Revise-as antes de publicar
o rascunho da release. O empacotador registra os arquivos de licença encontrados
localmente, sem garantir que o inventário cubra todas as bibliotecas nativas.
A biblioteca de referência `chess` é somente para testes; Stockfish não é
incluído.
