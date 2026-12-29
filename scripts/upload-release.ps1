#!/usr/bin/env pwsh
#requires -Version 7.0
<#
.SYNOPSIS
    Uploads one release asset to the Ground Control GitHub release.

.DESCRIPTION
    Uses the GitHub CLI (`gh`). Authenticate once with `gh auth login` or set GH_TOKEN in the
    environment. Existing assets with the same name are replaced (`--clobber`).

.PARAMETER FilePath
    File to upload.

.PARAMETER ReleaseTag
    Release tag to attach the asset to, e.g. "v0.2.0". The release must already exist.

.PARAMETER Repo
    GitHub repository in `owner/name` form. Defaults to $env:GITHUB_REPOSITORY or
    `GautamVhavle/Ground-Control`.

.PARAMETER DryRun
    Print what would be uploaded; perform no network calls.

.EXAMPLE
    .\scripts\upload-release.ps1 -FilePath .\latest.json -ReleaseTag v0.2.0
#>

[CmdletBinding()]
param (
    [Parameter(Mandatory)][string] $FilePath,
    [Parameter(Mandatory)][string] $ReleaseTag,
    [string] $Repo = '',
    [switch] $DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not $Repo) {
    $Repo = if ($env:GITHUB_REPOSITORY) { $env:GITHUB_REPOSITORY } else { 'GautamVhavle/Ground-Control' }
}
$file = Get-Item -LiteralPath $FilePath -ErrorAction Stop

if ($DryRun) {
    Write-Host "[dry-run] would upload $($file.Name) to GitHub release $ReleaseTag in $Repo"
    return
}

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw 'GitHub CLI (gh) is required. Install it from https://cli.github.com/ and run gh auth login.'
}
& gh auth status *> $null
if ($LASTEXITCODE -ne 0) { throw 'Not signed in to GitHub CLI. Run gh auth login or set GH_TOKEN.' }

Write-Host "Upload: $($file.Name) ($([math]::Round($file.Length / 1MB, 1)) MB) -> $Repo release $ReleaseTag"
& gh release upload $ReleaseTag $file.FullName --repo $Repo --clobber
if ($LASTEXITCODE -ne 0) { throw "gh release upload failed for $($file.Name) (exit $LASTEXITCODE)." }
Write-Host "  Uploaded $($file.Name)" -ForegroundColor Green
