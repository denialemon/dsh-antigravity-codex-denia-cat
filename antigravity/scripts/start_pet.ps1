param(
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$scriptsDir = $PSScriptRoot
$pluginDir = Split-Path -Parent $scriptsDir
$repoRoot = Split-Path -Parent $pluginDir
$hook = Join-Path $scriptsDir "pet_hook.py"

function Resolve-PetPython {
    if ($Python -and (Test-Path $Python)) { return (Resolve-Path $Python).Path }
    if ($env:YAYA_PYTHON -and (Test-Path $env:YAYA_PYTHON)) { return (Resolve-Path $env:YAYA_PYTHON).Path }
    $cfgPath = Join-Path $pluginDir "pet_config.json"
    if (Test-Path $cfgPath) {
        try {
            $cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($cfg.python -and (Test-Path $cfg.python)) { return (Resolve-Path $cfg.python).Path }
        } catch {}
    }
    $venvPy = Join-Path $repoRoot ".build\venv\Scripts\python.exe"
    if (Test-Path $venvPy) { return (Resolve-Path $venvPy).Path }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "Python not found. Install Python 3.10+ with PySide6 or pass -Python <path>."
}

$py = Resolve-PetPython
& $py $hook --event SessionStart --ensure | Out-Null
Write-Output "Antigravity Yaya desktop pet started."
