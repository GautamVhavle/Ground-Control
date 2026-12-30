<#
.SYNOPSIS
    Creates or updates the isolated Phonon-2 development venv (.venv-phonon).
.DESCRIPTION
    Python 3.12 venv with CPU-only torch, fermion-research and the backend
    installed editable (--no-deps). Idempotent. Never touches .venv.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvDir = Join-Path $RepoRoot '.venv-phonon'
$Python = Join-Path $VenvDir 'Scripts\python.exe'
$TorchIndex = 'https://download.pytorch.org/whl/cpu'
$FermionSpec = 'fermion-research==0.3.36'

function Resolve-Uv {
    $cmd = Get-Command uv -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $fallback = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (Test-Path $fallback) { return $fallback }
    throw 'uv not found. Install it from https://docs.astral.sh/uv/ and retry.'
}

function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe $($Arguments -join ' ') failed with exit code $LASTEXITCODE" }
}

$uv = Resolve-Uv

if (-not (Test-Path $Python)) {
    Invoke-Checked $uv @('venv', '--python', '3.12', $VenvDir)
}

# CPU torch first so the default PyPI resolver cannot substitute a CUDA wheel.
Invoke-Checked $uv @('pip', 'install', '--python', $Python, '--index-url', $TorchIndex, 'torch')
Invoke-Checked $uv @('pip', 'install', '--python', $Python, '--extra-index-url', $TorchIndex,
    $FermionSpec, 'numpy', 'loguru', 'psutil', 'pytest', 'pytest-asyncio')
# uv rebuilds an editable install on every run, so install only when it is missing.
$editableProbe = "import importlib.metadata as m, json, sys; d = m.distribution('groundcontrol'); sys.exit(0 if json.loads(d.read_text('direct_url.json') or '{}').get('dir_info', {}).get('editable') else 1)"
& $Python -c $editableProbe 2>$null
if ($LASTEXITCODE -ne 0) {
    Invoke-Checked $uv @('pip', 'install', '--python', $Python, '--no-deps', '-e', (Join-Path $RepoRoot 'backend'))
}

$cuda = & $Python -c "import torch; print(torch.version.cuda)"
if ($LASTEXITCODE -ne 0) { throw 'torch import failed in .venv-phonon' }
if ($cuda.Trim() -ne 'None') { throw "Expected CPU-only torch but found CUDA build ($cuda)." }

Write-Output "Phonon dev interpreter: $Python"
