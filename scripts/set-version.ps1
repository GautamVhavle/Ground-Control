<#
.SYNOPSIS
    Sets or verifies the Ground Control version across every file that carries it.

.DESCRIPTION
    Updates the version in seven places with targeted regex replacements that
    leave encoding, line endings and surrounding formatting untouched:

      package.json                                  top-level "version"
      apps/desktop/package.json                     top-level "version"
      apps/desktop/src-tauri/tauri.conf.json        top-level "version"
      apps/desktop/src-tauri/Cargo.toml             [package] version
      apps/desktop/src-tauri/Cargo.lock             the "groundcontrol" package entry
      backend/pyproject.toml                        [project] version
      backend/groundcontrol/__init__.py                __version__

    Each pattern must match exactly once per file; otherwise the script fails
    before writing anything. With -Check nothing is modified: one line per
    source is printed (OK or MISMATCH) and the exit code is 0 when all match,
    1 otherwise. Without -Check the files are rewritten, re-read and verified.

.PARAMETER Version
    Target version: X.Y.Z or X.Y.Z-pre.N (for example 0.2.0 or 0.2.0-dev.0).

.PARAMETER Check
    Verify only. Changes nothing and exits 1 if any source differs from -Version.

.PARAMETER RepoRoot
    Repository root. Defaults to the parent of this script's directory.
    Intended for testing against a copy of the tree.

.EXAMPLE
    .\scripts\set-version.ps1 -Version 0.2.0
    .\scripts\set-version.ps1 -Version 0.2.0 -Check
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Version,

    [switch]$Check,

    [Parameter(DontShow)]
    [string]$RepoRoot = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$VersionPattern = '^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[A-Za-z][0-9A-Za-z]*\.(0|[1-9]\d*))?$'

# Group 1 = text before the version, group 2 = the version, group 3 = closing quote.
$JsonTopLevel = '(?m)^(  "version"\s*:\s*")([^"\r\n]+)(")'
$Sources = @(
    @{ Path = 'package.json'; Pattern = $JsonTopLevel },
    @{ Path = 'apps/desktop/package.json'; Pattern = $JsonTopLevel },
    @{ Path = 'apps/desktop/src-tauri/tauri.conf.json'; Pattern = $JsonTopLevel },
    @{
        Path    = 'apps/desktop/src-tauri/Cargo.toml'
        Pattern = '(?m)^(\[package\]\r?\n(?:(?!\[)[^\r\n]*\r?\n)*?version\s*=\s*")([^"\r\n]+)(")'
    },
    @{
        Path    = 'apps/desktop/src-tauri/Cargo.lock'
        Pattern = '(?m)^(name = "groundcontrol"\r?\nversion = ")([^"\r\n]+)(")'
    },
    @{
        Path    = 'backend/pyproject.toml'
        Pattern = '(?m)^(\[project\]\r?\n(?:(?!\[)[^\r\n]*\r?\n)*?version\s*=\s*")([^"\r\n]+)(")'
    },
    @{ Path = 'backend/groundcontrol/__init__.py'; Pattern = '(?m)^(__version__\s*=\s*")([^"\r\n]+)(")' }
)

function Read-SourceFile {
    param([string]$FullPath)

    $bytes = [IO.File]::ReadAllBytes($FullPath)
    $hasBom = $bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF
    $encoding = New-Object Text.UTF8Encoding($hasBom, $true)
    return @{ Text = [IO.File]::ReadAllText($FullPath, $encoding); Encoding = $encoding }
}

function Get-SingleMatch {
    param([string]$Text, [string]$Pattern, [string]$Label)

    $found = [regex]::Matches($Text, $Pattern)
    if ($found.Count -ne 1) {
        throw "${Label}: version pattern matched $($found.Count) times (expected exactly 1)"
    }
    return $found[0]
}

function Test-Sources {
    param([string]$Root, [string]$Expected)

    $allOk = $true
    foreach ($source in $Sources) {
        $file = Read-SourceFile (Join-Path $Root $source.Path)
        $current = (Get-SingleMatch $file.Text $source.Pattern $source.Path).Groups[2].Value
        if ($current -eq $Expected) {
            Write-Host "OK $($source.Path) $current"
        }
        else {
            $allOk = $false
            Write-Host "MISMATCH $($source.Path) expected $Expected found $current"
        }
    }
    return [bool]$allOk
}

try {
    if ($Version -notmatch $VersionPattern) {
        throw "Invalid version '$Version'. Use X.Y.Z or X.Y.Z-pre.N (for example 0.2.0 or 0.2.0-dev.0)."
    }

    if (-not $RepoRoot) {
        $RepoRoot = Split-Path -Parent $PSScriptRoot
    }
    foreach ($source in $Sources) {
        if (-not (Test-Path -LiteralPath (Join-Path $RepoRoot $source.Path) -PathType Leaf)) {
            throw "Missing version source: $($source.Path) (root: $RepoRoot)"
        }
    }

    if (-not $Check) {
        $pending = @()
        foreach ($source in $Sources) {
            $full = Join-Path $RepoRoot $source.Path
            $file = Read-SourceFile $full
            $match = Get-SingleMatch $file.Text $source.Pattern $source.Path
            if ($match.Groups[2].Value -ne $Version) {
                $newText = [regex]::Replace($file.Text, $source.Pattern, ('${1}' + $Version + '${3}'))
                $pending += @{ Full = $full; Text = $newText; Encoding = $file.Encoding }
            }
        }
        foreach ($item in $pending) {
            [IO.File]::WriteAllText($item.Full, $item.Text, $item.Encoding)
        }
    }

    if (Test-Sources -Root $RepoRoot -Expected $Version) {
        exit 0
    }
    exit 1
}
catch {
    [Console]::Error.WriteLine("set-version: $($_.Exception.Message)")
    exit 1
}
