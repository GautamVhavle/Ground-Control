<#
.SYNOPSIS
    Downloads the Kokoro-82M TTS model used by the Ground Control Voice Agent and stages it in
    backend/_bundled_models/kokoro-82m.
.DESCRIPTION
    Fetches the 8-bit quantised ONNX model (model_q8f16.onnx, ~82 MB) from a pinned
    revision of onnx-community/Kokoro-82M-v1.0-ONNX and the voices pack (voices-v1.0.bin,
    ~27 MB) from the kokoro-onnx model-files-v1.0 release. Every file is verified against
    the committed SHA256SUMS; a file that does not match is deleted and the script fails.
    Already staged and verified files are skipped, so the script is idempotent.
.PARAMETER Force
    Re-download every file even when it is already staged and verified.
.EXAMPLE
    .\scripts\fetch-kokoro-model.ps1
#>
[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Target = Join-Path $RepoRoot 'backend\_bundled_models\kokoro-82m'
$SumsFile = Join-Path $Target 'SHA256SUMS'

$HfRevision = '1939ad2a8e416c0acfeecc08a694d14ef25f2231'
$Sources = [ordered]@{
    'model_q8f16.onnx' = "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/$HfRevision/onnx/model_q8f16.onnx"
    'voices-v1.0.bin'  = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin'
}

if (-not (Test-Path $SumsFile)) { throw "Pinned checksums not found: $SumsFile" }

$Expected = @{}
foreach ($line in Get-Content $SumsFile | Where-Object { $_.Trim() }) {
    $parts = $line -split '\s+', 2
    if ($parts.Count -ne 2) { throw "Malformed line in ${SumsFile}: $line" }
    $Expected[$parts[1].TrimStart('*')] = $parts[0].ToUpperInvariant()
}

function Test-StagedFile([string]$Name) {
    $path = Join-Path $Target $Name
    if (-not (Test-Path $path)) { return $false }
    return (Get-FileHash $path -Algorithm SHA256).Hash -eq $Expected[$Name]
}

foreach ($name in $Sources.Keys) {
    if (-not $Expected.ContainsKey($name)) { throw "No pinned checksum for $name in $SumsFile" }
    if (-not $Force -and (Test-StagedFile $name)) {
        Write-Output "Already staged and verified: $name"
        continue
    }

    $destination = Join-Path $Target $name
    $partial = "$destination.partial"
    Write-Output "Downloading $name ..."
    try {
        Invoke-WebRequest -Uri $Sources[$name] -OutFile $partial -UseBasicParsing
    }
    catch {
        Remove-Item $partial -Force -ErrorAction SilentlyContinue
        throw "Download of $name failed: $($_.Exception.Message)"
    }

    $actual = (Get-FileHash $partial -Algorithm SHA256).Hash
    if ($actual -ne $Expected[$name]) {
        Remove-Item $partial -Force
        throw "Checksum mismatch for ${name}: expected $($Expected[$name]), got $actual"
    }
    Move-Item $partial $destination -Force
    Write-Output "Staged and verified: $name"
}

Write-Output "Kokoro-82M model ready: $Target"
