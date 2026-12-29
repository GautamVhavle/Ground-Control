<#
.SYNOPSIS
    Builds the frozen Voice Agent TTS worker (Kokoro + espeak-ng) with PyInstaller and smoke-tests it.

.DESCRIPTION
    Runs PyInstaller on backend/ground-control-voice-worker.spec (one-folder), copies the result to
    apps/desktop/src-tauri/voice-worker/, adds the licence texts (licenses/voice-worker plus the
    licence file of every bundled package) and runs a frozen smoke test against the staged Kokoro
    model: hello, load, speak one sentence into the silent null audio sink, shutdown. The worker
    is the only component that may contain kokoro-onnx, phonemizer and espeak-ng (GPL-3.0).

.PARAMETER PythonExe
    Interpreter with the backend, the `voice` extra and PyInstaller (default: .venv\Scripts\python.exe).

.PARAMETER Clean
    Remove the worker's PyInstaller build/dist folders and the copy target before building.

.PARAMETER OutputDir
    Folder that receives the frozen worker (default: apps/desktop/src-tauri/voice-worker).

.PARAMETER ModelDir
    Kokoro model folder used by the smoke test (default: backend/_bundled_models/kokoro-82m).

.EXAMPLE
    .\scripts\build-voice-worker.ps1 -Clean
#>

[CmdletBinding()]
param(
    [string]$PythonExe = '',
    [switch]$Clean,
    [string]$OutputDir = '',
    [string]$ModelDir = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot 'backend'
$SpecFile = 'ground-control-voice-worker.spec'
$WorkerName = 'ground-control-voice-worker'
if (-not $PythonExe) { $PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe' }
if (-not $OutputDir) { $OutputDir = Join-Path $RepoRoot 'apps\desktop\src-tauri\voice-worker' }
if (-not $ModelDir) { $ModelDir = Join-Path $BackendDir '_bundled_models\kokoro-82m' }
$LicenseSource = Join-Path $RepoRoot 'licenses\voice-worker'
$WorkDir = Join-Path $BackendDir "build\$WorkerName"
$DistDir = Join-Path $BackendDir "dist\$WorkerName"
$BuildLog = Join-Path $BackendDir "build\$WorkerName-pyinstaller.log"

# Distributions whose licence file ships next to the worker.
$LicensedPackages = @('kokoro-onnx', 'espeakng-loader', 'phonemizer', 'onnxruntime', 'sounddevice', 'numpy', 'loguru')

function Write-Step([string]$Message) { Write-Host "`n==> $Message" -ForegroundColor Cyan }
function Write-Success([string]$Message) { Write-Host "[OK] $Message" -ForegroundColor Green }

function Get-FolderSizeMb([string]$Path) {
    $sum = (Get-ChildItem -LiteralPath $Path -Recurse -File | Measure-Object -Property Length -Sum).Sum
    return [Math]::Round($sum / 1MB, 1)
}

function Remove-BuildFolder([string]$Path) {
    if (Test-Path -LiteralPath $Path) { Remove-Item -LiteralPath $Path -Recurse -Force }
}

# The frozen smoke client: stdlib + the shared frame codec only.
$SmokeClient = @'
import json, os, subprocess, sys, time
from groundcontrol_ipc import read_frame, write_frame

exe, model_path, voices_path, err_path = sys.argv[1:5]
env = dict(os.environ, PYTHONIOENCODING="utf-8")
events = []
started = time.perf_counter()
with open(err_path, "wb") as err:
    proc = subprocess.Popen([exe, "--null-audio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=err, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        def wait_for(name, limit=120.0):
            deadline = time.perf_counter() + limit
            while time.perf_counter() < deadline:
                header, _ = read_frame(proc.stdout)
                events.append(header.get("event"))
                if header.get("event") == "error":
                    sys.exit("worker error: %s" % json.dumps(header))
                if header.get("event") == name:
                    return header
            sys.exit("timed out waiting for %s" % name)

        write_frame(proc.stdin, {"op": "hello"})
        hello = wait_for("hello")
        write_frame(proc.stdin, {"op": "load", "model_path": model_path, "voices_path": voices_path,
                                 "threads": 0, "graph_opt": "basic"})
        wait_for("ready")
        write_frame(proc.stdin, {"op": "speak", "utterance_id": "smoke", "seq": 0,
                                 "text": "Hello from the frozen voice worker.", "voice": "af_heart",
                                 "speed": 1.0, "lang": "en-us", "final": True})
        wait_for("chunk_synthesized")
        finished = wait_for("utterance_finished")
        write_frame(proc.stdin, {"op": "shutdown"})
        exit_code = proc.wait(timeout=15)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
if finished.get("interrupted"):
    sys.exit("utterance was interrupted")
print("hello: protocol %s, worker %s" % (hello.get("protocol"), hello.get("worker_version")))
print("smoke: events %s, exit code %s, %.1f s" % (",".join(dict.fromkeys(events)), exit_code,
                                                  time.perf_counter() - started))
sys.exit(0 if exit_code == 0 else 1)
'@

# ---------------------------------------------------------------------------
# 1. Toolchain
# ---------------------------------------------------------------------------

Write-Step 'Verifying the voice worker toolchain'
if (-not (Test-Path -LiteralPath $PythonExe)) { throw "Interpreter not found: $PythonExe" }
$ModelFile = Join-Path $ModelDir 'model_q8f16.onnx'
$VoicesFile = Join-Path $ModelDir 'voices-v1.0.bin'
foreach ($path in @($ModelFile, $VoicesFile)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Kokoro model file not found: $path (run scripts\fetch-kokoro-model.ps1)" }
}
& $PythonExe -c 'import kokoro_onnx, espeakng_loader, phonemizer, onnxruntime, sounddevice, PyInstaller' 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw "$PythonExe lacks the voice extra or PyInstaller (uv sync --extra voice)" }
Write-Success 'kokoro-onnx, espeak-ng loader, onnxruntime, sounddevice and PyInstaller are importable'

# ---------------------------------------------------------------------------
# 2. PyInstaller
# ---------------------------------------------------------------------------

if ($Clean) {
    Write-Step 'Cleaning previous voice worker build output'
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
Write-Success ("Frozen worker built ({0} MB)" -f (Get-FolderSizeMb $DistDir))

# ---------------------------------------------------------------------------
# 3. Licences
# ---------------------------------------------------------------------------

Write-Step 'Adding licence texts'
$LicenseDest = Join-Path $DistDir 'licenses'
New-Item -ItemType Directory -Force -Path $LicenseDest | Out-Null
foreach ($file in Get-ChildItem -LiteralPath $LicenseSource -File) {
    Copy-Item -LiteralPath $file.FullName -Destination $DistDir -Force
}
$probe = @'
import importlib.metadata as m, sys
for name in sys.argv[1:]:
    dist = m.distribution(name)
    for f in dist.files or []:
        if "licen" in f.name.lower() or "copying" in f.name.lower():
            if f.parts[0].endswith(".dist-info") and "numpy" not in f.parts[1:-1]:
                print("%s|%s" % (name, dist.locate_file(f)))
'@
$copied = 0
foreach ($line in (& $PythonExe -c $probe @($LicensedPackages))) {
    $name, $path = "$line".Split('|', 2)
    if (-not (Test-Path -LiteralPath $path)) { continue }
    $target = Join-Path $LicenseDest ("{0}-{1}" -f $name, (Split-Path -Leaf $path))
    Copy-Item -LiteralPath $path -Destination $target -Force
    $copied++
}
if ($copied -eq 0) { throw 'No package licence files were found to ship' }
foreach ($required in 'GPL-3.0.txt', 'SOURCE-OFFER.txt', 'NOTICE.txt') {
    if (-not (Test-Path -LiteralPath (Join-Path $DistDir $required))) { throw "Missing licence file: $required" }
}
Write-Success "Licence texts added ($copied package files)"

# ---------------------------------------------------------------------------
# 4. Frozen smoke test
# ---------------------------------------------------------------------------

Write-Step 'Smoke-testing the frozen worker (hello, load, speak, shutdown)'
$ErrLog = Join-Path $BackendDir "build\$WorkerName-smoke.err.log"
Push-Location $BackendDir
try {
    & $PythonExe -c $SmokeClient $FrozenExe $ModelFile $VoicesFile $ErrLog
    $smokeExit = $LASTEXITCODE
} finally {
    Pop-Location
}
if ($smokeExit -ne 0) {
    if (Test-Path -LiteralPath $ErrLog) { Get-Content -LiteralPath $ErrLog -Tail 30 }
    throw "Frozen smoke test failed (exit $smokeExit)"
}
Write-Success 'Frozen smoke test passed'

# ---------------------------------------------------------------------------
# 5. Copy into the Tauri source tree
# ---------------------------------------------------------------------------

Write-Step "Copying the worker to $OutputDir"
Remove-BuildFolder $OutputDir
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $OutputDir) | Out-Null
Copy-Item -LiteralPath $DistDir -Destination $OutputDir -Recurse -Force
Write-Success ("Voice worker staged ({0} MB)" -f (Get-FolderSizeMb $OutputDir))
