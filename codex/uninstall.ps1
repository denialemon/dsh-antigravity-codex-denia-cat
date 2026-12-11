<#
.SYNOPSIS
    Uninstall the OpenAI Codex Yaya desktop pet from ~/.codex/yaya-desktop-pet and clean Yaya entries from ~/.codex/hooks.json.
#>
$ErrorActionPreference = "Stop"
$codexHome = Join-Path $env:USERPROFILE ".codex"
$installDir = Join-Path $codexHome "yaya-desktop-pet"
$stopScript = Join-Path $installDir "scripts\stop_pet.ps1"
$codexHooksPath = Join-Path $codexHome "hooks.json"

if (Test-Path $stopScript) {
    try {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $stopScript | Out-Null
    } catch {}
}

# Remove only yaya-desktop-pet entries from ~/.codex/hooks.json
if (Test-Path $codexHooksPath) {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    $cfgPath = Join-Path $installDir "pet_config.json"
    $pyExe = $null
    if (Test-Path $cfgPath) {
        try {
            $cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($cfg.python -and (Test-Path $cfg.python)) { $pyExe = $cfg.python }
        } catch {}
    }
    if (-not $pyExe -and $pyCmd) { $pyExe = $pyCmd.Source }

    if ($pyExe) {
        $cleanPy = @'
import json
import sys
from pathlib import Path

hooks_path = Path(sys.argv[1])
if not hooks_path.is_file():
    sys.exit(0)
data = json.loads(hooks_path.read_text(encoding="utf-8-sig"))
hooks = data.get("hooks") if isinstance(data, dict) else None
if not isinstance(hooks, dict):
    sys.exit(0)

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

for key in list(hooks.keys()):
    if isinstance(hooks[key], list):
        hooks[key] = [e for e in hooks[key] if not is_yaya_entry(e)]
        if not hooks[key]:
            del hooks[key]

hooks_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
'@
        & $pyExe -c $cleanPy $codexHooksPath
        Write-Host "[Codex Pet] Cleaned Yaya hooks from $codexHooksPath"
    } else {
        Write-Warning "Python not found; please manually remove yaya-desktop-pet entries from $codexHooksPath"
    }
}

if (Test-Path $installDir) {
    Remove-Item -Path $installDir -Recurse -Force
    Write-Host "[Codex Pet] Removed $installDir"
} else {
    Write-Host "[Codex Pet] Nothing to remove ($installDir does not exist)."
}
