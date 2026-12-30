# Windows / PowerShell sibling of activate.sh.

$ErrorActionPreference = 'Stop'

$packageName   = 'ddrs-bulk-usage'
$markerDir     = Join-Path '.workplace' 'activated'
$metaDir       = Join-Path '.workplace' $packageName
$markerFile    = Join-Path $markerDir "$packageName.marker"
$composeRootJson = Join-Path $metaDir 'compose-root.json'

$scriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$packageRoot = (Resolve-Path (Join-Path $scriptDir '..')).Path
$composeDir  = Join-Path $packageRoot 'tools\compose'
$projectRoot = (Get-Location).Path

function Get-InstalledVersion {
    if (-not (Test-Path $composeRootJson)) { return '' }
    try {
        $j = Get-Content -Raw -Path $composeRootJson | ConvertFrom-Json
        return [string]$j.installed_version
    } catch {
        return ''
    }
}

function Get-ComposePackageVersion {
    $pyProject = Join-Path $composeDir 'pyproject.toml'
    $py = @"
import pathlib, re, sys
text = pathlib.Path(r'$pyProject').read_text(encoding='utf-8')
match = re.search(r'(?m)^version\s*=\s*[\x22]([^\x22]+)[\x22]', text)
if not match:
    sys.exit('no version line in pyproject.toml')
print(match.group(1))
"@
    $out = $null
    try {
        $out = python -c $py 2>&1
    } catch {
        # Windows PowerShell promotes the stderr of a native command to a terminating error.
    }
    if ($LASTEXITCODE -ne 0 -or -not $out) {
        Write-Error 'ddrs-bulk-usage activate: cannot read the version from tools/compose/pyproject.toml'
    }
    return ("$out").Trim()
}

New-Item -ItemType Directory -Force -Path $markerDir, $metaDir | Out-Null

$installed = Get-InstalledVersion
$current   = Get-ComposePackageVersion

if ((Test-Path $markerFile) -and $installed -eq $current -and $installed) {
    exit 0
}

python -m pip install -e "${composeDir}"
if ($LASTEXITCODE -ne 0) {
    Write-Error 'ddrs-bulk-usage activate: pip install -e tools/compose failed'
}

$packageRootPosix = $packageRoot -replace '\\', '/'
$composeDirPosix  = $composeDir -replace '\\', '/'

$writeMeta = @"
import json, pathlib
payload = {
    'package_root': r'$packageRootPosix',
    'compose_editable': r'$composeDirPosix',
    'installed_version': '$current',
}
path = pathlib.Path(r'$composeRootJson')
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
"@
python -c $writeMeta

(Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ') |
    Set-Content -Path $markerFile -NoNewline

Write-Host "ddrs-bulk-usage: installed ddrs_compose $current (editable); metadata -> $composeRootJson"
exit 0