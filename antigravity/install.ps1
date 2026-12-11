<#
.SYNOPSIS
    Install the Antigravity (反重力) Yaya desktop pet plugin to ~/.gemini/config/plugins/yaya-desktop-pet.
.PARAMETER PythonPath
    Optional path to a Python executable that has PySide6 installed.
.PARAMETER CopyAssets
    Copy shared animation/sound assets into the plugin directory instead of referencing the cloned repository.
.PARAMETER NoStart
    Install files and hooks without launching the desktop pet immediately.
#>
param(
    [string]$PythonPath = "",
    [switch]$CopyAssets,
    [switch]$NoStart
)

$ErrorActionPreference = "Stop"
$sourceDir = $PSScriptRoot
$repoRoot = Split-Path -Parent $sourceDir
$assetsSource = Join-Path $repoRoot "assets"
$installDir = Join-Path $env:USERPROFILE ".gemini\config\plugins\yaya-desktop-pet"
$scriptsInstallDir = Join-Path $installDir "scripts"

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

function Format-CommandArg([string]$PathValue) {
    if ($PathValue -match '\s') { return '"' + $PathValue + '"' }
    return $PathValue
}

$pyExe = Find-PythonWithPySide6
if (-not $pyExe) {
    throw "No Python interpreter with PySide6 found. Please install PySide6 (`pip install PySide6`) and re-run, or pass -PythonPath <path-to-python.exe>."
}

Write-Host "[Antigravity Pet] Using Python: $pyExe"

New-Item -ItemType Directory -Force -Path $scriptsInstallDir | Out-Null
Copy-Item (Join-Path $sourceDir "plugin.json") (Join-Path $installDir "plugin.json") -Force
Copy-Item (Join-Path $sourceDir "scripts\*") $scriptsInstallDir -Force

$resolvedAssetsDir = (Resolve-Path $assetsSource).Path
if ($CopyAssets) {
    $targetAssets = Join-Path $installDir "assets"
    Write-Host "[Antigravity Pet] Copying assets to $targetAssets ..."
    Copy-Item $assetsSource $targetAssets -Recurse -Force
    $resolvedAssetsDir = (Resolve-Path $targetAssets).Path
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

# Write pet_config.json so daemon/helper/start/stop find assets & Python cleanly
$petConfig = @{
    assetsDir = $resolvedAssetsDir
    python    = $pyExe
} | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText((Join-Path $installDir "pet_config.json"), $petConfig + "`n", $utf8NoBom)

# Render hooks.json from hooks.template.json
$hookScript = Join-Path $scriptsInstallDir "pet_hook.py"
$pyArg = (Format-CommandArg $pyExe).Replace("\", "\\").Replace('"', '\"')
$hookArg = (Format-CommandArg $hookScript).Replace("\", "\\").Replace('"', '\"')

$template = Get-Content (Join-Path $sourceDir "hooks.template.json") -Raw -Encoding UTF8
$renderedHooks = $template.Replace("{{PYTHON}}", $pyArg).Replace("{{HOOK_SCRIPT}}", $hookArg)
[System.IO.File]::WriteAllText((Join-Path $installDir "hooks.json"), $renderedHooks, $utf8NoBom)

Write-Host "[Antigravity Pet] Installed to: $installDir"
Write-Host "[Antigravity Pet] Restart Antigravity (or start a new session) for lifecycle hooks to take effect."

if (-not $NoStart) {
    & $pyExe $hookScript --event SessionStart --ensure | Out-Null
    Write-Host "[Antigravity Pet] Yaya desktop pet started!"
}
