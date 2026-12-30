<#
.SYNOPSIS
    Builds the frozen Phonon-2 worker (torch + fermion) with PyInstaller and smoke-tests it.

.DESCRIPTION
    Verifies the pinned toolchain versions in the worker venv, runs PyInstaller on
    backend/ground-control-phonon-worker.spec (one-folder), copies the result to
    apps/desktop/src-tauri/phonon-worker/ and runs a frozen smoke: hello, load of the bundled
    model dir and a transcription of the speech fixture, which must score WER <= 10%.
    Prints the bundle size before and after trimming. Never touches the main .venv.

.PARAMETER PythonExe
    Interpreter of the worker venv (needs torch, fermion-research, PyInstaller and the backend).

.PARAMETER Clean
    Remove the worker's PyInstaller build/dist folders and the copy target before building.

.PARAMETER OutputDir
    Folder that receives the frozen worker (default: apps/desktop/src-tauri/phonon-worker).

.PARAMETER ModelDir
    Phonon-2 model folder used by the smoke test (default: backend/_bundled_models/phonon-2).

.PARAMETER FixtureWav
    16 kHz mono speech fixture; a .txt file with the reference text must sit next to it.

.PARAMETER MaxWer
    Maximum word error rate accepted by the smoke test.

.EXAMPLE
    .\scripts\build-phonon-worker.ps1 -Clean
#>

[CmdletBinding()]
param(
    [string]$PythonExe = '',
    [switch]$Clean,
    [string]$OutputDir = '',
    [string]$ModelDir = '',
    [string]$FixtureWav = '',
    [double]$MaxWer = 0.10
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Pinned toolchain; the build refuses to run against anything else.
$PinnedVersions = [ordered]@{
    'fermion-research' = '0.3.36'
    'torch'            = '2.14.1+cpu'
    'numpy'            = '2.5.2'
    'transformers'     = '5.20.2'
    'pyinstaller'      = '6.21.0'
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot 'backend'
$SpecFile = 'ground-control-phonon-worker.spec'
$WorkerName = 'ground-control-phonon-worker'
if (-not $PythonExe) { $PythonExe = Join-Path $RepoRoot '.venv-phonon\Scripts\python.exe' }
if (-not $OutputDir) { $OutputDir = Join-Path $RepoRoot 'apps\desktop\src-tauri\phonon-worker' }
if (-not $ModelDir) { $ModelDir = Join-Path $BackendDir '_bundled_models\phonon-2' }
if (-not $FixtureWav) { $FixtureWav = Join-Path $BackendDir 'tests\fixtures\audio\en_dictation_5s.wav' }
$WorkDir = Join-Path $BackendDir "build\$WorkerName"
$DistDir = Join-Path $BackendDir "dist\$WorkerName"
$BuildLog = Join-Path $BackendDir "build\$WorkerName-pyinstaller.log"

function Write-Step([string]$Message) { Write-Host "`n==> $Message" -ForegroundColor Cyan }
function Write-Success([string]$Message) { Write-Host "[OK] $Message" -ForegroundColor Green }

function Get-FolderSizeMb([string]$Path) {
    $sum = (Get-ChildItem -LiteralPath $Path -Recurse -File | Measure-Object -Property Length -Sum).Sum
    return [Math]::Round($sum / 1MB, 1)
}

function Remove-BuildFolder([string]$Path) {
    if (Test-Path -LiteralPath $Path) { Remove-Item -LiteralPath $Path -Recurse -Force }
}

# The frozen smoke client: stdlib + numpy + the worker protocol module only.
$SmokeClient = @'
import json, os, re, subprocess, sys, time, wave
import numpy as np
from groundcontrol_phonon_worker.protocol import encode_audio, read_frame, write_frame

exe, model_dir, wav_path, cache_dir, err_path, max_wer = sys.argv[1:7]
threads = 4


def words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def wer(ref, hyp):
    r, h = words(ref), words(hyp)
    prev = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        cur = [i]
        for j, hw in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rw != hw)))
        prev = cur
    return prev[-1] / len(r)


env = dict(os.environ)
env.update(FERMION_DEVICE="cpu", FERMION_CPU_THREADS=str(threads), FERMION_CACHE_DIR=cache_dir,
           FERMION_P2_PLANE_CACHE="0", HF_HUB_OFFLINE="1", PYTHONIOENCODING="utf-8")
with wave.open(wav_path, "rb") as handle:
    if handle.getframerate() != 16000 or handle.getnchannels() != 1:
        sys.exit("fixture must be 16 kHz mono")
    pcm = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")
audio = pcm.astype(np.float32) / 32768.0
with open(wav_path[:-4] + ".txt", encoding="utf-8") as handle:
    reference = handle.read()

started = time.perf_counter()
with open(err_path, "wb") as err:
    proc = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        write_frame(proc.stdin, {"op": "hello"})
        hello, _ = read_frame(proc.stdout)
        write_frame(proc.stdin, {"op": "load", "model_dir": model_dir, "threads": threads})
        load, _ = read_frame(proc.stdout)
        if not load.get("ok"):
            sys.exit("load failed: %s" % json.dumps(load.get("error")))
        write_frame(proc.stdin, {"op": "transcribe", "request_id": "smoke", "sample_rate": 16000,
                                 "samples": int(audio.size)}, encode_audio(audio))
        reply, _ = read_frame(proc.stdout)
        write_frame(proc.stdin, {"op": "shutdown"})
        read_frame(proc.stdout)
        exit_code = proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
if not reply.get("ok"):
    sys.exit("transcribe failed: %s" % json.dumps(reply.get("error")))
score = wer(reference, str(reply["text"]))
print("hello: worker %s, fermion %s" % (hello.get("worker_version"), hello.get("fermion_version")))
print("smoke: WER %.4f (max %s), exit code %s, %.1f s" % (score, max_wer, exit_code,
                                                          time.perf_counter() - started))
sys.exit(0 if score <= float(max_wer) and exit_code == 0 else 1)
'@

# ---------------------------------------------------------------------------
# 1. Toolchain
# ---------------------------------------------------------------------------

Write-Step 'Verifying the worker toolchain'
if (-not (Test-Path -LiteralPath $PythonExe)) {
    throw "Worker interpreter not found: $PythonExe (run scripts\setup-phonon-dev.ps1 first)"
}
foreach ($path in @($ModelDir, $FixtureWav)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Required path not found: $path" }
}
$probe = 'import importlib.metadata as m, sys; [print(n, m.version(n)) for n in sys.argv[1:]]'
$installed = @{}
foreach ($line in (& $PythonExe -c $probe @($PinnedVersions.Keys))) {
    $name, $version = "$line".Split(' ', 2)
    $installed[$name] = $version
}
if ($LASTEXITCODE -ne 0) { throw "Could not read package versions from $PythonExe" }
foreach ($name in $PinnedVersions.Keys) {
    if ($installed[$name] -ne $PinnedVersions[$name]) {
        throw "$name is $($installed[$name]) but $($PinnedVersions[$name]) is pinned"
    }
}
Write-Success ('Pinned versions match: ' + (($PinnedVersions.GetEnumerator() | ForEach-Object { "$($_.Key)==$($_.Value)" }) -join ', '))

# ---------------------------------------------------------------------------
# 2. PyInstaller
# ---------------------------------------------------------------------------

if ($Clean) {
    Write-Step 'Cleaning previous worker build output'
    foreach ($path in @($WorkDir, $DistDir, $OutputDir)) { Remove-BuildFolder $path }
}

Write-Step 'Running PyInstaller'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $BuildLog) | Out-Null
Push-Location $BackendDir
try {
    # PyInstaller logs to stderr; 'Continue' keeps PowerShell from treating that as a failure.
    $ErrorActionPreference = 'Continue'
    & $PythonExe -m PyInstaller --noconfirm $SpecFile *> $BuildLog
    $pyiExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
} finally {
    Pop-Location
}
if ($pyiExit -ne 0) {
    Get-Content -LiteralPath $BuildLog -Tail 30
    throw "PyInstaller failed with exit code $pyiExit (log: $BuildLog)"
}
$FrozenExe = Join-Path $DistDir "$WorkerName.exe"
if (-not (Test-Path -LiteralPath $FrozenExe)) { throw "PyInstaller did not produce $FrozenExe" }

$trim = Get-Content -LiteralPath (Join-Path $WorkDir 'trim-report.json') -Raw | ConvertFrom-Json
$beforeMb = [Math]::Round($trim.before_bytes / 1MB, 1)
$afterMb = [Math]::Round($trim.after_bytes / 1MB, 1)
$distMb = Get-FolderSizeMb $DistDir
Write-Success "Bundle payload before trim: $beforeMb MB; after trim: $afterMb MB; dist folder: $distMb MB"

# ---------------------------------------------------------------------------
# 3. Copy to the Tauri folder
# ---------------------------------------------------------------------------

Write-Step "Copying the frozen worker to $OutputDir"
Remove-BuildFolder $OutputDir
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
Copy-Item -Path (Join-Path $DistDir '*') -Destination $OutputDir -Recurse -Force
$CopiedExe = Join-Path $OutputDir "$WorkerName.exe"
if (-not (Test-Path -LiteralPath $CopiedExe)) { throw "Copy failed: $CopiedExe is missing" }
Write-Success "Copied ($(Get-FolderSizeMb $OutputDir) MB)"

# ---------------------------------------------------------------------------
# 4. Frozen smoke
# ---------------------------------------------------------------------------

Write-Step 'Running the frozen smoke test'
$smokeDir = Join-Path ([IO.Path]::GetTempPath()) "ground-control-phonon-smoke-$([Guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Force -Path $smokeDir | Out-Null
$smokeScript = Join-Path $smokeDir 'smoke_client.py'
$smokeErr = Join-Path $smokeDir 'worker.err'
Set-Content -LiteralPath $smokeScript -Value $SmokeClient -Encoding UTF8
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = $BackendDir
    $ErrorActionPreference = 'Continue'
    & $PythonExe $smokeScript $CopiedExe $ModelDir $FixtureWav (Join-Path $smokeDir 'cache') $smokeErr $MaxWer
    $smokeExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($smokeExit -ne 0) {
        if (Test-Path -LiteralPath $smokeErr) { Get-Content -LiteralPath $smokeErr -Tail 30 }
        throw "Frozen smoke failed with exit code $smokeExit"
    }
} finally {
    $env:PYTHONPATH = $previousPythonPath
    Remove-BuildFolder $smokeDir
}
Write-Success 'Frozen worker transcribed the fixture within the WER budget'

Write-Host "`nSizes: before trim $beforeMb MB | after trim $afterMb MB | dist $distMb MB" -ForegroundColor Cyan
Write-Host "Frozen worker: $CopiedExe"
