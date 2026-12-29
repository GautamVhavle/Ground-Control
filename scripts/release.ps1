#!/usr/bin/env pwsh
#requires -Version 7.0
<#
.SYNOPSIS
    Builds, signs and publishes a Ground Control release (per-machine MSI + Tauri updater manifest).

.DESCRIPTION
    1. Pre-flight: TAURI_SIGNING_PRIVATE_KEY is present, tauri.conf.json is updater-ready,
       tree is clean, and the tag is free. GitHub CLI auth is required only for publication.
    2. scripts\set-version.ps1 bumps every version source; CHANGELOG [Unreleased] becomes [X.Y.Z] - date.
    3. scripts\build-installer.ps1 -BundleTarget msi builds the signed installer + .sig.
    4. scripts\new-update-manifest.ps1 writes and validates latest.json next to the installer.
    5. Without -DryRun, after interactive confirmations: commit "chore(release): vX.Y.Z", tag, push,
       create the GitHub release and upload installer, .sig and latest.json as assets.

    -DryRun performs steps 1-4 and then restores the bumped files from saved bytes, so the working
    tree is left exactly as it was. No commit, tag, push or network write ever happens in a dry run.

    Publication uses the GitHub CLI (`gh`): run `gh auth login` first or set GH_TOKEN. The updater
    key is read by the Tauri CLI from TAURI_SIGNING_PRIVATE_KEY (key content or a path to the key
    file) and, when the key is password-protected, TAURI_SIGNING_PRIVATE_KEY_PASSWORD.

.PARAMETER Version
    X.Y.Z or X.Y.Z-pre.N.

.PARAMETER DryRun
    Build and validate locally; change nothing permanently, write nothing to the network.

.PARAMETER SkipBuild
    Reuse existing artefacts instead of building. Only allowed with -DryRun (offline tests).

.PARAMETER ArtifactDir
    Directory holding the installer and .sig when -SkipBuild is used. Defaults to the Tauri MSI
    bundle directory. Only allowed with -DryRun -SkipBuild.

.PARAMETER SkipUpdaterConfigCheck
    Skip the tauri.conf.json updater assertions. Only allowed with -DryRun -SkipBuild.

.PARAMETER PythonExe
    Python used by build-installer.ps1. Default .venv\Scripts\python.exe.

.PARAMETER PortableZip
    Optional portable zip, uploaded with the chunked path after the updater files.

.EXAMPLE
    .\scripts\release.ps1 -Version 0.2.0 -DryRun

.EXAMPLE
    .\scripts\release.ps1 -Version 0.2.0
#>

[CmdletBinding()]
param (
    [Parameter(Mandatory)]
    [ValidatePattern('^\d+\.\d+\.\d+(-[0-9A-Za-z]+(\.[0-9A-Za-z]+)*)?$')]
    [string] $Version,

    [switch] $DryRun,
    [switch] $SkipBuild,
    [string] $ArtifactDir,
    [switch] $SkipUpdaterConfigCheck,
    [string] $PythonExe = '.venv\Scripts\python.exe',
    [string] $PortableZip,

    [Parameter(DontShow)]
    [string] $RepoRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Dot-sourcing the manifest script rebinds its own parameters in this scope, so keep ours.
$releaseVersion = $Version
$releaseArtifactDir = $ArtifactDir
. (Join-Path $PSScriptRoot 'new-update-manifest.ps1')
$Version = $releaseVersion
$ArtifactDir = $releaseArtifactDir

$EM_DASH = [char]0x2014
$Tag = "v$Version"
$ExitCode = 0
$Snapshot = @{}
$Committed = $false

function Write-Step([string]$Message) { Write-Host "`n==> $Message" -ForegroundColor Cyan }

function Invoke-Git([string[]]$GitArgs) {
    & git -C $RepoRoot @GitArgs
    if ($LASTEXITCODE -ne 0) { throw "git $($GitArgs[0]) failed (exit $LASTEXITCODE)." }
}

function Confirm-Action([string]$Prompt, [string]$Expected) {
    $answer = Read-Host "$Prompt`nType '$Expected' to continue"
    if ($answer -cne $Expected) { throw 'Not confirmed; aborting.' }
}

function Get-Child($Node, [string]$Key) {
    if ($Node -is [System.Collections.IDictionary] -and $Node.Contains($Key)) { return $Node[$Key] }
    return $null
}

function Assert-UpdaterConfig([string]$ConfPath) {
    $conf = Get-Content -LiteralPath $ConfPath -Raw | ConvertFrom-Json -AsHashtable -Depth 20
    $problems = @()
    if ((Get-Child (Get-Child $conf 'bundle') 'createUpdaterArtifacts') -ne $true) {
        $problems += 'bundle.createUpdaterArtifacts must be true'
    }
    $updater = Get-Child (Get-Child $conf 'plugins') 'updater'
    $pubkey = Get-Child $updater 'pubkey'
    if ($pubkey -isnot [string] -or [string]::IsNullOrWhiteSpace($pubkey)) {
        $problems += 'plugins.updater.pubkey must be a non-empty string'
    }
    # Read directly: returning a one-element array from Get-Child would unroll it to a scalar.
    $endpoints = $null
    if ($updater -is [System.Collections.IDictionary] -and $updater.Contains('endpoints')) {
        $endpoints = $updater['endpoints']
    }
    if ($endpoints -isnot [System.Collections.IList] -or $endpoints.Count -eq 0) {
        $problems += 'plugins.updater.endpoints must be a non-empty array'
    } elseif (@($endpoints | Where-Object { $_ -isnot [string] -or $_ -notmatch '^https://\S+$' }).Count -gt 0) {
        $problems += 'plugins.updater.endpoints must all be non-empty https:// URLs'
    }
    if ($updater -is [System.Collections.IDictionary] -and $updater.Contains('dangerousInsecureTransportProtocol')) {
        $problems += 'plugins.updater.dangerousInsecureTransportProtocol must be absent'
    }
    if ($problems) {
        throw "tauri.conf.json is not updater-ready (P5.1 adds this):`n  - $($problems -join "`n  - ")"
    }
}

function Get-ReleaseFiles {
    # set-version -Check prints one "OK|MISMATCH <path> ..." line per version source.
    $lines = & (Join-Path $PSScriptRoot 'set-version.ps1') -Version $Version -Check -RepoRoot $RepoRoot *>&1 |
        ForEach-Object { "$_" }
    $paths = @($lines | ForEach-Object { if ($_ -match '^(?:OK|MISMATCH) (\S+)') { $Matches[1] -replace '\\', '/' } })
    if ($paths.Count -eq 0) { throw 'set-version.ps1 -Check reported no version sources.' }
    $paths + 'CHANGELOG.md'
}

function Move-ChangelogUnreleased([string]$Path, [string]$Date) {
    $raw = [IO.File]::ReadAllText($Path)
    $nl = if ($raw.Contains("`r`n")) { "`r`n" } else { "`n" }
    $text = $raw -replace "`r`n", "`n"

    $heading = [regex]::Match($text, '(?m)^## \[Unreleased\][^\n]*\n')
    if (-not $heading.Success) { throw "CHANGELOG.md has no '## [Unreleased]' heading." }
    $body = Get-ChangelogSection -ChangelogPath $Path -Version 'Unreleased'
    if ([string]::IsNullOrWhiteSpace($body)) { throw 'The [Unreleased] section of CHANGELOG.md is empty; nothing to release.' }

    $replacement = "## [Unreleased]`n`n---`n`n## [$Version] $EM_DASH $Date`n"
    $text = $text.Remove($heading.Index, $heading.Length).Insert($heading.Index, $replacement)

    $link = [regex]::Match($text, '(?m)^\[Unreleased\]: (?<base>.+?)/compare/[^\n]*$')
    if ($link.Success) {
        $base = $link.Groups['base'].Value
        $new = "[Unreleased]: $base/compare/$Tag...HEAD"
        if ($text -notmatch "(?m)^\[$([regex]::Escape($Version))\]: ") { $new += "`n[$Version]: $base/releases/tag/$Tag" }
        $text = $text.Remove($link.Index, $link.Length).Insert($link.Index, $new)
    }
    [IO.File]::WriteAllText($Path, ($text -replace "`n", $nl), [Text.UTF8Encoding]::new($false))
}

function Publish-Release {
    param ([string]$Branch, [string]$Dir, [string]$Notes)
    if ($DryRun) { throw 'Publish-Release must never run in a dry run.' }

    $repo = if ($env:GITHUB_REPOSITORY) { $env:GITHUB_REPOSITORY } else { 'GautamVhavle/Ground-Control' }

    Write-Step "Pushing $Branch and $Tag"
    Invoke-Git 'push', 'origin', $Branch
    Invoke-Git 'push', 'origin', $Tag

    Write-Step "Creating GitHub release $Tag"
    $installerName = Get-InstallerName $Version
    $assets = @(
        (Join-Path $Dir $installerName),
        (Join-Path $Dir "$installerName.sig"),
        (Join-Path $Dir 'latest.json')
    )
    if ($PortableZip) { $assets += (Resolve-Path -LiteralPath $PortableZip).Path }

    $notesFile = [IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($notesFile, $Notes, [Text.UTF8Encoding]::new($false))
        & gh release create $Tag @assets --repo $repo --title "Ground Control $Tag" --notes-file $notesFile
        if ($LASTEXITCODE -ne 0) { throw "gh release create failed (exit $LASTEXITCODE)." }
    } finally {
        Remove-Item -LiteralPath $notesFile -Force -ErrorAction SilentlyContinue
    }
}

try {
    # ---------------------------------------------------------------------------------------
    Write-Step 'Pre-flight checks'

    if ($SkipBuild -and -not $DryRun) { throw '-SkipBuild is only allowed together with -DryRun.' }
    if ($ArtifactDir -and -not ($DryRun -and $SkipBuild)) { throw '-ArtifactDir is only allowed with -DryRun -SkipBuild.' }
    if ($SkipUpdaterConfigCheck -and -not ($DryRun -and $SkipBuild)) { throw '-SkipUpdaterConfigCheck is only allowed with -DryRun -SkipBuild.' }
    if ($RepoRoot -and -not ($DryRun -and $SkipBuild)) { throw '-RepoRoot is a test hook allowed only with -DryRun -SkipBuild.' }
    if (-not $RepoRoot) { $RepoRoot = Split-Path $PSScriptRoot -Parent }
    $RepoRoot = (Resolve-Path -LiteralPath $RepoRoot).Path

    if (-not $DryRun) {
        if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
            throw 'GitHub CLI (gh) is required for publication. Install it from https://cli.github.com/ and run gh auth login.'
        }
        & gh auth status *> $null
        if ($LASTEXITCODE -ne 0) { throw 'Not signed in to GitHub CLI. Run gh auth login or set GH_TOKEN.' }
    }
    if (-not $env:TAURI_SIGNING_PRIVATE_KEY) {
        throw 'TAURI_SIGNING_PRIVATE_KEY is not set. The installer must be signed for the updater.'
    }
    if ($PortableZip -and -not (Test-Path -LiteralPath $PortableZip -PathType Leaf)) { throw "Portable zip not found: $PortableZip" }

    $confPath = Join-Path $RepoRoot 'apps/desktop/src-tauri/tauri.conf.json'
    if ($SkipUpdaterConfigCheck) {
        Write-Warning 'Skipping updater config assertions (-SkipUpdaterConfigCheck).'
    } else {
        Assert-UpdaterConfig $confPath
    }

    $dirty = & git -C $RepoRoot status --porcelain
    if ($LASTEXITCODE -ne 0) { throw "git status failed in $RepoRoot." }
    if ($dirty) { throw "Working tree is not clean. Commit or move changes first.`n$($dirty -join "`n")" }

    if (& git -C $RepoRoot tag --list $Tag) {
        if ($DryRun) { Write-Warning "Tag $Tag already exists (tolerated in a dry run)." }
        else { throw "Tag $Tag already exists." }
    }
    $branch = (& git -C $RepoRoot rev-parse --abbrev-ref HEAD).Trim()
    if ($branch -eq 'HEAD') { throw 'Detached HEAD: check out a branch first.' }

    Write-Host "  Version : $Version"
    Write-Host "  Tag     : $Tag"
    Write-Host "  Branch  : $branch"
    Write-Host "  Root    : $RepoRoot"
    Write-Host "  Mode    : $(if ($DryRun) { 'DRY RUN (no commit, tag, push or upload)' } else { 'PUBLISH' })"

    # ---------------------------------------------------------------------------------------
    Write-Step 'Snapshotting version files'
    $files = Get-ReleaseFiles
    foreach ($rel in $files) { $Snapshot[$rel] = [IO.File]::ReadAllBytes((Join-Path $RepoRoot $rel)) }
    Write-Host "  Saved $($Snapshot.Count) file(s): $($files -join ', ')"

    Write-Step "Bumping version to $Version"
    & (Join-Path $PSScriptRoot 'set-version.ps1') -Version $Version -RepoRoot $RepoRoot
    if ($LASTEXITCODE -ne 0) { throw 'set-version.ps1 failed.' }

    $unexpected = @(& git -C $RepoRoot status --porcelain | ForEach-Object { $_.Substring(3).Trim('"') } |
            Where-Object { -not $Snapshot.ContainsKey($_) })
    if ($unexpected) { throw "set-version.ps1 changed files outside the snapshot: $($unexpected -join ', ')" }

    Write-Step "Moving CHANGELOG [Unreleased] to [$Version]"
    $changelog = Join-Path $RepoRoot 'CHANGELOG.md'
    Move-ChangelogUnreleased -Path $changelog -Date (Get-Date -Format 'yyyy-MM-dd')
    $notes = Get-ChangelogSection -ChangelogPath $changelog -Version $Version
    Write-Host "  Release notes: $($notes.Length) characters"

    # ---------------------------------------------------------------------------------------
    $bundleDir = Join-Path $RepoRoot 'apps/desktop/src-tauri/target/release/bundle/msi'
    if (-not $ArtifactDir) { $ArtifactDir = $bundleDir }
    $buildStart = Get-Date

    if ($SkipBuild) {
        Write-Step "Skipping build; using artefacts in $ArtifactDir"
    } else {
        Write-Step 'Building signed MSI installer (this takes a long time)'
        Push-Location $RepoRoot
        try {
            & (Join-Path $PSScriptRoot 'build-installer.ps1') -PythonExe $PythonExe -BundleTarget msi
            if ($LASTEXITCODE -ne 0) { throw "build-installer.ps1 failed (exit $LASTEXITCODE)." }
        } finally {
            Pop-Location
        }
    }

    $installerName = Get-InstallerName $Version
    foreach ($name in $installerName, "$installerName.sig") {
        $p = Join-Path $ArtifactDir $name
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "Expected build artefact is missing: $p" }
        if (-not $SkipBuild -and (Get-Item -LiteralPath $p).LastWriteTime -lt $buildStart) {
            throw "Build artefact is stale (older than this build): $p"
        }
    }

    Write-Step 'Writing and validating latest.json'
    $manifestPath = Join-Path $ArtifactDir 'latest.json'
    & (Join-Path $PSScriptRoot 'new-update-manifest.ps1') -Version $Version -ArtifactDir $ArtifactDir `
        -ChangelogPath $changelog -OutFile $manifestPath
    if ($LASTEXITCODE -ne 0) { throw 'new-update-manifest.ps1 failed.' }
    & (Join-Path $PSScriptRoot 'new-update-manifest.ps1') -Validate -ManifestPath $manifestPath
    if ($LASTEXITCODE -ne 0) { throw 'latest.json failed validation.' }

    Write-Step 'Artefacts'
    foreach ($name in $installerName, "$installerName.sig", 'latest.json') {
        $item = Get-Item -LiteralPath (Join-Path $ArtifactDir $name)
        Write-Host ("  {0} ({1:N1} MB)" -f $item.FullName, ($item.Length / 1MB))
    }

    # ---------------------------------------------------------------------------------------
    if ($DryRun) {
        Write-Step 'Dry run complete'
        Write-Host "  [dry-run] would commit 'chore(release): $Tag' and tag $Tag"
        Write-Host "  [dry-run] would push $branch and $Tag, create the GitHub release and upload the 3 files"
        Write-Host '  Version files will now be restored; no network writes were made.'
    } else {
        Write-Step 'Commit and tag'
        Confirm-Action "Commit the version bump as 'chore(release): $Tag' and create tag $Tag locally?" $Version
        Invoke-Git (@('add', '--') + [string[]]@($Snapshot.Keys))
        Invoke-Git 'commit', '-m', "chore(release): $Tag"
        $Committed = $true
        Invoke-Git 'tag', '-a', $Tag, '-m', "Release $Tag"

        Write-Step 'Publish'
        Confirm-Action "Push '$branch' and '$Tag' to origin, create the release and upload the installer?" 'publish'
        Publish-Release -Branch $branch -Dir $ArtifactDir -Notes $notes
        Write-Host "`nRelease $Tag published." -ForegroundColor Green
    }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    $ExitCode = 1
} finally {
    if ($Snapshot.Count -gt 0 -and -not $Committed) {
        foreach ($rel in $Snapshot.Keys) { [IO.File]::WriteAllBytes((Join-Path $RepoRoot $rel), $Snapshot[$rel]) }
        Write-Host "Restored $($Snapshot.Count) file(s) to their original content."
        $left = @(& git -C $RepoRoot status --porcelain)
        if ($left.Count -gt 0) { Write-Warning "Working tree still has changes:`n$($left -join "`n")" }
    }
}
exit $ExitCode
