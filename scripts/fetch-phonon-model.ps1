<#
.SYNOPSIS
    Downloads Phonon-2 through fermion and stages it in backend/_bundled_models/phonon-2.
.DESCRIPTION
    Runs `fermion transcribe phonon-2 --download-only` (fermion verifies its pinned
    sha256) with FERMION_CACHE_DIR=<repo>\cache\fermion-download, copies the unpacked
    model directory and writes SHA256SUMS. Skips when existing files match the sums.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvScripts = Join-Path $RepoRoot '.venv-phonon\Scripts'
$Fermion = Join-Path $VenvScripts 'fermion.exe'
$CacheDir = Join-Path $RepoRoot 'cache\fermion-download'
$Target = Join-Path $RepoRoot 'backend\_bundled_models\phonon-2'
$SumsFile = Join-Path $Target 'SHA256SUMS'
$ModelFiles = @('config.json', 'packed_manifest.json', 'model.fermion')

function Test-StagedModel {
    if (-not (Test-Path $SumsFile)) { return $false }
    $lines = Get-Content $SumsFile | Where-Object { $_.Trim() }
    if (-not $lines) { return $false }
    $names = @()
    foreach ($line in $lines) {
        $parts = $line -split '\s+', 2
        if ($parts.Count -ne 2) { return $false }
        $path = Join-Path $Target $parts[1].TrimStart('*')
        if (-not (Test-Path $path)) { return $false }
        if ((Get-FileHash $path -Algorithm SHA256).Hash -ne $parts[0].ToUpperInvariant()) { return $false }
        $names += $parts[1].TrimStart('*')
    }
    foreach ($required in $ModelFiles) { if ($names -notcontains $required) { return $false } }
    return $true
}

if (Test-StagedModel) {
    Write-Output "Phonon-2 model already staged and verified: $Target"
    return
}

if (-not (Test-Path $Fermion)) { throw 'fermion not found. Run scripts\setup-phonon-dev.ps1 first.' }

New-Item -ItemType Directory -Force $CacheDir | Out-Null
$savedCache = $env:FERMION_CACHE_DIR
$savedOffline = $env:HF_HUB_OFFLINE
$env:FERMION_CACHE_DIR = $CacheDir
# A leftover HF_HUB_OFFLINE=1 in the caller's shell would block the download.
$env:HF_HUB_OFFLINE = '0'
try {
    # fermion requires an AUDIO positional even with --download-only; the file is never read.
    & $Fermion transcribe phonon-2 download-only.wav --download-only
    if ($LASTEXITCODE -ne 0) { throw "fermion download failed with exit code $LASTEXITCODE" }
}
finally {
    $env:FERMION_CACHE_DIR = $savedCache
    $env:HF_HUB_OFFLINE = $savedOffline
}

$weights = Get-ChildItem -Path $CacheDir -Recurse -Filter 'model.fermion' -File |
    Where-Object { $_.Directory.Name -like 'model_phonon2_*' } |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $weights) { throw "Unpacked Phonon-2 model not found under $CacheDir" }
$Source = $weights.DirectoryName

New-Item -ItemType Directory -Force $Target | Out-Null
foreach ($name in $ModelFiles) {
    $src = Join-Path $Source $name
    if (-not (Test-Path $src)) { throw "Missing $name in $Source" }
    Copy-Item $src (Join-Path $Target $name) -Force
}

$sums = foreach ($name in $ModelFiles) {
    '{0}  {1}' -f (Get-FileHash (Join-Path $Target $name) -Algorithm SHA256).Hash.ToLowerInvariant(), $name
}
# ASCII + LF so the file is byte-stable across PowerShell versions.
[System.IO.File]::WriteAllText($SumsFile, (($sums -join "`n") + "`n"), [System.Text.Encoding]::ASCII)

Write-Output "Staged Phonon-2 model: $Target"
