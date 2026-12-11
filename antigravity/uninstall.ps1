<#
.SYNOPSIS
    Uninstall the Antigravity (反重力) Yaya desktop pet plugin from ~/.gemini/config/plugins/yaya-desktop-pet.
#>
$ErrorActionPreference = "Stop"
$installDir = Join-Path $env:USERPROFILE ".gemini\config\plugins\yaya-desktop-pet"
$stopScript = Join-Path $installDir "scripts\stop_pet.ps1"

if (Test-Path $stopScript) {
    try {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $stopScript | Out-Null
    } catch {}
}

if (Test-Path $installDir) {
    Remove-Item -Path $installDir -Recurse -Force
    Write-Host "[Antigravity Pet] Removed $installDir"
} else {
    Write-Host "[Antigravity Pet] Nothing to remove ($installDir does not exist)."
}
