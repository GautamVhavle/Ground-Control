"""Ground Control voice worker: Kokoro-82M text-to-speech with gapless streaming playback.

Runs as a separate process (``python -m groundcontrol_voice_worker`` in development,
``ground-control-voice-worker.exe`` when frozen) and talks to the sidecar over stdin/stdout. It
contains the GPL-licensed phonemizer and espeak-ng, which must never be imported by the sidecar.
"""
