<#
.SYNOPSIS
    Generates the synthetic English dictation fixture (16 kHz mono PCM16 WAV + reference text).
.DESCRIPTION
    Synthesises speech with Windows SAPI (System.Speech), then converts it with the
    project .venv PyAV. Output: backend/tests/fixtures/audio/en_dictation_5s.{wav,txt}.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $RepoRoot '.venv\Scripts\python.exe'
$OutDir = Join-Path $RepoRoot 'backend\tests\fixtures\audio'
$OutWav = Join-Path $OutDir 'en_dictation_5s.wav'
$OutTxt = Join-Path $OutDir 'en_dictation_5s.txt'
$Sentence = 'Please send the quarterly report to the team before Friday afternoon.'

if (-not (Test-Path $Python)) { throw '.venv not found. Create the main venv first.' }
New-Item -ItemType Directory -Force $OutDir | Out-Null

Add-Type -AssemblyName System.Speech
$raw = Join-Path ([System.IO.Path]::GetTempPath()) ("sapi-{0}.wav" -f [guid]::NewGuid())
try {
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    try {
        $synth.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::NotSet, [System.Speech.Synthesis.VoiceAge]::NotSet, 0,
            [System.Globalization.CultureInfo]::GetCultureInfo('en-US'))
        $synth.SetOutputToWaveFile($raw)
        $synth.Speak($Sentence)
    } finally {
        $synth.Dispose()
    }

    $convert = @'
import sys
import av
src, dst = sys.argv[1], sys.argv[2]
with av.open(src) as inp, av.open(dst, "w", format="wav") as out:
    stream = out.add_stream("pcm_s16le", rate=16000, layout="mono")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    def mux(frames):
        for frame in frames:
            for packet in stream.encode(frame):
                out.mux(packet)
    for frame in inp.decode(audio=0):
        mux(resampler.resample(frame))
    mux(resampler.resample(None))
    for packet in stream.encode(None):
        out.mux(packet)
'@
    $convert | & $Python - $raw $OutWav
    if ($LASTEXITCODE -ne 0) { throw "PyAV conversion failed with exit code $LASTEXITCODE" }
} finally {
    if (Test-Path $raw) { Remove-Item $raw -Force }
}

[System.IO.File]::WriteAllText($OutTxt, "$Sentence`n", [System.Text.Encoding]::ASCII)
Write-Output "Wrote $OutWav ($((Get-Item $OutWav).Length) bytes)"
