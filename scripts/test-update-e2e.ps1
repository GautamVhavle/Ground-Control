<#
.SYNOPSIS
  Isolated end-to-end test of signed updater internals plus a browser-managed UI smoke path.

.DESCRIPTION
  Builds two isolated MSI installers (0.0.1 and 0.0.2) with the test-only cargo feature
  `update-e2e`, a slim payload and a disposable signing key, serves a mock `latest.json` on
  127.0.0.1:8799, installs 0.0.1, seeds data, then drives the running app through its real
  `check_for_update` / `install_update` commands with the `--update-e2e-*` flags.

  Cases: server down, feed advertising 0.0.1, corrupted download (all must leave 0.0.1 running),
  then a valid 0.0.2 update that must install, relaunch and keep the data.

  Build output, install files, and test data live under temp\update-test. The test app is
  "Ground Control UpdateTest" with data redirected through GROUNDCONTROL_LOCAL_APPDATA_DIR /
  GROUNDCONTROL_ROAMING_APPDATA_DIR. MSI installs are per-machine; run only in a disposable VM from
  an elevated PowerShell after specifying both safety switches. The real Ground Control install and
  its data are only read, before and after, to prove they are untouched. The user's real updater
  key is never used. Nothing is staged, committed or published.

  Results go to temp\update-test\report.md. Exit code 0 only when every assertion passes.

.PARAMETER Manual
  Install 0.0.1, launch the UI with isolated data overrides, and wait for Enter. Settings opens the
  browser-managed GitHub releases page; no mock feed is needed. Reuses the built installers and
  their .sig files (no key or stage needed).
.PARAMETER BuildOnly
  Build a fresh signed 0.0.1/0.0.2 MSI pair with a disposable test key, remove test keys and
  transient test data, print the exact installer and signature paths, and exit without installing.
.PARAMETER Cleanup
  Idempotent: uninstall the test app, stop the server and test processes, delete test keys, data,
  overlays, the staged payload and the served files (built installers are kept).
.PARAMETER Rebuild
  Rebuild both installers even if they exist.
.PARAMETER SkipBuild
  Never build; fail when an installer is missing.
.PARAMETER PreflightOnly
  Run the safety and prerequisite checks and stop.
.PARAMETER DisposableVm
  Confirm this run is in a disposable Windows VM. Required for any MSI install or uninstall.
.PARAMETER AllowMachineInstall
  Explicitly allow the test MSI to make per-machine changes. Requires an elevated PowerShell.

.EXAMPLE
  .\scripts\test-update-e2e.ps1
.EXAMPLE
  .\scripts\test-update-e2e.ps1 -Manual
.EXAMPLE
  .\scripts\test-update-e2e.ps1 -Cleanup
.EXAMPLE
  .\scripts\test-update-e2e.ps1 -BuildOnly
#>
[CmdletBinding()]
param(
  [switch]$Manual,
  [switch]$BuildOnly,
  [switch]$Cleanup,
  [switch]$Rebuild,
  [switch]$SkipBuild,
  [switch]$PreflightOnly,
  [switch]$DisposableVm,
  [switch]$AllowMachineInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Desktop = Join-Path $Repo 'apps\desktop'
$Work = Join-Path $Repo 'temp\update-test'
$Keys = Join-Path $Work 'keys'
$Www = Join-Path $Work 'www'
$DataRoot = Join-Path $Work 'appdata'
$DataRoaming = Join-Path $DataRoot 'roaming'
$DataLocal = Join-Path $DataRoot 'local'
$Stage = Join-Path $Work 'stage'
$Installers = Join-Path $Work 'installers'
$CargoTarget = Join-Path $Work 'target'
$ReportPath = Join-Path $Work 'report.md'
$Python = Join-Path $Repo '.venv\Scripts\python.exe'

$ProductName = 'Ground Control UpdateTest'
$Identifier = 'com.groundcontrol.updatetest'
$VersionOld = '0.0.1'
$VersionNew = '0.0.2'
$FeedPort = 8799
$BackendPort = 8741
$FeedUrl = "http://127.0.0.1:$FeedPort"
$HealthUrl = "http://127.0.0.1:$BackendPort/api/health"
$InstallDir = Join-Path $Work 'install'
$AppExe = Join-Path $InstallDir 'groundcontrol.exe'
$WorkerExe = Join-Path $InstallDir 'phonon-worker\ground-control-phonon-worker.exe'
$Manufacturer = 'Gautam Vhavle'
$UninstallRoots = @(
  'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
  'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
)
$TauriTriple = 'x86_64-pc-windows-msvc'

$Results = New-Object System.Collections.Generic.List[object]
$script:Server = $null
$script:OutCounter = 0
$script:PubKey = ''
$script:KeyPassword = ''
$script:Notes = New-Object System.Collections.Generic.List[string]

if ($ProductName -notlike '*UpdateTest*' -or $Identifier -notlike '*updatetest*') {
  throw 'Refusing to run: product name and identifier must be test values.'
}

function Get-Stamp { [DateTime]::UtcNow.ToString("HH:mm:ss.fff'Z'") }

function Add-Check {
  param([string]$Name, [bool]$Pass, [string]$Evidence = '')
  $r = if ($Pass) { 'PASS' } else { 'FAIL' }
  $Results.Add([pscustomobject]@{ Time = (Get-Stamp); Check = $Name; Result = $r; Evidence = $Evidence })
  Write-Host ('[{0}] {1} {2}' -f $r, $Name, $Evidence)
}

function Add-Note {
  param([string]$Text)
  $script:Notes.Add($Text)
  Write-Host "[INFO] $Text"
}

function Invoke-Native {
  # Runs a native command with output captured to a log; throws on a non-zero exit code.
  param([string]$Exe, [string[]]$Arguments, [string]$LogPath, [string]$Dir = $Work)
  Push-Location $Dir
  try {
    $ErrorActionPreference = 'Continue'
    & $Exe @Arguments *> $LogPath
    if ($LASTEXITCODE -ne 0) { throw "$([IO.Path]::GetFileName($Exe)) failed with exit code $LASTEXITCODE (see $LogPath)." }
  } finally { Pop-Location }
}

function Stop-Tree {
  param([int]$ProcessId)
  & "$env:SystemRoot\System32\taskkill.exe" /F /T /PID $ProcessId 2>&1 | Out-Null
}

function Wait-Until {
  param([scriptblock]$Condition, [int]$TimeoutSec, [int]$PollMs = 250)
  $deadline = (Get-Date).AddSeconds($TimeoutSec)
  while ((Get-Date) -lt $deadline) {
    if (& $Condition) { return $true }
    Start-Sleep -Milliseconds $PollMs
  }
  return [bool](& $Condition)
}

function Test-PortBusy {
  param([int]$Port)
  $client = New-Object Net.Sockets.TcpClient
  try {
    $task = $client.ConnectAsync('127.0.0.1', $Port)
    return ($task.Wait(500) -and $client.Connected)
  } catch { return $false } finally { $client.Dispose() }
}

function Get-AppProcesses {
  # Every Ground Control process by image name, wherever it lives.
  @(Get-Process -Name 'groundcontrol*' -ErrorAction SilentlyContinue)
}

function Get-RealInstallSnapshot {
  # Read-only fingerprint of the real Ground Control install: HKLM registration and data folder entries.
  $lines = New-Object System.Collections.Generic.List[string]
  $roots = @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')
  foreach ($root in $roots) {
    if (-not (Test-Path $root)) { continue }
    foreach ($k in Get-ChildItem $root -ErrorAction SilentlyContinue) {
      $p = Get-ItemProperty $k.PSPath -ErrorAction SilentlyContinue
      $name = if ($p -and $p.PSObject.Properties['DisplayName']) { [string]$p.DisplayName } else { '' }
      if ($name -eq 'Ground Control') {
        $ver = if ($p.PSObject.Properties['DisplayVersion']) { [string]$p.DisplayVersion } else { '' }
        $lines.Add("reg|$($k.Name)|$ver")
      }
    }
  }
  foreach ($dir in @((Join-Path $env:APPDATA 'Ground Control'), (Join-Path $env:LOCALAPPDATA 'Ground Control'))) {
    if (-not (Test-Path -LiteralPath $dir)) { $lines.Add("dir|$dir|absent"); continue }
    foreach ($e in Get-ChildItem -LiteralPath $dir -Force -Recurse -Depth 2 -ErrorAction SilentlyContinue | Sort-Object FullName) {
      $lines.Add("$($e.FullName)|$($e.LastWriteTimeUtc.Ticks)")
    }
  }
  return ($lines -join "`n")
}

function Assert-Preflight {
  foreach ($tool in @($Python, (Join-Path $Desktop 'package.json'))) {
    if (-not (Test-Path -LiteralPath $tool)) { throw "Missing prerequisite: $tool" }
  }
  if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) { throw 'pnpm is not on PATH.' }
  if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) { throw 'cargo is not on PATH.' }
  if (-not (Test-Path (Join-Path $Desktop 'dist\index.html')) -and -not $Rebuild -and -not $BuildOnly) { throw 'apps\desktop\dist is missing; run `pnpm build` in apps\desktop first or use -Rebuild.' }
  $running = @(Get-AppProcesses)
  if ($running.Count -gt 0) { throw ('Close Ground Control first; running: {0}' -f (($running | ForEach-Object { "$($_.ProcessName)#$($_.Id)" }) -join ', ')) }
  $ports = @($BackendPort)
  if (-not $Manual) { $ports += $FeedPort }
  foreach ($port in $ports) {
    if (Test-PortBusy $port) { throw "Port $port is busy; free it and retry." }
  }
  Write-Host 'Preflight OK.'
}

function Assert-MachineInstallAllowed {
  if (-not $DisposableVm) { throw 'MSI tests run per-machine. Re-run in a disposable VM with -DisposableVm.' }
  $computer = Get-CimInstance Win32_ComputerSystem
  if ("$($computer.Manufacturer) $($computer.Model)" -notmatch '(?i)VMware|VirtualBox|Virtual Machine|QEMU|KVM|Xen|Parallels') {
    throw 'The system does not identify as a supported VM. Refusing machine-wide MSI changes.'
  }
  if (-not $AllowMachineInstall) { throw 'MSI tests require the explicit -AllowMachineInstall switch.' }
  $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
  if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this script from an elevated PowerShell in the disposable VM; it will not launch UAC.'
  }
}

function New-TestKey {
  # Disposable updater key; the password is random, kept in memory only and never printed.
  New-Item -ItemType Directory -Force -Path $Keys | Out-Null
  $script:KeyPassword = 'sf-' + [guid]::NewGuid().ToString('N')
  $keyPath = Join-Path $Keys 'test.key'
  Remove-Item -LiteralPath $keyPath, "$keyPath.pub" -Force -ErrorAction SilentlyContinue
  # `signer generate` only accepts -p on the command line; acceptable because the key is disposable.
  Invoke-Native 'pnpm' @('--dir', $Desktop, 'tauri', 'signer', 'generate', '--ci', '-w', $keyPath, '-p', $script:KeyPassword, '-f') (Join-Path $Keys 'keygen.log') $Desktop
  $script:PubKey = ([IO.File]::ReadAllText("$keyPath.pub")).Trim()
}

function New-SlimSidecar {
  # Rebuilds the slim sidecar from temp\update-test\sidecar-src with `version` baked in, so that
  # /api/health.version proves which release is running. Reused when already built.
  param([string]$Version)
  $dist = Join-Path $Work "sidecar-dist-$Version"
  if (Test-Path (Join-Path $dist 'ground-control-backend\ground-control-backend.exe')) { return $dist }
  $src = Join-Path $Work 'sidecar-src'
  if (-not (Test-Path (Join-Path $src 'ground-control-backend.spec'))) { throw "Slim sidecar sources are missing: $src" }
  $copy = Join-Path $Work "sidecar-src-$Version"
  if (Test-Path $copy) { Remove-Item -LiteralPath $copy -Recurse -Force }
  Copy-Item -LiteralPath $src -Destination $copy -Recurse
  $init = Join-Path $copy 'groundcontrol\__init__.py'
  $text = [IO.File]::ReadAllText($init) -replace '__version__ = "[^"]*"', "__version__ = `"$Version`""
  [IO.File]::WriteAllText($init, $text)
  Invoke-Native $Python @('-m', 'PyInstaller', 'ground-control-backend.spec', '--noconfirm', '--distpath', $dist, '--workpath', (Join-Path $Work "sidecar-work-$Version")) (Join-Path $Work "sidecar-build-$Version.log") $copy
  return $dist
}

function New-WorkerImage {
  # The Phonon worker stand-in: a ping.exe copy, plus 1 extra byte for the new version so the file
  # replacement is observable. Single source of truth for the staged payload and its expected hash.
  param([string]$Path, [string]$Version)
  Copy-Item (Join-Path $env:SystemRoot 'System32\PING.EXE') $Path -Force
  if ($Version -eq $VersionNew) {
    $fs = [IO.File]::Open($Path, 'Append'); try { $fs.WriteByte(0) } finally { $fs.Dispose() }
  }
}

function Get-WorkerHashesPath { Join-Path $Installers 'worker-hashes.json' }

function Save-WorkerHashes {
  # Written next to the installers at build time so reuse runs know the payload they contain.
  New-Item -ItemType Directory -Force -Path $Installers | Out-Null
  $hashes = [ordered]@{}
  foreach ($v in @($VersionOld, $VersionNew)) {
    $tmp = Join-Path $Work "worker-hash-$v.tmp"
    try { New-WorkerImage $tmp $v; $hashes[$v] = Get-FileHashSafe $tmp }
    finally { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
  }
  [IO.File]::WriteAllText((Get-WorkerHashesPath), ($hashes | ConvertTo-Json))
}

function Get-ExpectedWorkerHash {
  # Survives cleanup (the stage does not). Falls back to recomputing when the file is missing.
  param([string]$Version)
  $path = Get-WorkerHashesPath
  if (Test-Path -LiteralPath $path) {
    $json = [IO.File]::ReadAllText($path) | ConvertFrom-Json
    if ($json.PSObject.Properties[$Version] -and $json.$Version) { return [string]$json.$Version }
  }
  $tmp = Join-Path $Work "worker-hash-$Version.tmp"
  try { New-WorkerImage $tmp $Version; return (Get-FileHashSafe $tmp) }
  finally { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
}

function New-StageFor {
  # Slim payload for one version.
  param([string]$Version)
  $dist = New-SlimSidecar $Version
  $root = Join-Path $Stage $Version
  if (Test-Path $root) { Remove-Item -LiteralPath $root -Recurse -Force }
  New-Item -ItemType Directory -Force -Path (Join-Path $root 'bin'), (Join-Path $root 'res\phonon-worker') | Out-Null
  Copy-Item (Join-Path $dist 'ground-control-backend\ground-control-backend.exe') (Join-Path $root "bin\ground-control-backend-$TauriTriple.exe")
  Copy-Item (Join-Path $dist 'ground-control-backend\_internal') (Join-Path $root 'res\_internal') -Recurse
  $worker = Join-Path $root 'res\phonon-worker\ground-control-phonon-worker.exe'
  New-WorkerImage $worker $Version
  Copy-Item (Join-Path $Desktop 'src-tauri\resources\THIRD_PARTY_NOTICES.txt') (Join-Path $root 'THIRD_PARTY_NOTICES.txt')
  return $root
}

function Write-Overlay {
  # Test-only config overlay. The plain-http switch exists only here, never in tauri.conf.json.
  param([string]$Version, [string]$StageRoot)
  $fwd = { param($p) $p.Replace('\', '/') }
  $overlay = [ordered]@{
    productName = $ProductName
    identifier  = $Identifier
    version     = $Version
    build       = [ordered]@{ beforeBuildCommand = '' }
    bundle      = [ordered]@{
      externalBin = @(& $fwd (Join-Path $StageRoot 'bin\ground-control-backend'))
      resources   = [ordered]@{
        (& $fwd (Join-Path $StageRoot 'res\_internal'))                = '_internal'
        (& $fwd (Join-Path $StageRoot 'res\phonon-worker'))            = 'phonon-worker'
        (& $fwd (Join-Path $StageRoot 'THIRD_PARTY_NOTICES.txt'))      = 'THIRD_PARTY_NOTICES.txt'
      }
    }
    plugins     = [ordered]@{
      updater = [ordered]@{
        pubkey                           = $script:PubKey
        endpoints                        = @("$FeedUrl/latest.json")
        dangerousInsecureTransportProtocol = $true
      }
    }
  }
  $path = Join-Path $Work "overlay-$Version.json"
  [IO.File]::WriteAllText($path, ($overlay | ConvertTo-Json -Depth 10))
  return $path
}

function Get-InstallerPath {
  param([string]$Version)
  Join-Path $Installers "$ProductName`_$Version`_x64_en-US.msi"
}

function Build-Installer {
  param([string]$Version)
  $target = Get-InstallerPath $Version
  if (-not $script:PubKey) { New-TestKey }
  $overlay = Write-Overlay $Version (New-StageFor $Version)
  $env:TAURI_SIGNING_PRIVATE_KEY = Join-Path $Keys 'test.key'
  $env:TAURI_SIGNING_PRIVATE_KEY_PASSWORD = $script:KeyPassword
  $env:CARGO_TARGET_DIR = $CargoTarget
  try {
    Invoke-Native 'pnpm' @('tauri', 'build', '--bundles', 'msi', '--config', $overlay, '--features', 'update-e2e', '--ci') (Join-Path $Work "build-$Version.log") $Desktop
  } finally {
    Remove-Item Env:\TAURI_SIGNING_PRIVATE_KEY, Env:\TAURI_SIGNING_PRIVATE_KEY_PASSWORD, Env:\CARGO_TARGET_DIR -ErrorAction SilentlyContinue
  }
  $built = Join-Path $CargoTarget "release\bundle\msi\$ProductName`_$Version`_x64_en-US.msi"
  if (-not (Test-Path $built) -or -not (Test-Path "$built.sig")) { throw "Build produced no signed installer at $built" }
  New-Item -ItemType Directory -Force -Path $Installers | Out-Null
  Copy-Item $built $target -Force
  Copy-Item "$built.sig" "$target.sig" -Force
}

function Build-Frontend {
  Invoke-Native 'pnpm' @('build') (Join-Path $Work 'frontend-build.log') $Desktop
}

function Build-AllInstallers {
  # Both installers must come from the same test key, so they are rebuilt together.
  param([switch]$Force)
  $paths = @($VersionOld, $VersionNew) | ForEach-Object { Get-InstallerPath $_ }
  $present = @($paths | Where-Object { (Test-Path -LiteralPath $_) -and (Test-Path -LiteralPath "$_.sig") }).Count -eq 2
  if ($present -and -not $Rebuild -and -not $Force) { Add-Note 'Reusing the built installers.'; return }
  if ($SkipBuild) { throw 'Installers are missing and -SkipBuild was given.' }
  Build-Frontend
  foreach ($v in @($VersionOld, $VersionNew)) { Build-Installer $v }
  Save-WorkerHashes
}

function Start-MockServer {
  New-Item -ItemType Directory -Force -Path $Www | Out-Null
  if ($script:Server -and -not $script:Server.HasExited) { return }
  $script:Server = Start-Process $Python -ArgumentList @('-m', 'http.server', "$FeedPort", '--bind', '127.0.0.1', '--directory', $Www) -WindowStyle Hidden -PassThru
  if (-not (Wait-Until { Test-PortBusy $FeedPort } 15)) { throw "Mock server did not start on port $FeedPort." }
}

function Stop-MockServer {
  if ($script:Server) {
    if (-not $script:Server.HasExited) { Stop-Tree $script:Server.Id }
    $script:Server = $null
  }
}

function Publish-Feed {
  # Serves the 0.0.2 installer and a latest.json advertising -Advertise; -Corrupt appends one byte
  # to the served file while keeping the original signature.
  param([string]$Advertise = $VersionNew, [switch]$Corrupt)
  New-Item -ItemType Directory -Force -Path $Www | Out-Null
  $servedName = "Ground Control-UpdateTest_${VersionNew}_x64_en-US.msi"
  $served = Join-Path $Www $servedName
  $source = Get-InstallerPath $VersionNew
  Copy-Item -LiteralPath $source -Destination $served -Force
  if ($Corrupt) {
    $fs = [IO.File]::Open($served, 'Append'); try { $fs.WriteByte(0) } finally { $fs.Dispose() }
  }
  $signature = ([IO.File]::ReadAllText("$source.sig")).TrimEnd("`r", "`n")
  $manifest = [ordered]@{
    version   = $Advertise
    notes     = 'Mock update for the update E2E test.'
    pub_date  = [DateTime]::UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'")
    platforms = [ordered]@{
      'windows-x86_64-msi' = [ordered]@{ signature = $signature; url = "$FeedUrl/$servedName" }
    }
  }
  [IO.File]::WriteAllText((Join-Path $Www 'latest.json'), ($manifest | ConvertTo-Json -Depth 6))
}

function Set-DataEnv {
  New-Item -ItemType Directory -Force -Path $DataRoaming, $DataLocal | Out-Null
  $env:GROUNDCONTROL_ROAMING_APPDATA_DIR = $DataRoaming
  $env:GROUNDCONTROL_LOCAL_APPDATA_DIR = $DataLocal
}

function Clear-DataEnv {
  Remove-Item Env:\GROUNDCONTROL_ROAMING_APPDATA_DIR, Env:\GROUNDCONTROL_LOCAL_APPDATA_DIR -ErrorAction SilentlyContinue
}

function Get-DisplayVersion {
  $registration = Get-TestMsiRegistration
  if ($registration) { [string]$registration.DisplayVersion } else { '' }
}

function Get-TestMsiRegistration {
  foreach ($root in $UninstallRoots) {
    if (-not (Test-Path -LiteralPath $root)) { continue }
    foreach ($key in Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue) {
      $entry = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
      if ($entry.DisplayName -eq $ProductName -and $entry.Publisher -eq $Manufacturer) {
        return [pscustomobject]@{
          ProductCode = $key.PSChildName
          DisplayVersion = [string]$entry.DisplayVersion
        }
      }
    }
  }
  return $null
}

function Install-TestApp {
  param([string]$Version)
  $setup = Start-Process (Join-Path $env:SystemRoot 'System32\msiexec.exe') -ArgumentList @(
    '/i', "`"$(Get-InstallerPath $Version)`"", "INSTALLDIR=`"$InstallDir`"", '/passive', '/norestart'
  ) -PassThru
  if (-not $setup.WaitForExit(180000)) { Stop-Tree $setup.Id; throw "Silent install of $Version timed out." }
  if ($setup.ExitCode -notin @(0, 3010) -or (Get-DisplayVersion) -ne $Version -or -not (Test-Path $AppExe)) {
    throw "Install of $Version failed (exit=$($setup.ExitCode), registered='$(Get-DisplayVersion)')."
  }
}

function Get-Health {
  try { Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 3 } catch { $null }
}

function Wait-Health {
  param([int]$TimeoutSec = 120)
  $null = Wait-Until { $null -ne (Get-Health) } $TimeoutSec 500
  return (Get-Health)
}

function Invoke-Api {
  param([string]$Method, [string]$Path, $Body = $null)
  $args2 = @{ Method = $Method; Uri = "http://127.0.0.1:$BackendPort$Path"; TimeoutSec = 15 }
  if ($null -ne $Body) { $args2.Body = ($Body | ConvertTo-Json -Depth 6); $args2.ContentType = 'application/json' }
  Invoke-RestMethod @args2
}

function Set-SeedData {
  $stamp = [DateTime]::UtcNow.ToString('yyyyMMddHHmmss')
  $records = 1..3 | ForEach-Object {
    [ordered]@{
      created_at = [DateTime]::UtcNow.AddMinutes(-$_).ToString("yyyy-MM-dd'T'HH:mm:ss'Z'")
      speech_model = 'e2e-seed'; raw_text = "update e2e seed $stamp $_"; latency_ms = 10; audio_duration_ms = 1000
    }
  }
  $null = Invoke-Api 'POST' '/api/history/import' ([ordered]@{ version = 1; records = @($records) })
  $null = Invoke-Api 'PATCH' '/api/settings' ([ordered]@{ updates = [ordered]@{ dismissed_version = '9.9.9' } })
}

function Get-AppState {
  [pscustomobject]@{
    Transcripts = [int](Invoke-Api 'GET' '/api/history/stats').total_count
    Setting     = [string](Invoke-Api 'GET' '/api/settings').updates.dismissed_version
  }
}

function Start-App {
  $proc = Start-Process $AppExe -PassThru
  if (-not (Wait-Health 120)) { throw 'The app did not become healthy within 120 s.' }
  return $proc
}

function Invoke-UpdateCommand {
  # Second invocation of the exe; the running app does the work and writes the out file.
  param([ValidateSet('check', 'install')][string]$Action, [int]$TimeoutSec = 90)
  $script:OutCounter++
  $out = Join-Path $Work ("out-{0}-{1}.json" -f $Action, $script:OutCounter)
  Remove-Item -LiteralPath $out -Force -ErrorAction SilentlyContinue
  $null = Start-Process $AppExe -ArgumentList @("--update-e2e-$Action", '--update-e2e-out', "`"$out`"") -Wait -WindowStyle Hidden
  $arrived = Wait-Until { Test-Path -LiteralPath $out } $TimeoutSec
  $text = if ($arrived) { ([IO.File]::ReadAllText($out)).Trim() } else { '' }
  $value = if ($text) { $text | ConvertFrom-Json } else { $null }
  [pscustomobject]@{ Arrived = $arrived; Text = $text; Value = $value }
}

function Get-InstalledFileVersion {
  if (Test-Path -LiteralPath $AppExe) { [string](Get-Item -LiteralPath $AppExe).VersionInfo.FileVersion } else { '' }
}

function Get-FileHashSafe {
  param([string]$Path)
  try { (Get-FileHash -LiteralPath $Path -Algorithm SHA256 -ErrorAction Stop).Hash } catch { '' }
}

function Start-StandInWorker {
  # The slim sidecar never spawns the real worker; this proves the update stops that image.
  Start-Process $WorkerExe -ArgumentList @('-t', '127.0.0.1') -WindowStyle Hidden -PassThru
}

function Test-StillOld {
  # After a refused update: still 0.0.1 on disk, in the registry, in the running app.
  param([string]$Case, [Diagnostics.Process]$App)
  $health = Get-Health
  Add-Check "$Case app still running" (-not $App.HasExited) "pid=$($App.Id)"
  Add-Check "$Case still registered as $VersionOld" ((Get-DisplayVersion) -eq $VersionOld) "DisplayVersion=$(Get-DisplayVersion)"
  Add-Check "$Case installed exe still $VersionOld" ((Get-InstalledFileVersion) -like "$VersionOld*") "FileVersion=$(Get-InstalledFileVersion)"
  Add-Check "$Case health still $VersionOld" ($null -ne $health -and $health.version -eq $VersionOld) "version=$(if ($health) { $health.version })"
}

function Test-NegativeCases {
  param([Diagnostics.Process]$App)

  Stop-MockServer
  $r = Invoke-UpdateCommand 'check'
  Add-Check 'a) server down: check resolves to null' ($r.Arrived -and $r.Text -eq 'null') "out=$($r.Text)"
  Test-StillOld 'a)' $App

  Publish-Feed -Advertise $VersionOld
  Start-MockServer
  $r = Invoke-UpdateCommand 'check'
  Add-Check "b) feed advertises $VersionOld : check resolves to null" ($r.Arrived -and $r.Text -eq 'null') "out=$($r.Text)"
  Test-StillOld 'b)' $App

  Publish-Feed -Advertise $VersionNew -Corrupt
  $r = Invoke-UpdateCommand 'check'
  Add-Check 'c) corrupted feed still announces the update' ($r.Arrived -and $r.Value -and $r.Value.version -eq $VersionNew) "out=$($r.Text)"
  $r = Invoke-UpdateCommand 'install' 180
  $err = if ($r.Value -and $r.Value.PSObject.Properties['error']) { [string]$r.Value.error } else { '' }
  Add-Check 'c) corrupted download is rejected by signature verification' ($err -like '*could not be verified*') "error=$err"
  Test-StillOld 'c)' $App
}

function Test-PositiveUpdate {
  param([Diagnostics.Process]$App, [pscustomobject]$Before, [Diagnostics.Process]$StandIn)

  Publish-Feed -Advertise $VersionNew
  $r = Invoke-UpdateCommand 'check'
  Add-Check "check reports $VersionNew" ($r.Arrived -and $r.Value -and $r.Value.version -eq $VersionNew) "out=$($r.Text)"

  $oldPid = $App.Id
  $workerOld = Get-FileHashSafe $WorkerExe
  $workerNew = Get-ExpectedWorkerHash $VersionNew
  $out = Join-Path $Work 'out-install-positive.json'
  Remove-Item -LiteralPath $out -Force -ErrorAction SilentlyContinue
  $t0 = Get-Date
  $null = Start-Process $AppExe -ArgumentList @('--update-e2e-install', '--update-e2e-out', "`"$out`"") -Wait -WindowStyle Hidden

  $workerGoneAt = $null; $hashChangedAt = $null; $oldGoneAt = $null; $relaunched = $null
  $deadline = $t0.AddSeconds(300)
  while ((Get-Date) -lt $deadline) {
    $now = Get-Date
    if (Test-Path -LiteralPath $out) { break }
    if (-not $workerGoneAt -and -not (Get-Process -Id $StandIn.Id -ErrorAction SilentlyContinue)) { $workerGoneAt = $now }
    if (-not $hashChangedAt) { $h = Get-FileHashSafe $WorkerExe; if ($h -and $h -ne $workerOld) { $hashChangedAt = $now } }
    if (-not $oldGoneAt -and -not (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) { $oldGoneAt = $now }
    if (-not $relaunched) {
      $relaunched = Get-AppProcesses | Where-Object { $_.ProcessName -eq 'groundcontrol' -and $_.Id -ne $oldPid -and $_.StartTime -gt $t0 } | Select-Object -First 1
    }
    if ($oldGoneAt -and $relaunched -and (Get-DisplayVersion) -eq $VersionNew -and (Get-Health)) { break }
    Start-Sleep -Milliseconds 100
  }
  if (Test-Path -LiteralPath $out) { Add-Check 'install ran without reporting an error' $false ([IO.File]::ReadAllText($out).Trim()) }

  $health = Wait-Health 120
  $after = if ($health) { Get-AppState } else { $null }
  $stale = @(Get-AppProcesses | Where-Object { $_.StartTime -lt $t0 })
  Add-Check "registry DisplayVersion is $VersionNew" ((Get-DisplayVersion) -eq $VersionNew) "DisplayVersion=$(Get-DisplayVersion)"
  Add-Check "installed exe FileVersion is $VersionNew" ((Get-InstalledFileVersion) -like "$VersionNew*") "FileVersion=$(Get-InstalledFileVersion)"
  Add-Check "relaunched app reports health version $VersionNew" ($null -ne $health -and $health.version -eq $VersionNew) "version=$(if ($health) { $health.version })"
  Add-Check 'transcript count unchanged' ($null -ne $after -and $after.Transcripts -eq $Before.Transcripts) "before=$($Before.Transcripts) after=$(if ($after) { $after.Transcripts })"
  Add-Check 'changed setting unchanged' ($null -ne $after -and $after.Setting -eq $Before.Setting) "before=$($Before.Setting) after=$(if ($after) { $after.Setting })"
  Add-Check 'old app process exited' ($null -ne $oldGoneAt) "pid=$oldPid exitedAt=$(if ($oldGoneAt) { $oldGoneAt.ToUniversalTime().ToString('HH:mm:ss.fff') })"
  Add-Check 'no pre-update process remains' ($stale.Count -eq 0) "stale=$(($stale | ForEach-Object { "$($_.ProcessName)#$($_.Id)" }) -join ',')"
  Add-Check 'app relaunched automatically' ($null -ne $relaunched) "pid=$(if ($relaunched) { $relaunched.Id })"
  $ordered = $workerGoneAt -and $hashChangedAt -and ($workerGoneAt -le $hashChangedAt)
  Add-Check 'worker image stopped before its file was replaced' ([bool]$ordered -and [bool]$workerNew -and (Get-FileHashSafe $WorkerExe) -eq $workerNew) "goneAt=$(if ($workerGoneAt) { $workerGoneAt.ToUniversalTime().ToString('HH:mm:ss.fff') }) replacedAt=$(if ($hashChangedAt) { $hashChangedAt.ToUniversalTime().ToString('HH:mm:ss.fff') })"
}

function Remove-TestState {
  # Idempotent. Only paths and keys that carry the UpdateTest names are ever touched.
  Stop-MockServer
  Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*http.server*$FeedPort*" } | ForEach-Object { Stop-Tree $_.ProcessId }
  foreach ($p in @(Get-Process -Name 'groundcontrol*', 'ping' -ErrorAction SilentlyContinue)) {
    $path = $null; try { $path = $p.Path } catch { $path = $null }
    if ($path -and $path.StartsWith($InstallDir + '\', [StringComparison]::OrdinalIgnoreCase)) { Stop-Tree $p.Id }
  }
  $registration = Get-TestMsiRegistration
  if ($registration) {
    $u = Start-Process (Join-Path $env:SystemRoot 'System32\msiexec.exe') -ArgumentList @(
      '/x', $registration.ProductCode, '/passive', '/norestart'
    ) -PassThru
    if (-not $u.WaitForExit(120000) -or $u.ExitCode -notin @(0, 3010)) {
      throw "MSI uninstall failed for test product code $($registration.ProductCode)."
    }
    $null = Wait-Until { $null -eq (Get-TestMsiRegistration) } 60
  }
  foreach ($d in @($InstallDir, (Join-Path $env:APPDATA $Identifier), (Join-Path $env:LOCALAPPDATA $Identifier))) {
    if ((Test-Path -LiteralPath $d) -and ($d -like '*UpdateTest*' -or $d -like '*updatetest*')) {
      Remove-Item -LiteralPath $d -Recurse -Force -ErrorAction SilentlyContinue
    }
  }
  Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name $ProductName -ErrorAction SilentlyContinue
  foreach ($l in @((Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\$ProductName.lnk"), (Join-Path ([Environment]::GetFolderPath('Desktop')) "$ProductName.lnk"))) {
    Remove-Item -LiteralPath $l -Force -ErrorAction SilentlyContinue
  }
  foreach ($d in @($Keys, $Www, $DataRoot, $Stage)) { Remove-Item -LiteralPath $d -Recurse -Force -ErrorAction SilentlyContinue }
  Get-ChildItem -LiteralPath $Work -Filter 'overlay-*.json' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
  Get-ChildItem -LiteralPath $Work -Filter 'out-*.json*' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
  Clear-DataEnv
}

function Remove-BuildOnlyState {
  # BuildOnly must never invoke the machine-install cleanup path.
  foreach ($d in @($Keys, $Www, $DataRoot, $Stage)) {
    Remove-Item -LiteralPath $d -Recurse -Force -ErrorAction SilentlyContinue
  }
  foreach ($v in @($VersionOld, $VersionNew)) {
    Remove-Item -LiteralPath (Join-Path $Work "overlay-$v.json") -Force -ErrorAction SilentlyContinue
  }
  Remove-Item -LiteralPath (Get-WorkerHashesPath) -Force -ErrorAction SilentlyContinue
  Get-ChildItem -LiteralPath $Work -Filter 'out-*.json*' -ErrorAction SilentlyContinue |
    Remove-Item -Force -ErrorAction SilentlyContinue
  Clear-DataEnv
  $script:PubKey = ''
  $script:KeyPassword = ''
  $overlayPaths = @($VersionOld, $VersionNew) | ForEach-Object { Join-Path $Work "overlay-$_.json" }
  $temporaryPaths = @($Keys, $Www, $DataRoot, $Stage, (Get-WorkerHashesPath)) + @($overlayPaths)
  $remaining = @($temporaryPaths | Where-Object { Test-Path -LiteralPath $_ })
  if ($remaining.Count -gt 0) {
    throw "Build-only cleanup left temporary test state: $($remaining -join ', ')"
  }
}

function Invoke-BuildOnly {
  $paths = @($VersionOld, $VersionNew) | ForEach-Object { Get-InstallerPath $_ }
  try {
    Build-AllInstallers -Force
    foreach ($path in $paths) {
      if (-not (Test-Path -LiteralPath $path) -or -not (Test-Path -LiteralPath "$path.sig")) {
        throw "Build-only output is missing its MSI or signature: $path"
      }
    }
  } finally {
    Remove-BuildOnlyState
  }
  foreach ($path in $paths) {
    Write-Host "MSI: $path"
    Write-Host "Signature: $path.sig"
  }
}

function Write-Report {
  param([string]$Mode)
  $failed = @($Results | Where-Object Result -eq 'FAIL').Count
  $sb = New-Object System.Text.StringBuilder
  [void]$sb.AppendLine('# Update E2E report')
  [void]$sb.AppendLine()
  [void]$sb.AppendLine(('Mode: {0}. Finished {1:u}. Result: {2} ({3} checks, {4} failed).' -f $Mode, [DateTime]::UtcNow, $(if ($failed -eq 0 -and $Results.Count -gt 0) { 'PASS' } else { 'FAIL' }), $Results.Count, $failed))
  [void]$sb.AppendLine()
  [void]$sb.AppendLine('| Time (UTC) | Check | Result | Evidence |')
  [void]$sb.AppendLine('| --- | --- | --- | --- |')
  foreach ($r in $Results) {
    $ev = ($r.Evidence -replace '\|', '/' -replace '\r?\n', ' ')
    [void]$sb.AppendLine("| $($r.Time) | $($r.Check) | $($r.Result) | $ev |")
  }
  [void]$sb.AppendLine()
  [void]$sb.AppendLine('## Payload used')
  [void]$sb.AppendLine("Slim MSI release builds of $ProductName ($VersionOld, $VersionNew) with the update-e2e feature, a slim sidecar built per version with that version baked in, and a ping.exe stand-in for the Phonon worker. Disposable test signing key; plain-http feed enabled only in the test overlay. MSI install/update requires an elevated disposable VM.")
  foreach ($n in $script:Notes) { [void]$sb.AppendLine("- $n") }
  New-Item -ItemType Directory -Force -Path $Work | Out-Null
  [IO.File]::WriteAllText($ReportPath, $sb.ToString())
  return $failed
}

function Invoke-ManualMode {
  Build-AllInstallers
  Set-DataEnv
  Install-TestApp $VersionOld
  $bootstrap = Start-App
  $null = Invoke-Api 'PATCH' '/api/settings' ([ordered]@{
    general = [ordered]@{ onboarding_completed = $true }
  })
  Stop-Tree $bootstrap.Id
  if (-not (Wait-Until { $null -eq (Get-Health) } 30)) {
    throw 'The bootstrap UpdateTest app did not stop before relaunch.'
  }
  $null = Start-App
  Write-Host "`n$ProductName $VersionOld is running with isolated test data."
  Write-Host 'In Settings, confirm the installed version and select Check for updates to open the GitHub releases page. Press Enter here when finished.'
  $null = Read-Host
  if ((Read-Host 'Clean up the test install, server and data now? [Y/n]') -notmatch '^[nN]') { Remove-TestState }
  else { Write-Host 'Left running. Run scripts\test-update-e2e.ps1 -Cleanup when done.' }
}

function Invoke-AutomatedRun {
  $realBefore = Get-RealInstallSnapshot
  try {
    Build-AllInstallers
    Set-DataEnv
    Publish-Feed -Advertise $VersionNew
    Start-MockServer
    Install-TestApp $VersionOld
    Add-Check "installed $VersionOld" ((Get-DisplayVersion) -eq $VersionOld) "DisplayVersion=$(Get-DisplayVersion) dir=$InstallDir"
    $app = Start-App
    $standIn = Start-StandInWorker
    Set-SeedData
    $before = Get-AppState
    Add-Check 'seed data stored' ($before.Transcripts -ge 3 -and $before.Setting -eq '9.9.9') "transcripts=$($before.Transcripts) setting=$($before.Setting)"
    Test-NegativeCases $app
    Test-PositiveUpdate $app $before $standIn
  } catch {
    Add-Check 'run completed without error' $false $_.Exception.Message
  } finally {
    Remove-TestState
    $realAfter = Get-RealInstallSnapshot
    Add-Check 'real Ground Control install and data untouched' ($realAfter -eq $realBefore) "snapshotLines=$(($realBefore -split "`n").Count)"
    Add-Check 'no test processes left' (@(Get-AppProcesses).Count -eq 0) ''
  }
}

if ($BuildOnly -and ($Manual -or $Cleanup -or $PreflightOnly -or $SkipBuild)) {
  throw '-BuildOnly cannot be combined with -Manual, -Cleanup, -PreflightOnly, or -SkipBuild.'
}

if ($Cleanup) {
  Assert-MachineInstallAllowed
  Remove-TestState
  Write-Host 'Cleanup done.'
  exit 0
}

Assert-Preflight
if ($PreflightOnly) { exit 0 }
if ($BuildOnly) {
  New-Item -ItemType Directory -Force -Path $Work | Out-Null
  Invoke-BuildOnly
  exit 0
}
Assert-MachineInstallAllowed
New-Item -ItemType Directory -Force -Path $Work | Out-Null

if ($Manual) {
  try { Invoke-ManualMode } catch { Remove-TestState; throw }
  exit 0
}

Invoke-AutomatedRun
$failed = Write-Report 'automated'
Write-Host "Report: $ReportPath"
exit $(if ($failed -eq 0 -and $Results.Count -gt 0) { 0 } else { 1 })
