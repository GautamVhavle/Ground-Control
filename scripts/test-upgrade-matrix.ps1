<#
.SYNOPSIS
  Runs an isolated per-machine MSI install and upgrade matrix in a disposable Windows VM.

.DESCRIPTION
  Validates both MSI identities, versions, product codes and UpgradeCodes before installation.
  Cases cover fresh install, same-version repair, MSI-to-MSI upgrade, downgrade and uninstall with
  data preservation. InstallerA should be the released GROUNDCONTROL_1.0.0_x64_en-US.msi when
  available; that MSI embeds ProductVersion 0.1.0.

  Installs target temp\upgrade-matrix\install. The test-launched backend receives isolated data-path
  overrides so its actual roaming/local data roots are under temp\upgrade-matrix\appdata.
  The default identity is Ground Control UpdateTest. The production identity requires
  -ProductionIdentity. Run only from an elevated PowerShell in a disposable VM, with both
  -DisposableVm and -AllowMachineInstall. This script never launches UAC.

.PARAMETER InstallerA
  Path to the older MSI (use GROUNDCONTROL_1.0.0_x64_en-US.msi when available; its embedded
  ProductVersion is 0.1.0).
.PARAMETER InstallerB
  Path to the newer candidate MSI.
.PARAMETER ProductionIdentity
  Allow the exact Ground Control production identity in a disposable VM.
.PARAMETER DisposableVm
  Confirm this is a disposable VM; the system model is also checked.
.PARAMETER AllowMachineInstall
  Explicitly allow machine-wide MSI changes from an elevated PowerShell.
.PARAMETER Cases
  Case numbers to run (1 fresh, 2 same-version, 3 upgrade, 4 downgrade, 5 uninstall/data).
.PARAMETER ResultPath
  Where the JSON result list is written.
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory)][string]$InstallerA,
  [Parameter(Mandatory)][string]$InstallerB,
  [string]$ProductName = 'Ground Control UpdateTest',
  [string]$Identifier = 'com.groundcontrol.updatetest',
  [string]$Manufacturer = 'Gautam Vhavle',
  [string]$VersionA = '0.1.0',
  [string]$VersionB = '1.1.0',
  [switch]$ProductionIdentity,
  [switch]$DisposableVm,
  [switch]$AllowMachineInstall,
  [int[]]$Cases = @(1, 2, 3, 4, 5),
  [string]$ResultPath = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$InstallerA = (Resolve-Path -LiteralPath $InstallerA).Path
$InstallerB = (Resolve-Path -LiteralPath $InstallerB).Path
if (-not $ResultPath) { $ResultPath = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\temp\matrix-results.json' }

if ($ProductionIdentity) {
  if ($ProductName -ne 'Ground Control' -or $Identifier -ne 'com.groundcontrol.app') {
    throw '-ProductionIdentity requires ProductName Ground Control and Identifier com.groundcontrol.app.'
  }
} elseif ($ProductName -notlike '*UpdateTest*' -or $Identifier -notlike '*updatetest*') {
  throw 'Refusing to run: use the isolated UpdateTest identity or explicitly select -ProductionIdentity.'
}

$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Work = Join-Path $Repo 'temp\upgrade-matrix'
$Install = Join-Path $Work 'install'
$DataRoot = Join-Path $Work 'appdata'
$DataRoaming = Join-Path $DataRoot 'roaming\Ground Control'
$DataLocal = Join-Path $DataRoot 'local\Ground Control'
$WindowsRoaming = Join-Path $DataRoot 'windows-roaming'
$WindowsLocal = Join-Path $DataRoot 'windows-local'
$AppExe = Join-Path $Install 'groundcontrol.exe'
$MsiExec = Join-Path $env:SystemRoot 'System32\msiexec.exe'
$Taskkill = Join-Path $env:SystemRoot 'System32\taskkill.exe'
$UninstallRoots = @(
  'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
  'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
)
$Results = New-Object System.Collections.Generic.List[object]
$script:MarkerHashes = @{}
$script:ExecutionAuthorized = $false

function Add-Check {
  param([string]$Case, [string]$Name, [bool]$Pass, [string]$Evidence = '')
  $r = if ($Pass) { 'PASS' } else { 'FAIL' }
  $Results.Add([pscustomobject]@{ Case = $Case; Check = $Name; Result = $r; Evidence = $Evidence })
  Write-Host ("[{0}] {1}: {2} {3}" -f $r, $Case, $Name, $Evidence)
}

function Add-Note {
  param([string]$Case, [string]$Name, [string]$Evidence)
  $Results.Add([pscustomobject]@{ Case = $Case; Check = $Name; Result = 'INFO'; Evidence = $Evidence })
  Write-Host ("[INFO] {0}: {1}: {2}" -f $Case, $Name, $Evidence)
}

function Get-MsiMetadata {
  param([string]$Path)
  $installer = New-Object -ComObject WindowsInstaller.Installer
  $database = $installer.OpenDatabase($Path, 0)
  $readProperty = {
    param([string]$Name)
    $view = $database.OpenView("SELECT ``Value`` FROM ``Property`` WHERE ``Property`` = '$Name'")
    try {
      $view.Execute()
      $record = $view.Fetch()
      if ($record) { return [string]$record.StringData(1) }
      return ''
    } finally { $view.Close() }
  }
  $upgradeView = $database.OpenView('SELECT `UpgradeCode` FROM `Upgrade`')
  try {
    $upgradeView.Execute()
    $upgradeRecord = $upgradeView.Fetch()
    $upgradeCode = if ($upgradeRecord) { [string]$upgradeRecord.StringData(1) } else { '' }
  } finally { $upgradeView.Close() }
  $productName = & $readProperty 'ProductName'
  $manufacturer = & $readProperty 'Manufacturer'
  $productVersion = & $readProperty 'ProductVersion'
  $productCode = & $readProperty 'ProductCode'
  [pscustomobject]@{
    ProductName = $productName
    Manufacturer = $manufacturer
    ProductVersion = $productVersion
    ProductCode = $productCode
    UpgradeCode = $upgradeCode
  }
}

function Get-TestMsiRegistration {
  foreach ($root in $UninstallRoots) {
    if (-not (Test-Path -LiteralPath $root)) { continue }
    foreach ($key in Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue) {
      $entry = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
      if ($entry.DisplayName -eq $ProductName -and $entry.Publisher -eq $Manufacturer) {
        return [pscustomobject]@{ ProductCode = $key.PSChildName; DisplayVersion = [string]$entry.DisplayVersion }
      }
    }
  }
  return $null
}

function Assert-ExecutionSafety {
  if (-not $DisposableVm) { throw 'MSI tests require -DisposableVm.' }
  $computer = Get-CimInstance Win32_ComputerSystem
  if ("$($computer.Manufacturer) $($computer.Model)" -notmatch '(?i)VMware|VirtualBox|Virtual Machine|QEMU|KVM|Xen|Parallels') {
    throw 'The system does not identify as a supported VM. Refusing machine-wide MSI changes.'
  }
  if (-not $AllowMachineInstall) { throw 'MSI tests require the explicit -AllowMachineInstall switch.' }
  $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
  if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run from an elevated PowerShell in the disposable VM; this script will not launch UAC.'
  }
}

function Test-PathUnderRoot {
  param([string]$Path, [string]$Root)
  $candidate = [IO.Path]::GetFullPath($Path).TrimEnd([IO.Path]::DirectorySeparatorChar)
  $base = [IO.Path]::GetFullPath($Root).TrimEnd([IO.Path]::DirectorySeparatorChar)
  return $candidate.Equals($base, [StringComparison]::OrdinalIgnoreCase) -or
    $candidate.StartsWith($base + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)
}

function Assert-IsolatedAppDataPaths {
  $isolatedPaths = @($DataRoot, $DataRoaming, $DataLocal, $WindowsRoaming, $WindowsLocal)
  foreach ($path in $isolatedPaths) {
    if (-not (Test-PathUnderRoot $path $Work)) {
      throw "Test data path escapes the disposable matrix workspace: $path"
    }
  }

  $realAppDataRoots = @(
    [Environment]::GetFolderPath([Environment+SpecialFolder]::ApplicationData),
    [Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData),
    $env:APPDATA,
    $env:LOCALAPPDATA
  ) | Where-Object { $_ } | Select-Object -Unique
  foreach ($path in $isolatedPaths) {
    foreach ($root in $realAppDataRoots) {
      if (Test-PathUnderRoot $path $root) {
        throw "Test data path resolves inside the current user's AppData: $path"
      }
    }
  }
}

function Assert-MsiPair {
  $a = Get-MsiMetadata $InstallerA
  $b = Get-MsiMetadata $InstallerB
  foreach ($package in @(
    [pscustomobject]@{ Metadata = $a; Version = $VersionA; Name = 'InstallerA' },
    [pscustomobject]@{ Metadata = $b; Version = $VersionB; Name = 'InstallerB' }
  )) {
    $metadata = $package.Metadata
    if ($metadata.ProductName -ne $ProductName -or $metadata.Manufacturer -ne $Manufacturer) {
      throw "$($package.Name) identity mismatch: '$($metadata.ProductName)' by '$($metadata.Manufacturer)'."
    }
    if ($metadata.ProductVersion -ne $package.Version) {
      throw "$($package.Name) version mismatch: expected $($package.Version), found '$($metadata.ProductVersion)'."
    }
    if (-not $metadata.UpgradeCode -or -not $metadata.ProductCode) {
      throw "$($package.Name) does not contain readable MSI product and upgrade codes."
    }
  }
  if ($a.UpgradeCode -ne $b.UpgradeCode) {
    throw "MSI UpgradeCode mismatch: A='$($a.UpgradeCode)' B='$($b.UpgradeCode)'."
  }
  if ($VersionA -ne $VersionB -and $a.ProductCode -eq $b.ProductCode) {
    throw 'Different MSI versions must not share a ProductCode.'
  }
  Add-Note 'Preflight' 'MSI identity and UpgradeCode' "name=$ProductName; versions=$($a.ProductVersion)/$($b.ProductVersion); UpgradeCode=$($a.UpgradeCode)"
}

function Invoke-MsiInstall {
  param([string]$Path, [string]$ExpectedVersion, [switch]$Reinstall)
  $arguments = @('/i', "`"$Path`"", "INSTALLDIR=`"$Install`"", '/passive', '/norestart')
  if ($Reinstall) { $arguments += @('REINSTALL=ALL', 'REINSTALLMODE=amus') }
  $process = Start-Process -FilePath $MsiExec -ArgumentList $arguments -PassThru
  if (-not $process.WaitForExit(180000)) {
    Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
    throw "MSI install timed out for $Path."
  }
  if ($process.ExitCode -notin @(0, 3010)) { throw "MSI install failed (exit=$($process.ExitCode)): $Path" }
  $registration = Get-TestMsiRegistration
  if (-not $registration -or $registration.DisplayVersion -ne $ExpectedVersion -or -not (Test-Path -LiteralPath $AppExe)) {
    throw "MSI install did not register $ExpectedVersion at the isolated install path."
  }
}

function Invoke-MsiUninstall {
  $registration = Get-TestMsiRegistration
  if (-not $registration) { return }
  $process = Start-Process -FilePath $MsiExec -ArgumentList @('/x', $registration.ProductCode, '/passive', '/norestart') -PassThru
  if (-not $process.WaitForExit(180000)) {
    Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
    throw "MSI uninstall timed out for $($registration.ProductCode)."
  }
  if ($process.ExitCode -notin @(0, 3010)) { throw "MSI uninstall failed (exit=$($process.ExitCode))." }
  if (Get-TestMsiRegistration) { throw 'The MSI uninstall registration remains after uninstall.' }
}

function Invoke-AppPathProbe {
  param([string]$Case)
  if (-not $script:ExecutionAuthorized -or -not $DisposableVm -or -not $AllowMachineInstall) {
    throw 'Launching the app for path verification requires the disposable-VM MSI execution gates.'
  }
  Assert-IsolatedAppDataPaths

  $backendExecutables = @(Get-ChildItem -LiteralPath $Install -Filter 'ground-control-backend*.exe' -File -Recurse)
  if ($backendExecutables.Count -ne 1) {
    throw "Expected one installed backend sidecar, found $($backendExecutables.Count)."
  }
  $backendExe = $backendExecutables[0].FullName
  $processNames = @(
    [IO.Path]::GetFileNameWithoutExtension($AppExe),
    [IO.Path]::GetFileNameWithoutExtension($backendExe)
  )
  foreach ($processName in $processNames) {
    if (Get-Process -Name $processName -ErrorAction SilentlyContinue) {
      throw "A $processName process is already running; refusing to launch the matrix path probe."
    }
  }
  New-Item -ItemType Directory -Force -Path $WindowsRoaming, $WindowsLocal | Out-Null

  $startInfo = [Diagnostics.ProcessStartInfo]::new()
  $startInfo.FileName = $backendExe
  $startInfo.WorkingDirectory = $Install
  $startInfo.UseShellExecute = $false
  $startInfo.EnvironmentVariables['GROUNDCONTROL_ROAMING_APPDATA_DIR'] = $DataRoaming
  $startInfo.EnvironmentVariables['GROUNDCONTROL_LOCAL_APPDATA_DIR'] = $DataLocal
  $startInfo.EnvironmentVariables['APPDATA'] = $WindowsRoaming
  $startInfo.EnvironmentVariables['LOCALAPPDATA'] = $WindowsLocal

  $process = [Diagnostics.Process]::Start($startInfo)
  if ($null -eq $process) { throw 'Could not launch the installed backend for data-path verification.' }
  $pathsReady = $false
  try {
    $deadline = [DateTime]::UtcNow.AddSeconds(60)
    do {
      $process.Refresh()
      if ($process.HasExited) {
        throw "The backend exited before creating its isolated data directories (exit=$($process.ExitCode))."
      }
      $pathsReady = (Test-Path -LiteralPath (Join-Path $DataRoaming 'config') -PathType Container) -and
        (Test-Path -LiteralPath (Join-Path $DataLocal 'logs') -PathType Container)
      if ($pathsReady) { break }
      Start-Sleep -Milliseconds 500
    } while ([DateTime]::UtcNow -lt $deadline)

    if (-not $pathsReady) {
      throw 'The backend did not create both overridden Ground Control data roots within 60 seconds.'
    }
  } finally {
    $process.Refresh()
    if (-not $process.HasExited) {
      & $Taskkill /PID $process.Id /T /F | Out-Null
      if ($LASTEXITCODE -ne 0 -or -not $process.WaitForExit(15000)) {
        throw 'Could not stop the backend and its child processes after data-path verification.'
      }
    }
    $process.Dispose()
  }

  Add-Check $Case 'backend created isolated roaming and local data paths' $pathsReady "roaming=$DataRoaming; local=$DataLocal"
}

function New-AppDataMarkers {
  if (-not (Test-Path -LiteralPath $DataRoaming -PathType Container) -or
    -not (Test-Path -LiteralPath $DataLocal -PathType Container)) {
    throw 'Refusing to seed markers before the app creates both overridden data roots.'
  }
  $targets = @((Join-Path $DataRoaming 'history.marker'), (Join-Path $DataLocal 'settings.marker'))
  $script:MarkerHashes = @{}
  foreach ($target in $targets) {
    [IO.File]::WriteAllText($target, [guid]::NewGuid().ToString('N'))
    $script:MarkerHashes[$target] = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
  }
}

function Test-AppDataMarkers {
  $missing = @($script:MarkerHashes.Keys | Where-Object {
    -not (Test-Path -LiteralPath $_) -or (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash -ne $script:MarkerHashes[$_]
  })
  [pscustomobject]@{ Ok = ($missing.Count -eq 0); Missing = ($missing -join '; ') }
}

function Reset-TestState {
  Invoke-MsiUninstall
  if (Test-Path -LiteralPath $Install) { Remove-Item -LiteralPath $Install -Recurse -Force }
  if (Test-Path -LiteralPath $DataRoot) { Remove-Item -LiteralPath $DataRoot -Recurse -Force }
  $script:MarkerHashes = @{}
}

function Invoke-Case {
  param([string]$Name, [scriptblock]$Body)
  try {
    Reset-TestState
    & $Body
  } catch {
    Add-Check $Name 'case completed' $false $_.Exception.Message
  } finally {
    try {
      Reset-TestState
      $clean = (-not (Get-TestMsiRegistration)) -and (-not (Test-Path -LiteralPath $Install)) -and (-not (Test-Path -LiteralPath $DataRoot))
      Add-Check $Name 'isolated MSI and data state cleaned' $clean ''
    } catch { Add-Check $Name 'isolated cleanup' $false $_.Exception.Message }
  }
}

function Add-InstalledChecks {
  param([string]$Case, [string]$ExpectedVersion)
  $registration = Get-TestMsiRegistration
  Add-Check $Case "registered MSI version $ExpectedVersion" ($null -ne $registration -and $registration.DisplayVersion -eq $ExpectedVersion) "version=$(if ($registration) { $registration.DisplayVersion })"
  Add-Check $Case 'application executable present in isolated directory' (Test-Path -LiteralPath $AppExe) $AppExe
}

try {
  Assert-ExecutionSafety
  Assert-IsolatedAppDataPaths
  Assert-MsiPair
  if (Test-Path -LiteralPath $Work) { throw "Test workspace already exists: $Work. Inspect it before retrying." }
  if (Get-TestMsiRegistration) { throw "An MSI with display name '$ProductName' is already registered. Refusing to overwrite it." }
  $script:ExecutionAuthorized = $true

  if ($Cases -contains 1) {
    Invoke-Case 'Case 1 fresh MSI install' {
      Invoke-MsiInstall $InstallerB $VersionB
      Add-InstalledChecks 'Case 1 fresh MSI install' $VersionB
      Add-Check 'Case 1 fresh MSI install' 'test AppData starts empty' ((-not (Test-Path $DataRoaming)) -and (-not (Test-Path $DataLocal))) ''
      Invoke-AppPathProbe 'Case 1 fresh MSI install'
    }
  }
  if ($Cases -contains 2) {
    Invoke-Case 'Case 2 same-version MSI repair' {
      Invoke-MsiInstall $InstallerB $VersionB
      Invoke-AppPathProbe 'Case 2 same-version MSI repair'
      New-AppDataMarkers
      Invoke-MsiInstall $InstallerB $VersionB -Reinstall
      Add-InstalledChecks 'Case 2 same-version MSI repair' $VersionB
      $markers = Test-AppDataMarkers
      Add-Check 'Case 2 same-version MSI repair' 'AppData markers preserved' $markers.Ok $markers.Missing
    }
  }
  if ($Cases -contains 3) {
    Invoke-Case 'Case 3 MSI-to-MSI upgrade' {
      Invoke-MsiInstall $InstallerA $VersionA
      Invoke-AppPathProbe 'Case 3 MSI-to-MSI upgrade'
      New-AppDataMarkers
      Invoke-MsiInstall $InstallerB $VersionB
      Add-InstalledChecks 'Case 3 MSI-to-MSI upgrade' $VersionB
      $markers = Test-AppDataMarkers
      Add-Check 'Case 3 MSI-to-MSI upgrade' 'AppData markers preserved' $markers.Ok $markers.Missing
      if ($ProductionIdentity -and $VersionA -eq '0.1.0') {
        Add-Note 'Case 3 MSI-to-MSI upgrade' 'baseline' 'Production identity, released GROUNDCONTROL_1.0.0_x64_en-US.msi supplied (embedded ProductVersion 0.1.0); this exercises the released installer transition.'
      } else {
        Add-Note 'Case 3 MSI-to-MSI upgrade' 'baseline' 'Isolated MSI A supplied; use the released GROUNDCONTROL_1.0.0_x64_en-US.msi with -VersionA 0.1.0 and -ProductionIdentity when available.'
      }
    }
  }
  if ($Cases -contains 4) {
    Invoke-Case 'Case 4 MSI downgrade' {
      Invoke-MsiInstall $InstallerB $VersionB
      Invoke-AppPathProbe 'Case 4 MSI downgrade'
      New-AppDataMarkers
      Invoke-MsiInstall $InstallerA $VersionA
      Add-InstalledChecks 'Case 4 MSI downgrade' $VersionA
      $markers = Test-AppDataMarkers
      Add-Check 'Case 4 MSI downgrade' 'AppData markers preserved' $markers.Ok $markers.Missing
    }
  }
  if ($Cases -contains 5) {
    Invoke-Case 'Case 5 MSI uninstall and AppData' {
      Invoke-MsiInstall $InstallerB $VersionB
      Invoke-AppPathProbe 'Case 5 MSI uninstall and AppData'
      New-AppDataMarkers
      Invoke-MsiUninstall
      Add-Check 'Case 5 MSI uninstall and AppData' 'MSI registration removed' (-not (Get-TestMsiRegistration)) ''
      Add-Check 'Case 5 MSI uninstall and AppData' 'installed executable removed' (-not (Test-Path -LiteralPath $AppExe)) ''
      $markers = Test-AppDataMarkers
      Add-Check 'Case 5 MSI uninstall and AppData' 'AppData markers preserved after uninstall' $markers.Ok $markers.Missing
    }
  }
} catch {
  Add-Check 'Preflight' 'MSI matrix stopped safely' $false $_.Exception.Message
} finally {
  if ($script:ExecutionAuthorized) {
    try { Reset-TestState } catch { Add-Check 'Cleanup' 'isolated state removed' $false $_.Exception.Message }
    if (Test-Path -LiteralPath $Work) { Remove-Item -LiteralPath $Work -Recurse -Force -ErrorAction SilentlyContinue }
  }
  New-Item -ItemType Directory -Path (Split-Path $ResultPath) -Force | Out-Null
  $Results | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $ResultPath -Encoding utf8
  $Results | Format-Table Case, Check, Result -AutoSize -Wrap | Out-String | Write-Host
}

if (@($Results | Where-Object Result -eq 'FAIL').Count -gt 0) { exit 1 }
