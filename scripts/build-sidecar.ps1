<#
.SYNOPSIS
    Builds the Ground Control Python sidecar binary using PyInstaller.

.DESCRIPTION
    Validates prerequisites, runs PyInstaller on the backend spec, and copies
    the resulting binary to the Tauri binaries directory so `tauri build` can
    bundle it into the installer.

.PARAMETER PythonExe
    Path to the Python 3.12 interpreter. Defaults to 'python' on PATH.

.PARAMETER Clean
    When set, removes the PyInstaller build/ and dist/ directories before building.

.PARAMETER SkipModels
    Deprecated no-op. Speech and voice models are no longer bundled with the
    installer; they are downloaded on demand when the user selects them.

.PARAMETER NoUpx
    Disable UPX compression. Faster builds (saves 2-4 min) at the cost of a
    larger binary. Recommended for dev/test builds.

.EXAMPLE
    .\scripts\build-sidecar.ps1                          # Full build
    .\scripts\build-sidecar.ps1 -NoUpx                  # Fast dev build
    .\scripts\build-sidecar.ps1 -PythonExe "C:\Python312\python.exe" -Clean
#>

[CmdletBinding()]
param(
    [string]$PythonExe = "python",
    [switch]$Clean,
    [switch]$SkipModels,
    [switch]$NoUpx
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

$ScriptDir  = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $ScriptDir
$BackendDir  = Join-Path $ProjectRoot "backend"
$SpecFile    = Join-Path $BackendDir "ground-control-backend.spec"
$DistDir     = Join-Path $BackendDir "dist"
$BuildDir    = Join-Path $BackendDir "build"
$BinariesDir = Join-Path $ProjectRoot "apps\desktop\src-tauri\binaries"

# Tauri requires the sidecar binary to be named after the target triple.
# On a Windows x64 host this is always x86_64-pc-windows-msvc.
$TargetTriple   = "x86_64-pc-windows-msvc"
$SidecarExeName = "ground-control-backend-$TargetTriple.exe"
$SidecarDest    = Join-Path $BinariesDir $SidecarExeName

# ---------------------------------------------------------------------------
# Prerequisite checks
# ---------------------------------------------------------------------------

Write-Step "Checking prerequisites"

Assert-Command $PythonExe

$pythonVersion = & $PythonExe --version 2>&1
if ($pythonVersion -notmatch "Python 3\.12") {
    Write-Fail "Python 3.12 is required. Found: $pythonVersion"
    exit 1
}
Write-Success "Python: $pythonVersion"

$pyinstallerCheck = & $PythonExe -c "import PyInstaller; print(PyInstaller.__version__)" 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Fail "PyInstaller is not installed. Run: pip install pyinstaller"
    exit 1
}
Write-Success "PyInstaller: $pyinstallerCheck"

if (-not (Test-Path $SpecFile)) {
    Write-Fail "Spec file not found: $SpecFile"
    exit 1
}
Write-Success "Spec file: $SpecFile"

if (-not (Test-Path $BinariesDir)) {
    New-Item -ItemType Directory -Path $BinariesDir -Force | Out-Null
}

# ---------------------------------------------------------------------------
# Validate all runtime extras are installed (prevents silent missing modules)
# ---------------------------------------------------------------------------

Write-Step "Validating runtime packages for PyInstaller bundling"

$requiredPackages = @(
    @{ Name = "pynput";           Extra = "hotkeys"   },
    @{ Name = "sounddevice";      Extra = "audio"     },
    @{ Name = "numpy";            Extra = "audio"     },
    @{ Name = "faster_whisper";   Extra = "speech"    },
    @{ Name = "ctranslate2";      Extra = "speech"    },
    @{ Name = "onnxruntime";      Extra = "vad"       },
    @{ Name = "psutil";           Extra = "core"      },
    @{ Name = "PIL";              Extra = "agent"     },
    @{ Name = "pypdf";            Extra = "agent"     }
)

$missingPackages = @()
foreach ($pkg in $requiredPackages) {
    $importCheck = & $PythonExe -c "import $($pkg.Name)" 2>&1
    if ($LASTEXITCODE -ne 0) {
        $missingPackages += "$($pkg.Name) (extra: $($pkg.Extra))"
    }
}

if ($missingPackages.Count -gt 0) {
    Write-Fail "Missing packages required for sidecar build:"
    foreach ($m in $missingPackages) {
        Write-Host "  - $m" -ForegroundColor Red
    }
    Write-Host ""
    Write-Host "Install all required extras:" -ForegroundColor Yellow
    Write-Host "  uv pip install -e `".[build]`"" -ForegroundColor White
    Write-Host "  # or: pip install -e `".[build]`"" -ForegroundColor DarkGray
    exit 1
}
Write-Success "All runtime packages available for bundling"

# ---------------------------------------------------------------------------
# Optional clean
# ---------------------------------------------------------------------------

if ($Clean) {
    Write-Step "Cleaning previous build artifacts"
    foreach ($dir in @($BuildDir, $DistDir)) {
        if (Test-Path $dir) {
            Remove-Item -Recurse -Force $dir
            Write-Success "Removed $dir"
        }
    }
}

# ---------------------------------------------------------------------------
# Models are NOT bundled with the installer.
# Every model is downloaded on demand when the user chooses it in the app
# (see backend/groundcontrol/models/_installer.py), which keeps the installer small.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# PyInstaller build
# ---------------------------------------------------------------------------

Write-Step "Running PyInstaller"

$pyiArgs = @("--noconfirm")
if ($NoUpx) {
    Write-Host "  UPX compression disabled (-NoUpx, controlled via spec upx= flag)" -ForegroundColor DarkGray
}
$pyiArgs += $SpecFile

Push-Location $BackendDir
try {
    & $PythonExe -m PyInstaller @pyiArgs

    if ($LASTEXITCODE -ne 0) {
        Write-Fail "PyInstaller exited with code $LASTEXITCODE"
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
}

# ---------------------------------------------------------------------------
# Locate and copy the output binary
# ---------------------------------------------------------------------------

Write-Step "Copying sidecar binary to Tauri binaries directory"

$BuiltExe = Join-Path $DistDir "ground-control-backend\ground-control-backend.exe"
if (-not (Test-Path $BuiltExe)) {
    Write-Fail "Expected binary not found after build: $BuiltExe"
    exit 1
}

Copy-Item -Path $BuiltExe -Destination $SidecarDest -Force
Write-Success "Copied exe -> $SidecarDest"

# Copy the _internal directory (PyInstaller onedir runtime dependencies)
$BuiltInternal = Join-Path $DistDir "ground-control-backend\_internal"
$TauriSrcDir   = Join-Path $ProjectRoot "apps\desktop\src-tauri"
$InternalDest  = Join-Path $TauriSrcDir "_internal"

if (Test-Path $BuiltInternal) {
    if (Test-Path $InternalDest) {
        Remove-Item -Recurse -Force $InternalDest
    }
    Copy-Item -Path $BuiltInternal -Destination $InternalDest -Recurse -Force
    $internalSize = [Math]::Round(((Get-ChildItem $InternalDest -Recurse -File | Measure-Object -Property Length -Sum).Sum / 1MB), 1)
    Write-Success "Copied _internal -> $InternalDest ($internalSize MB)"

    # Only the isolated Phonon worker may ship torch.
    if (Test-Path (Join-Path $InternalDest "torch")) {
        Write-Fail "torch found in the main sidecar _internal; it must stay in the Phonon worker"
        exit 1
    }

    # Only the isolated voice worker may ship the GPL-3.0 phonemizer/espeak-ng stack.
    $gplLeaks = Get-ChildItem -Path $InternalDest -Recurse -Force |
        Where-Object { $_.Name -match '^(kokoro_onnx|phonemizer|espeakng_loader|espeak-ng|libespeak-ng)' }
    if ($gplLeaks) {
        $leakNames = ($gplLeaks | Select-Object -First 3 -ExpandProperty FullName) -join ', '
        Write-Fail "Voice-worker components found in the main sidecar _internal: $leakNames"
        exit 1
    }
} else {
    Write-Fail "_internal directory not found: $BuiltInternal"
    exit 1
}

$sizeMb = [Math]::Round((Get-Item $SidecarDest).Length / 1MB, 1)
Write-Host "`nSidecar binary: $SidecarDest ($sizeMb MB)" -ForegroundColor White
Write-Host "Build complete." -ForegroundColor Green
