#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Writes (or validates) the Tauri updater manifest `latest.json` for a Ground Control release.

.DESCRIPTION
    Generate mode (default) reads the signed MSI installer's `.sig` from -ArtifactDir and the
    `## [X.Y.Z]` section of CHANGELOG.md, and writes latest.json next to the installer:

        { version, notes, pub_date, platforms: { "windows-x86_64-msi": { signature, url } } }

    The download URL is `<base>/vX.Y.Z/GROUNDCONTROL_X.Y.Z_x64_en-US.msi`, where the base is the
    GitHub Releases download prefix in $UPDATE_RELEASES_BASE_URL below. The manifest itself is
    attached to the GitHub release as `latest.json` and served at the stable endpoint
    `https://github.com/GautamVhavle/Ground-Control/releases/latest/download/latest.json`.

    Validate mode (-Validate -ManifestPath <file>) checks an existing manifest against the schema
    and exits 1 listing every problem.

    The script is dot-sourceable: `. .\scripts\new-update-manifest.ps1` defines the functions
    (Get-ChangelogSection, Get-UpdateManifestUrl, New-UpdateManifest, Test-UpdateManifest)
    without running anything.

.PARAMETER Version
    Release version, `X.Y.Z` or `X.Y.Z-pre.N`.

.PARAMETER ArtifactDir
    Directory containing GROUNDCONTROL_<Version>_x64_en-US.msi and its .sig file.

.PARAMETER ChangelogPath
    CHANGELOG.md whose `## [<Version>]` section becomes the manifest notes.

.PARAMETER OutFile
    Output path. Defaults to <ArtifactDir>\latest.json.

.PARAMETER BaseUrl
    Releases base URL. Defaults to $UPDATE_RELEASES_BASE_URL.

.PARAMETER PubDate
    RFC 3339 publication timestamp. Defaults to the current UTC time.

.PARAMETER Validate
    Validate -ManifestPath instead of generating.

.PARAMETER ManifestPath
    Manifest to validate (Validate mode).

.EXAMPLE
    .\scripts\new-update-manifest.ps1 -Version 0.2.0 -ArtifactDir apps\desktop\src-tauri\target\release\bundle\msi

.EXAMPLE
    .\scripts\new-update-manifest.ps1 -Validate -ManifestPath .\latest.json
#>

[CmdletBinding()]
param (
    [string] $Version,
    [string] $ArtifactDir,
    [string] $ChangelogPath,
    [string] $OutFile,
    [string] $BaseUrl,
    [string] $PubDate,
    [switch] $Validate,
    [string] $ManifestPath
)

# GitHub Releases download prefix; must match plugins.updater.endpoints in tauri.conf.json.
$UPDATE_RELEASES_BASE_URL = 'https://github.com/GautamVhavle/Ground-Control/releases/download'
$UPDATE_PLATFORM_KEY      = 'windows-x86_64-msi'

$SEMVER_PATTERN  = '^\d+\.\d+\.\d+(-[0-9A-Za-z]+(\.[0-9A-Za-z]+)*)?$'
$RFC3339_PATTERN = '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$'

function Get-InstallerName([string]$Version) { "GROUNDCONTROL_${Version}_x64_en-US.msi" }

function Get-UpdateManifestUrl {
    <# Returns the single-file download URL of the installer for a version. #>
    param ([string]$Version, [string]$BaseUrl = $UPDATE_RELEASES_BASE_URL)
    "$($BaseUrl.TrimEnd('/'))/v$Version/$(Get-InstallerName $Version)"
}

function Get-ChangelogSection {
    <# Returns the trimmed body of the `## [Version]` section, or $null if absent. #>
    param ([string]$ChangelogPath, [string]$Version)
    $text = [IO.File]::ReadAllText($ChangelogPath) -replace "`r`n", "`n"
    $pattern = "(?m)^## \[$([regex]::Escape($Version))\][^\n]*\n([\s\S]*?)(?=^## \[|^\[[^\]]+\]: |\z)"
    $m = [regex]::Match($text, $pattern)
    if (-not $m.Success) { return $null }
    # Drop the horizontal rule that separates sections.
    ($m.Groups[1].Value -replace '(?m)^---\s*$', '').Trim()
}

function New-UpdateManifest {
    <# Builds the manifest object (ordered hashtable) from the signed artefacts. #>
    param (
        [string]$Version, [string]$ArtifactDir, [string]$ChangelogPath,
        [string]$BaseUrl = $UPDATE_RELEASES_BASE_URL, [string]$PubDate
    )
    if ($Version -notmatch $SEMVER_PATTERN) { throw "Version '$Version' is not semver (X.Y.Z or X.Y.Z-pre.N)." }

    $installer = Join-Path $ArtifactDir (Get-InstallerName $Version)
    $sigPath   = "$installer.sig"
    if (-not (Test-Path -LiteralPath $installer)) { throw "Installer not found: $installer" }
    if (-not (Test-Path -LiteralPath $sigPath))   { throw "Signature not found: $sigPath (was the build signed?)" }

    # The Tauri .sig is a base64 text file; keep it as one string without a trailing newline.
    $signature = [IO.File]::ReadAllText($sigPath).TrimEnd("`r", "`n")
    if ([string]::IsNullOrWhiteSpace($signature)) { throw "Signature file is empty: $sigPath" }

    $notes = Get-ChangelogSection -ChangelogPath $ChangelogPath -Version $Version
    if ($null -eq $notes) { throw "CHANGELOG.md has no '## [$Version]' section." }

    if (-not $PubDate) { $PubDate = [DateTime]::UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'") }

    [ordered]@{
        version  = $Version
        notes    = $notes
        pub_date = $PubDate
        platforms = [ordered]@{
            $UPDATE_PLATFORM_KEY = [ordered]@{
                signature = $signature
                url       = Get-UpdateManifestUrl -Version $Version -BaseUrl $BaseUrl
            }
        }
    }
}

function Get-JsonMember {
    param ([System.Text.Json.JsonElement]$Element, [string]$Name)
    if ($Element.ValueKind -ne [System.Text.Json.JsonValueKind]::Object) { return $null }
    foreach ($p in $Element.EnumerateObject()) {
        if ($p.Name -ceq $Name) { return $p.Value }
    }
    return $null
}

function Test-UpdateManifest {
    <# Returns an array of schema violations (empty when the manifest is valid). #>
    param ([string]$Path, [string]$BaseUrl = $UPDATE_RELEASES_BASE_URL)
    $errors = [System.Collections.Generic.List[string]]::new()
    $base = $BaseUrl.TrimEnd('/')

    if (-not (Test-Path -LiteralPath $Path)) { return @("Manifest not found: $Path") }
    try {
        $doc = [System.Text.Json.JsonDocument]::Parse([IO.File]::ReadAllText($Path))
    } catch {
        return @("Manifest is not valid JSON: $($_.Exception.Message)")
    }

    try {
        $root = $doc.RootElement
        $str = {
            param($el, $name)
            $v = Get-JsonMember $el $name
            if ($null -eq $v) { $errors.Add("missing key '$name'"); return $null }
            if ($v.ValueKind -ne [System.Text.Json.JsonValueKind]::String) { $errors.Add("key '$name' is not a string"); return $null }
            $v.GetString()
        }

        $version = & $str $root 'version'
        if ($null -ne $version -and $version -notmatch $SEMVER_PATTERN) { $errors.Add("version '$version' is not semver") }

        $null = & $str $root 'notes'

        $pubDate = & $str $root 'pub_date'
        if ($null -ne $pubDate) {
            $parsed = [DateTimeOffset]::MinValue
            $ok = [DateTimeOffset]::TryParse($pubDate, [Globalization.CultureInfo]::InvariantCulture,
                [Globalization.DateTimeStyles]::None, [ref]$parsed)
            if ($pubDate -notmatch $RFC3339_PATTERN -or -not $ok) { $errors.Add("pub_date '$pubDate' is not RFC 3339") }
        }

        $platforms = Get-JsonMember $root 'platforms'
        if ($null -eq $platforms) {
            $errors.Add("missing key 'platforms'")
        } else {
            if ($platforms.ValueKind -eq [System.Text.Json.JsonValueKind]::Object) {
                foreach ($platform in $platforms.EnumerateObject()) {
                    if ($platform.Name -cne $UPDATE_PLATFORM_KEY) {
                        $errors.Add("unexpected platform '$($platform.Name)'; this release manifest is MSI-only")
                    }
                }
            }
            $win = Get-JsonMember $platforms $UPDATE_PLATFORM_KEY
            if ($null -eq $win) {
                $errors.Add("missing key 'platforms.$UPDATE_PLATFORM_KEY'")
            } else {
                $sig = & $str $win 'signature'
                if ($null -ne $sig -and [string]::IsNullOrWhiteSpace($sig)) { $errors.Add('signature is empty') }
                $url = & $str $win 'url'
                if ($null -ne $url) {
                    if (-not $url.StartsWith("$base/")) {
                        $errors.Add("url '$url' does not start with '$base/'")
                    } elseif ($null -ne $version -and $version -match $SEMVER_PATTERN) {
                        $expected = Get-UpdateManifestUrl -Version $version -BaseUrl $base
                        if ($url -ne $expected) { $errors.Add("url '$url' does not match version (expected '$expected')") }
                    }
                }
            }
        }
    } finally {
        $doc.Dispose()
    }
    return $errors.ToArray()
}

if ($MyInvocation.InvocationName -eq '.') { return }

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if (-not $BaseUrl) { $BaseUrl = $UPDATE_RELEASES_BASE_URL }

if ($Validate) {
    if (-not $ManifestPath) { Write-Host 'ERROR: -Validate requires -ManifestPath.' -ForegroundColor Red; exit 1 }
    $problems = @(Test-UpdateManifest -Path $ManifestPath -BaseUrl $BaseUrl)
    if ($problems.Count -gt 0) {
        $problems | ForEach-Object { Write-Host "INVALID: $_" -ForegroundColor Red }
        exit 1
    }
    Write-Host "OK: $ManifestPath is a valid updater manifest."
    exit 0
}

foreach ($required in 'Version', 'ArtifactDir', 'ChangelogPath') {
    if (-not (Get-Variable $required -ValueOnly)) {
        Write-Host "ERROR: -$required is required." -ForegroundColor Red
        exit 1
    }
}
if (-not $OutFile) { $OutFile = Join-Path $ArtifactDir 'latest.json' }

try {
    $manifest = New-UpdateManifest -Version $Version -ArtifactDir $ArtifactDir -ChangelogPath $ChangelogPath `
        -BaseUrl $BaseUrl -PubDate $PubDate
    $json = $manifest | ConvertTo-Json -Depth 10
    [IO.File]::WriteAllText($OutFile, "$json`n", [Text.UTF8Encoding]::new($false))

    $problems = @(Test-UpdateManifest -Path $OutFile -BaseUrl $BaseUrl)
    if ($problems.Count -gt 0) {
        $problems | ForEach-Object { Write-Host "INVALID: $_" -ForegroundColor Red }
        exit 1
    }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
Write-Host "Wrote $OutFile"
exit 0
