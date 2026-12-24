# Release guide / Guia de publicação

## 1. Update the repository / Atualizar o repositório

Back up local changes. Extract this source archive into the existing ChessGame
repository, preserving its `.git` directory. Do not replace unrelated local
changes blindly. From Git Bash or CMD:

```bash
git status
git diff --stat
git add .
git diff --cached --stat
git commit -m "Release v6.0.0 - professional publication pipeline"
git push
```

Ensure `.github`, docs, scripts and assets are present. Generated builds,
reports, caches, profiles and environment files should not be committed.
The quality workflow runs on branch pushes and pull requests.

## 2. Native build rehearsal / Ensaio sem publicar

In GitHub Actions, choose **Build and prepare Windows release → Run workflow**
on the updated branch. This runs the reused Linux/Windows × Python 3.11/3.12
quality matrix, then a Windows x64 PyInstaller build, executes the frozen
smoke test and generates a verified ZIP. Download the
**ChessGame-Windows-x64** artifact and extract its outer ZIP to access:

- `ChessGame-v6.0.0-Windows-x64.zip`
- `ChessGame-v6.0.0-Windows-x64.zip.sha256`

The release ZIP contains the executable, quickstart, manifest, smoke report,
release notes, notice and available installed license files. Verify in PowerShell:

```powershell
Get-FileHash .\ChessGame-v6.0.0-Windows-x64.zip -Algorithm SHA256
Get-Content .\ChessGame-v6.0.0-Windows-x64.zip.sha256
```

Compare digest values exactly. Developers can inspect all payload checksums
(without extracting or executing the ZIP) from the source repository:

```cmd
python scripts/release_tools.py verify "C:\Downloads\ChessGame-v6.0.0-Windows-x64.zip" --target windows-x64
```

Keep the checksum file next to the ZIP. Integrity checks are not a digital
signature, nor do they establish trust independently of the source.

### Native local build

On 64-bit Windows with Python 3.12 and the Python launcher, use PowerShell
from the repository root:

```powershell
.\scripts\build_windows.ps1
```

The script creates a dedicated build environment if needed. It verifies version
and asset hashes, installs pinned direct runtime/build requirements, packages
with PyInstaller, runs the frozen smoke and verifies the archive. The manifest
captures installed build dependency versions and source commit when available.
Transitive versions may vary; this is not a bit-for-bit reproducible build.
If the script cannot run due to local policy, use GitHub Actions rather than
disabling policy controls.

## 3. Prepare the versioned release

Only after the branch checks pass and the build rehearsal succeeds, make sure
the tag does not already exist locally or remotely:

```bash
git tag --list v6.0.0
git ls-remote --tags origin refs/tags/v6.0.0
```

If both commands return no existing tag, on the reviewed commit:

```bash
git tag -a v6.0.0 -m "ChessGame v6.0.0"
git push origin v6.0.0
```

The tag starts the matrix again, then rebuilds and verifies the Windows package.
The publish job verifies the version, commit and archive contents and creates
a **draft** on the repository Releases page. It never overwrites an existing
release. A manual workflow run on a branch creates only the Actions artifact.
The user must allow GitHub Actions and its release job's `contents: write`
permission under applicable org/repo policies. Do not store a personal token
in the project.

## 4. Review and publish / Revisar e publicar

Checklist before clicking **Publish release**:

- [ ] All four matrix jobs passed; inspect their quality JSON artifacts.
- [ ] Windows build and frozen smoke report passed; download the artifact and verify SHA-256.
- [ ] Launch the actual Windows app with protections enabled; test PT/EN, local and CPU modes, PGN dialog, clocks, save/resume and statistics.
- [ ] Verify source attribution, original sprites and third-party redistribution notices (see [NOTICE](../NOTICE.md)).
- [ ] Check draft title, notes, version, archive and checksum. Publish only after approval.
- [ ] Check the public Releases page in a signed-out window. Confirm the portfolio links work.

If a draft already exists after a failed rerun, inspect or complete it manually.
Do not move or force-update a published tag. If fixes change a released
artifact, update version metadata and issue a new tag. Update versions in
`chessgame/__init__.py`, `scripts/windows_version.txt`, `QUICKSTART.txt`,
`README.md`, `docs/RELEASE_NOTES.md` and `CHANGELOG.md`.

## 5. Status of this supplied package

The source package was assembled and tested in Linux. The native Windows build,
GitHub workflow and actual public release have not been executed in the provided
environment. No license was selected for the author's source or original
sprites. That review and interactive Windows validation remain publication
gates.
