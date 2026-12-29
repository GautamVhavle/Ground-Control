<#
.SYNOPSIS
    Builds the full Ground Control Windows installer (MSI, per-machine).

.DESCRIPTION
    Runs the full production build pipeline:
      1. Validates prerequisites (Rust, Node, pnpm, Python, PyInstaller, Tauri CLI)
      2. Builds the Python sidecar via build-sidecar.ps1 (includes the Phonon-2 model)
      3. Builds the frozen Phonon worker via build-phonon-worker.ps1
      4. Builds the frozen Voice Agent TTS worker via build-voice-worker.ps1
      5. Runs `pnpm tauri build` to produce the installer
    Output bundles land in apps/desktop/src-tauri/target/release/bundle/msi/.

.PARAMETER PythonExe
    Path to the Python 3.12 interpreter. Defaults to 'python' on PATH.

.PARAMETER Clean
    When set, passes -Clean to build-sidecar.ps1 and removes the Tauri
    release target directory before building.

.PARAMETER SkipSidecar
    Skip the sidecar build step. Use when the binary in src-tauri/binaries/
    is already up-to-date and you only want to rebuild the Tauri shell.

.PARAMETER SkipModels
    Deprecated no-op passed to build-sidecar.ps1. Models are no longer bundled
    with the installer; the app downloads the selected model on demand.

.PARAMETER SkipPhononWorker
    Skip the Phonon worker build. Use when src-tauri/phonon-worker/ is already
    up-to-date (built by build-phonon-worker.ps1 from the current sources).

.PARAMETER SkipVoiceWorker
    Skip the Voice Agent TTS worker build. Use when src-tauri/voice-worker/ is already
    up-to-date (built by build-voice-worker.ps1 from the current sources).

.PARAMETER SkipFrontendInstall
    Skip `pnpm install`. Use when frontend dependencies haven't changed.
    Saves 30-60 seconds.

.PARAMETER NoUpx
    Disable UPX compression in PyInstaller. Saves 2-4 min on dev builds.

.PARAMETER BundleTarget
    Tauri bundle target: 'msi' (default) or 'all' (the targets in tauri.conf.json,
    which is MSI only). The MSI installs per-machine and requires UAC/admin approval.

.EXAMPLE
    .\scripts\build-installer.ps1 -PythonExe .venv\Scripts\python.exe          # Full prod build
    .\scripts\build-installer.ps1 -SkipModels -NoUpx                           # Fast dev build
    .\scripts\build-installer.ps1 -SkipSidecar -SkipPhononWorker               # Tauri-only rebuild
    .\scripts\build-installer.ps1 -SkipSidecar -SkipPhononWorker -SkipFrontendInstall  # Fastest possible
#>

[CmdletBinding()]
param(
    [string]$PythonExe = "python",
    [switch]$Clean,
    [switch]$SkipSidecar,
    [switch]$SkipModels,
    [switch]$SkipPhononWorker,
    [switch]$SkipVoiceWorker,
    [switch]$SkipFrontendInstall,
    [switch]$NoUpx,
    [ValidateSet("msi", "all")]
    [string]$BundleTarget = "msi"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

function Write-Step([string]$Message) {
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Write-Success([string]$Message) {
    Write-Host "[OK] $Message" -ForegroundColor Green
}

function Write-Fail([string]$Message) {
    Write-Host "[FAIL] $Message" -ForegroundColor Red
}

function Assert-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Write-Fail "Required command not found: $Name"
        exit 1
    }
}

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

$ScriptDir   = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $ScriptDir
$DesktopDir  = Join-Path $ProjectRoot "apps\desktop"
$BundleDir   = Join-Path $DesktopDir "src-tauri\target\release\bundle"

# Resolve PythonExe to an absolute path so it remains valid when child
# scripts change their working directory via Push-Location.
if (-not [System.IO.Path]::IsPathRooted($PythonExe)) {
    $PythonExe = (Resolve-Path $PythonExe).Path
}

# ---------------------------------------------------------------------------
# Prerequisite checks
# ---------------------------------------------------------------------------

Write-Step "Checking prerequisites"

Assert-Command "cargo"
$cargoVersion = & cargo --version 2>&1
Write-Success "Rust/Cargo: $cargoVersion"

Assert-Command "node"
$nodeVersion = & node --version 2>&1
Write-Success "Node: $nodeVersion"

Assert-Command "pnpm"
$pnpmVersion = & pnpm --version 2>&1
Write-Success "pnpm: $pnpmVersion"

$pythonVersion = & $PythonExe --version 2>&1
if ($pythonVersion -notmatch "Python 3\.12") {
    Write-Fail "Python 3.12 is required. Found: $pythonVersion"
    exit 1
}
Write-Success "Python: $pythonVersion"

if (-not $SkipSidecar) {
    $pyinstallerCheck = & $PythonExe -c "import PyInstaller; print(PyInstaller.__version__)" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "PyInstaller is not installed. Run: pip install pyinstaller"
        exit 1
    }
    Write-Success "PyInstaller: $pyinstallerCheck"
}

# Tauri CLI is expected as a local npm package managed by pnpm inside apps/desktop.
$tauriCliCheck = & pnpm --dir $DesktopDir tauri --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Fail "Tauri CLI not found via pnpm. Run: pnpm install in apps/desktop"
    exit 1
}
Write-Success "Tauri CLI: $tauriCliCheck"

# ---------------------------------------------------------------------------
# Optional clean
# ---------------------------------------------------------------------------

if ($Clean) {
    Write-Step "Cleaning Tauri release target"
    $releaseTarget = Join-Path $DesktopDir "src-tauri\target\release"
    if (Test-Path $releaseTarget) {
        Remove-Item -Recurse -Force $releaseTarget
        Write-Success "Removed $releaseTarget"
    }
}

# ---------------------------------------------------------------------------
# Step 1: Build Python sidecar
# ---------------------------------------------------------------------------

if (-not $SkipSidecar) {
    Write-Step "Building Python sidecar"
    $sidecarScript = Join-Path $ScriptDir "build-sidecar.ps1"

    $sidecarArgs = @{ PythonExe = $PythonExe }
    if ($Clean)       { $sidecarArgs["Clean"]      = $true }
    if ($SkipModels)  { $sidecarArgs["SkipModels"] = $true }
    if ($NoUpx)       { $sidecarArgs["NoUpx"]      = $true }

    & $sidecarScript @sidecarArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Sidecar build failed (exit code $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
    Write-Success "Sidecar build complete"
} else {
    Write-Step "Skipping sidecar build (-SkipSidecar)"
}

# ---------------------------------------------------------------------------
# Step 2: Build the frozen Phonon worker (uses its own .venv-phonon)
# ---------------------------------------------------------------------------

if (-not $SkipPhononWorker) {
    Write-Step "Building Phonon worker"
    $workerScript = Join-Path $ScriptDir "build-phonon-worker.ps1"

    $workerArgs = @{}
    if ($Clean) { $workerArgs["Clean"] = $true }

    & $workerScript @workerArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Phonon worker build failed (exit code $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
    Write-Success "Phonon worker build complete"
} else {
    Write-Step "Skipping Phonon worker build (-SkipPhononWorker)"
}

$WorkerExe = Join-Path $DesktopDir "src-tauri\phonon-worker\ground-control-phonon-worker.exe"
if (-not (Test-Path $WorkerExe)) {
    Write-Fail "Phonon worker not found: $WorkerExe. Run scripts\build-phonon-worker.ps1"
    exit 1
}

# ---------------------------------------------------------------------------
# Step 2b: Build the frozen Voice Agent TTS worker (kokoro-onnx + espeak-ng, GPL isolated)
# ---------------------------------------------------------------------------

if (-not $SkipVoiceWorker) {
    Write-Step "Building voice worker"
    $voiceScript = Join-Path $ScriptDir "build-voice-worker.ps1"

    $voiceArgs = @{ PythonExe = $PythonExe }
    if ($Clean) { $voiceArgs["Clean"] = $true }

    & $voiceScript @voiceArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Voice worker build failed (exit code $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
    Write-Success "Voice worker build complete"
} else {
    Write-Step "Skipping voice worker build (-SkipVoiceWorker)"
}

$VoiceWorkerExe = Join-Path $DesktopDir "src-tauri\voice-worker\ground-control-voice-worker.exe"
if (-not (Test-Path $VoiceWorkerExe)) {
    Write-Fail "Voice worker not found: $VoiceWorkerExe. Run scripts\build-voice-worker.ps1"
    exit 1
}

# ---------------------------------------------------------------------------
# Step 3: Install frontend dependencies
# ---------------------------------------------------------------------------

if ($SkipFrontendInstall) {
    Write-Step "Skipping frontend install (-SkipFrontendInstall)"
} else {
    Write-Step "Installing frontend dependencies"
    Push-Location $DesktopDir
    try {
        & pnpm install --frozen-lockfile
        if ($LASTEXITCODE -ne 0) {
            Write-Fail "pnpm install failed"
            exit $LASTEXITCODE
        }
        Write-Success "Frontend dependencies installed"
    } finally {
        Pop-Location
    }
}

# ---------------------------------------------------------------------------
# Step 4: Tauri build
# ---------------------------------------------------------------------------

$tauriBundles = if ($BundleTarget -eq "all") { "" } else { $BundleTarget }
Write-Step "Running pnpm tauri build (target: $($BundleTarget.ToUpper()))"
Push-Location $DesktopDir
try {
    if ($tauriBundles) {
        & pnpm tauri build --bundles $tauriBundles
    } else {
        & pnpm tauri build
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "tauri build failed (exit code $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
}

# ---------------------------------------------------------------------------
# Report output artifacts
# ---------------------------------------------------------------------------

Write-Step "Build artifacts"
if (Test-Path $BundleDir) {
    $msiArtifacts = @(Get-ChildItem -Recurse -File $BundleDir -Filter "*.msi")
    if ($msiArtifacts.Count -eq 0) {
        Write-Fail "No MSI installer was produced under $BundleDir"
        exit 1
    }
    foreach ($artifact in $msiArtifacts) {
        $sizeMb = [Math]::Round($artifact.Length / 1MB, 1)
        Write-Host "  $($artifact.FullName) ($sizeMb MB)" -ForegroundColor White
    }
} else {
    Write-Host "  Bundle directory not found: $BundleDir" -ForegroundColor Yellow
}

Write-Host "`nInstaller build complete." -ForegroundColor Green
