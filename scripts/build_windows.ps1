<#
.SYNOPSIS
Build a portable Windows executable, smoke-test it, then create release ZIP and SHA256.
Run from any directory using Windows PowerShell or PowerShell 7.
#>
param([switch]$UseCurrentPython)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows is required to build ChessGame.exe.' }
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    if ($UseCurrentPython) {
        $Python = (Get-Command python -ErrorAction Stop).Source
    } else {
        if (-not (Test-Path '.venv-build\Scripts\python.exe')) {
            & py -3.12 -m venv .venv-build
            if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.12 x64 and its Python Launcher first.' }
        }
        $Python = Join-Path $Root '.venv-build\Scripts\python.exe'
    }
    & $Python -c "import sys, struct; assert sys.platform == 'win32' and struct.calcsize('P') == 8, 'Use 64-bit Windows Python'; assert sys.version_info[:2] == (3,12), 'Use Python 3.12'"
    if ($LASTEXITCODE -ne 0) { throw 'Unsupported build Python.' }
    & $Python scripts/release_tools.py check
    if ($LASTEXITCODE -ne 0) { throw 'Release version or asset checks failed.' }
    & $Python -m pip install -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Build dependencies failed to install.' }
    & $Python -m PyInstaller --noconfirm --clean ChessGame.spec
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }

    $Exe = Join-Path $Root 'dist\ChessGame.exe'
    $Report = Join-Path $Root 'dist\smoke-report.json'
    if (-not (Test-Path $Exe)) { throw 'Executable not found.' }
    Remove-Item -LiteralPath $Report -Force -ErrorAction SilentlyContinue
    $Process = Start-Process -FilePath $Exe -ArgumentList @('--smoke-test','--smoke-report',('"{0}"' -f $Report)) -PassThru
    if (-not $Process.WaitForExit(120000)) {
        Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
        throw 'Executable smoke test timed out.'
    }
    if ($Process.ExitCode -ne 0 -or -not (Test-Path $Report)) {
        throw "Executable smoke test failed. Inspect $Report."
    }
    & $Python scripts/release_tools.py pack --target windows-x64 --executable $Exe --smoke-report $Report
    if ($LASTEXITCODE -ne 0) { throw 'Package assembly or integrity verification failed.' }
    Write-Host "Executavel: $Exe"
    Write-Host "Pacote: pasta release (ZIP versionado e SHA-256)"
} finally {
    Pop-Location
}
