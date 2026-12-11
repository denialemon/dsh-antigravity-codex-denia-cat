param(
  [string]$Python = $env:DSH_DENIA_BUILD_PYTHON
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$entry = Join-Path $projectRoot 'runtime\helper.py'
$output = Join-Path $projectRoot 'runtime\bin\win32-x64'
$work = Join-Path $projectRoot '.build\helper'
$venvPython = Join-Path $projectRoot '.build\venv\Scripts\python.exe'

if (-not $Python) {
  $Python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { 'python' }
}

New-Item -ItemType Directory -Force -Path $output, $work | Out-Null

& $Python -c "import PyInstaller, PySide6; print(f'PyInstaller {PyInstaller.__version__}; PySide6 {PySide6.__version__}')"
if ($LASTEXITCODE -ne 0) {
  throw "Selected Python cannot import PyInstaller and PySide6: $Python"
}

$buildPaths = & $Python -c "import json, os, sys; from pathlib import Path; import PySide6, shiboken6; print(json.dumps([str(Path(sys.executable).parent), sys.base_prefix, os.path.join(os.environ['SystemRoot'], 'System32'), os.environ['SystemRoot'], str(Path(PySide6.__file__).parent), str(Path(shiboken6.__file__).parent)]))"
if ($LASTEXITCODE -ne 0) { throw 'Unable to resolve isolated PATH for PyInstaller' }

$origPath = $env:PATH
try {
  $env:PATH = ($buildPaths | ConvertFrom-Json) -join ';'
  & $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --console `
    --name dsh-Denia-cat-helper `
    --distpath $output `
    --workpath $work `
    --specpath $work `
    --paths (Join-Path $projectRoot 'runtime') `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtWebEngineQuick `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQuickWidgets `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.Qt3DRender `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module PySide6.QtMultimediaWidgets `
    --exclude-module PySide6.QtCharts `
    --exclude-module PySide6.QtSql `
    --exclude-module PySide6.QtPdf `
    --exclude-module PySide6.QtDesigner `
    --exclude-module PySide6.QtNetwork `
    --exclude-module PySide6.QtOpenGL `
    --exclude-module PySide6.QtOpenGLWidgets `
    --exclude-module PySide6.QtSvg `
    --exclude-module PySide6.QtTest `
    $entry
  $buildExit = $LASTEXITCODE
} finally {
  $env:PATH = $origPath
}

if ($buildExit -ne 0) {
  throw "PyInstaller failed with exit code $buildExit"
}

$exe = Join-Path $output 'dsh-Denia-cat-helper.exe'
Write-Output "Built: $exe"
