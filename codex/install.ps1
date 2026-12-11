<#
.SYNOPSIS
    Install the OpenAI Codex Yaya desktop pet to ~/.codex/yaya-desktop-pet and merge hooks into ~/.codex/hooks.json.
.PARAMETER PythonPath
    Optional path to a Python executable that has PySide6 installed.
.PARAMETER CopyAssets
    Copy shared animation/sound assets into ~/.codex/yaya-desktop-pet/assets instead of referencing the cloned repository.
.PARAMETER NoStart
    Install files and hooks without launching the desktop pet immediately.
.PARAMETER CreateDesktopShortcut
    Also create a Desktop shortcut to launch Codex Yaya silently.
#>
param(
    [string]$PythonPath = "",
    [switch]$CopyAssets,
    [switch]$NoStart,
    [switch]$CreateDesktopShortcut
)

$ErrorActionPreference = "Stop"
$sourceDir = $PSScriptRoot
$repoRoot = Split-Path -Parent $sourceDir
$assetsSource = Join-Path $repoRoot "assets"
$codexHome = Join-Path $env:USERPROFILE ".codex"
$installDir = Join-Path $codexHome "yaya-desktop-pet"
$scriptsInstallDir = Join-Path $installDir "scripts"
$codexHooksPath = Join-Path $codexHome "hooks.json"

if (-not (Test-Path (Join-Path $assetsSource "pet-manifest.json"))) {
    throw "Cannot locate shared assets at '$assetsSource'. Please run install.ps1 from inside the cloned repository."
}

function Test-PySide6([string]$PyExe) {
    if (-not $PyExe -or -not (Test-Path $PyExe)) { return $false }
    try {
        & $PyExe -c "import PySide6" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Find-PythonWithPySide6 {
    $candidates = @()
    if ($PythonPath) { $candidates += $PythonPath }
    if ($env:YAYA_PYTHON) { $candidates += $env:YAYA_PYTHON }
    $candidates += (Join-Path $repoRoot ".build\venv\Scripts\python.exe")

    $uvPyRoot = Join-Path $env:APPDATA "uv\python"
    if (Test-Path $uvPyRoot) {
        Get-ChildItem $uvPyRoot -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            $p = Join-Path $_.FullName "python.exe"
            if (Test-Path $p) { $candidates += $p }
        }
    }

    foreach ($cmdName in @("python", "python3")) {
        $cmd = Get-Command $cmdName -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source) { $candidates += $cmd.Source }
    }

    foreach ($cand in ($candidates | Select-Object -Unique)) {
        if (Test-PySide6 $cand) {
            return (Resolve-Path $cand).Path
        }
    }
    return $null
}

$pyExe = Find-PythonWithPySide6
if (-not $pyExe) {
    throw "No Python interpreter with PySide6 found. Please install PySide6 (`pip install PySide6`) and re-run, or pass -PythonPath <path-to-python.exe>."
}

$pyDir = Split-Path -Parent $pyExe
$pywCandidate = Join-Path $pyDir "pythonw.exe"
$runnerExe = if (Test-Path $pywCandidate) { $pywCandidate } else { $pyExe }

Write-Host "[Codex Pet] Using Python: $pyExe"

New-Item -ItemType Directory -Force -Path $scriptsInstallDir | Out-Null
Copy-Item (Join-Path $sourceDir "scripts\*") $scriptsInstallDir -Force

$resolvedAssetsDir = (Resolve-Path $assetsSource).Path
if ($CopyAssets) {
    $targetAssets = Join-Path $installDir "assets"
    Write-Host "[Codex Pet] Copying assets to $targetAssets ..."
    Copy-Item $assetsSource $targetAssets -Recurse -Force
    $resolvedAssetsDir = (Resolve-Path $targetAssets).Path
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

# Write pet_config.json
$petConfig = @{
    assetsDir = $resolvedAssetsDir
    python    = $pyExe
} | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText((Join-Path $installDir "pet_config.json"), $petConfig + "`n", $utf8NoBom)

# Generate silent VBS launcher for double-click startup (works great for Codex Desktop & CLI)
$daemonScript = Join-Path $scriptsInstallDir "pet_daemon.py"
$vbsPath = Join-Path $installDir "启动Codex娅娅.vbs"
$vbsContent = "Set sh = CreateObject(`"WScript.Shell`")`r`nsh.Run `"`"`"$runnerExe`"`" `"`"$daemonScript`"`"`", 0, False`r`n"
[System.IO.File]::WriteAllText($vbsPath, $vbsContent, [System.Text.Encoding]::Unicode)

if ($CreateDesktopShortcut) {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $lnkPath = Join-Path $desktop "启动Codex娅娅.lnk"
    $wsh = New-Object -ComObject WScript.Shell
    $shortcut = $wsh.CreateShortcut($lnkPath)
    $shortcut.TargetPath = "wscript.exe"
    $shortcut.Arguments = "`"$vbsPath`""
    $shortcut.WorkingDirectory = $installDir
    $shortcut.Save()
    Write-Host "[Codex Pet] Created desktop shortcut: $lnkPath"
}

# Safely merge Codex hooks into ~/.codex/hooks.json without losing existing user hooks
$hookScript = Join-Path $scriptsInstallDir "pet_hook.py"
$mergePy = @'
import json
import sys
from pathlib import Path

hooks_path = Path(sys.argv[1])
py_exe = sys.argv[2]
hook_script = sys.argv[3]

def fmt_arg(p: str) -> str:
    return f'"{p}"' if " " in p else p

cmd_prefix = f"{fmt_arg(py_exe)} {fmt_arg(hook_script)}"

data = {}
if hooks_path.is_file():
    try:
        raw = json.loads(hooks_path.read_text(encoding="utf-8-sig"))
        if isinstance(raw, dict):
            data = raw
    except Exception:
        backup = hooks_path.with_suffix(".json.bak")
        backup.write_bytes(hooks_path.read_bytes())
        data = {}

hooks = data.get("hooks")
if not isinstance(hooks, dict):
    hooks = {}
    data["hooks"] = hooks

events = [
    ("SessionStart", None),
    ("UserPromptSubmit", None),
    ("PreToolUse", ".*"),
    ("PostToolUse", ".*"),
    ("Stop", None),
]

def is_yaya_entry(entry: object) -> bool:
    if not isinstance(entry, dict):
        return False
    inner = entry.get("hooks")
    if not isinstance(inner, list):
        return False
    for h in inner:
        if isinstance(h, dict):
            cmd = str(h.get("command") or "")
            if "yaya-desktop-pet" in cmd and "pet_hook.py" in cmd:
                return True
    return False

for event_name, matcher in events:
    existing = hooks.get(event_name)
    if not isinstance(existing, list):
        existing = []
    cleaned = [e for e in existing if not is_yaya_entry(e)]
    new_entry = {
        "hooks": [
            {
                "type": "command",
                "command": f"{cmd_prefix} --event {event_name}",
                "timeout": 5,
            }
        ]
    }
    if matcher is not None:
        new_entry = {"matcher": matcher, **new_entry}
    cleaned.append(new_entry)
    hooks[event_name] = cleaned

hooks_path.parent.mkdir(parents=True, exist_ok=True)
hooks_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
'@

& $pyExe -c $mergePy $codexHooksPath $pyExe $hookScript
if ($LASTEXITCODE -ne 0) {
    throw "Failed to merge Codex hooks into $codexHooksPath"
}

Write-Host "[Codex Pet] Installed to: $installDir"
Write-Host "[Codex Pet] Updated hooks: $codexHooksPath"
Write-Host "[Codex Pet] Silent launcher: $vbsPath"

if (-not $NoStart) {
    & $pyExe $hookScript --event SessionStart --ensure | Out-Null
    Write-Host "[Codex Pet] Yaya desktop pet started!"
}
