<#
.SYNOPSIS
    Builds a portable Ground Control zip distribution (no installer required).

.DESCRIPTION
    Assembles a self-contained portable package from the PyInstaller one-folder
    output (the sidecar) and the Tauri standalone executable.  The result is a
    single zip file that users can extract and run without administrator rights.

    Build order:
      1. Build Python sidecar (or reuse existing via -SkipSidecar)
      2. Build Tauri shell in release mode (or reuse via -SkipTauri)
      3. Assemble portable directory structure
      4. Compress to zip with a versioned filename

.PARAMETER PythonExe
    Path to the Python 3.12 interpreter. Defaults to 'python' on PATH.

.PARAMETER OutputDir
    Directory where the final zip file is written.
    Defaults to <project-root>/dist/.

.PARAMETER Clean
    Remove previous build artifacts before building.

.PARAMETER SkipSidecar
    Skip sidecar build; use the binary already in src-tauri/binaries/.

.PARAMETER SkipTauri
    Skip `pnpm tauri build`; use the Tauri exe already in the release target.

.EXAMPLE
    .\scripts\build-portable.ps1
    .\scripts\build-portable.ps1 -OutputDir "D:\releases" -Clean
#>

[CmdletBinding()]
param(
    [string]$PythonExe  = "python",
    [string]$OutputDir  = "",
    [switch]$Clean,
    [switch]$SkipSidecar,
    [switch]$SkipTauri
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

$ScriptDir        = $PSScriptRoot
$ProjectRoot      = Split-Path -Parent $ScriptDir
$BackendDir       = Join-Path $ProjectRoot "backend"
$DesktopDir       = Join-Path $ProjectRoot "apps\desktop"
$TauriDir         = Join-Path $DesktopDir "src-tauri"
$BinariesDir      = Join-Path $TauriDir "binaries"
$TauriReleaseDir  = Join-Path $TauriDir "target\release"
$SidecarDistDir   = Join-Path $BackendDir "dist\ground-control-backend"

if (-not $OutputDir) {
    $OutputDir = Join-Path $ProjectRoot "dist"
}

# Read the application version from tauri.conf.json so the zip filename is versioned.
$TauriConf = Join-Path $TauriDir "tauri.conf.json"
$AppVersion = "0.0.0"
if (Test-Path $TauriConf) {
    try {
        $conf = Get-Content $TauriConf -Raw | ConvertFrom-Json
        if ($conf.version) {
            $AppVersion = $conf.version
        } elseif ($conf.package.version) {
            $AppVersion = $conf.package.version
        }
    } catch {
        Write-Host "  Warning: could not read version from tauri.conf.json - using 0.0.0" -ForegroundColor Yellow
    }
}

$PortableBaseName = "Ground Control-$AppVersion-portable-x64"
$PortableStagingDir = Join-Path $OutputDir "$PortableBaseName"
$PortableZip        = Join-Path $OutputDir "$PortableBaseName.zip"

# ---------------------------------------------------------------------------
# Prerequisite checks
# ---------------------------------------------------------------------------

Write-Step "Checking prerequisites"

Assert-Command "cargo"
Assert-Command "pnpm"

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

# ---------------------------------------------------------------------------
# Optional clean
# ---------------------------------------------------------------------------

if ($Clean) {
    Write-Step "Cleaning previous portable artifacts"
    foreach ($path in @($PortableStagingDir, $PortableZip)) {
        if (Test-Path $path) {
            Remove-Item -Recurse -Force $path
            Write-Success "Removed $path"
        }
    }
}

# ---------------------------------------------------------------------------
# Step 1: Build sidecar
# ---------------------------------------------------------------------------

if (-not $SkipSidecar) {
    Write-Step "Building Python sidecar"
    $sidecarScript = Join-Path $ScriptDir "build-sidecar.ps1"
    $sidecarArgs = @("-PythonExe", $PythonExe)
    if ($Clean) { $sidecarArgs += "-Clean" }

    & $sidecarScript @sidecarArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Sidecar build failed"
        exit $LASTEXITCODE
    }
    Write-Success "Sidecar built"
} else {
    Write-Step "Skipping sidecar build (-SkipSidecar)"
}

# ---------------------------------------------------------------------------
# Step 2: Build Tauri shell
# ---------------------------------------------------------------------------

if (-not $SkipTauri) {
    Write-Step "Installing frontend dependencies"
    Push-Location $DesktopDir
    try {
        & pnpm install --frozen-lockfile
        if ($LASTEXITCODE -ne 0) { Write-Fail "pnpm install failed"; exit $LASTEXITCODE }
    } finally { Pop-Location }

    Write-Step "Building Tauri shell"
    Push-Location $DesktopDir
    try {
        & pnpm tauri build
        if ($LASTEXITCODE -ne 0) {
            Write-Fail "tauri build failed"
            exit $LASTEXITCODE
        }
    } finally { Pop-Location }
    Write-Success "Tauri shell built"
} else {
    Write-Step "Skipping Tauri build (-SkipTauri)"
}

# ---------------------------------------------------------------------------
# Step 3: Locate Tauri standalone exe
# ---------------------------------------------------------------------------

Write-Step "Locating Tauri application executable"

# Tauri emits `groundcontrol.exe` (or the bundle name) directly in target/release/.
$TauriExe = Get-ChildItem -Path $TauriReleaseDir -Filter "*.exe" -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -notmatch "build|deps|ground-control-backend" } |
    Select-Object -First 1

if (-not $TauriExe) {
    Write-Fail "Tauri executable not found in $TauriReleaseDir"
    exit 1
}
Write-Success "Tauri exe: $($TauriExe.FullName)"

# ---------------------------------------------------------------------------
# Step 4: Assemble portable directory
# ---------------------------------------------------------------------------

Write-Step "Assembling portable distribution"

New-Item -ItemType Directory -Path $PortableStagingDir -Force | Out-Null

# Copy Tauri shell exe.
Copy-Item -Path $TauriExe.FullName -Destination $PortableStagingDir -Force

# Copy the entire sidecar one-folder bundle.
$SidecarDest = Join-Path $PortableStagingDir "ground-control-backend"
if (Test-Path $SidecarDistDir) {
    Copy-Item -Recurse -Path $SidecarDistDir -Destination $SidecarDest -Force
    Write-Success "Sidecar bundle copied"
} else {
    Write-Fail "Sidecar dist directory not found: $SidecarDistDir"
    exit 1
}

# Write a minimal README for portable users.
$ReadmePath = Join-Path $PortableStagingDir "README.txt"
Set-Content -Path $ReadmePath -Encoding UTF8 -Value @"
Ground Control $AppVersion - Portable Edition
==========================================

Extract this folder anywhere and run Ground Control.exe.
No installation or administrator rights required.

Data is stored in %APPDATA%\Ground Control\ (roaming) and
%LOCALAPPDATA%\Ground Control\ (local cache and models).

To uninstall: delete this folder and %APPDATA%\Ground Control\.
"@
Write-Success "README written"

$fileCount = (Get-ChildItem -Recurse -File $PortableStagingDir).Count
Write-Success "Staging directory assembled ($fileCount files)"

# ---------------------------------------------------------------------------
# Step 5: Compress to zip
# ---------------------------------------------------------------------------

Write-Step "Creating portable zip"

if (-not (Test-Path $OutputDir)) {
    New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
}

if (Test-Path $PortableZip) {
    Remove-Item -Force $PortableZip
}

Compress-Archive -Path "$PortableStagingDir\*" -DestinationPath $PortableZip -CompressionLevel Optimal
Write-Success "Compressed -> $PortableZip"

# Generate SHA-256 checksum alongside the zip.
$ChecksumFile = "$PortableZip.sha256"
$hash = (Get-FileHash -Path $PortableZip -Algorithm SHA256).Hash.ToLower()
"$hash  $PortableBaseName.zip" | Set-Content -Path $ChecksumFile -Encoding ASCII
Write-Success "Checksum   -> $ChecksumFile"

# Clean up staging directory (zip is the deliverable).
Remove-Item -Recurse -Force $PortableStagingDir

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

$zipSizeMb = [Math]::Round((Get-Item $PortableZip).Length / 1MB, 1)
Write-Host "`nPortable zip : $PortableZip ($zipSizeMb MB)" -ForegroundColor White
Write-Host "SHA-256      : $hash" -ForegroundColor White
Write-Host "`nPortable build complete." -ForegroundColor Green
