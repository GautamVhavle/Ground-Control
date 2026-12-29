"""Unit tests for the voice worker entry point."""

from __future__ import annotations

import importlib.metadata
import io
import os
import sys
from typing import TYPE_CHECKING

import pytest
from loguru import logger

from groundcontrol_ipc import read_frame, write_frame
from groundcontrol_voice_worker import __main__ as worker_main
from groundcontrol_voice_worker.protocol import EVENT_HELLO, PROTOCOL_VERSION

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.unit


def test_parse_args() -> None:
    assert worker_main.parse_args([]).null_audio is False
    assert worker_main.parse_args(["--null-audio"]).null_audio is True


@pytest.fixture
def _restore_loguru() -> Iterator[None]:
    """configure_logging drops every handler; put a default one back afterwards."""
    yield
    logger.remove()
    logger.add(sys.stderr)


@pytest.mark.usefixtures("_restore_loguru")
def test_configure_logging_writes_to_stderr_only(capsys: pytest.CaptureFixture[str]) -> None:
    worker_main.configure_logging("debug")
    logger.debug("voice debug line")
    captured = capsys.readouterr()
    assert "voice debug line" in captured.err
    assert captured.out == ""


@pytest.mark.usefixtures("_restore_loguru")
def test_configure_logging_defaults_and_rejects_unknown(
    capsys: pytest.CaptureFixture[str],
) -> None:
    worker_main.configure_logging(None)
    logger.debug("hidden at info")
    worker_main.configure_logging("loud")
    logger.info("still works")
    err = capsys.readouterr().err
    assert "hidden at info" not in err
    assert "Unknown worker log level" in err
    assert "still works" in err


def test_claim_protocol_streams_redirects_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, int]] = []
    fake_file = io.BytesIO()

    def fake_dup(fd: int) -> int:
        calls.append(("dup", fd))
        return 99

    def fake_dup2(fd: int, fd2: int) -> None:
        calls.append(("dup2", fd * 10 + fd2))

    def fake_fdopen(fd: int, mode: str) -> io.BytesIO:
        calls.append(("fdopen", fd))
        assert mode == "wb"
        return fake_file

    monkeypatch.setattr(os, "dup", fake_dup)
    monkeypatch.setattr(os, "dup2", fake_dup2)
    monkeypatch.setattr(os, "fdopen", fake_fdopen)
    stderr = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stderr)
    monkeypatch.setattr(sys, "stdout", io.StringIO())

    _, outstream = worker_main.claim_protocol_streams()

    assert calls == [("dup", 1), ("fdopen", 99), ("dup2", 21)]
    assert outstream is fake_file
    assert sys.stdout is stderr


def test_version_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    assert worker_main._version("x") is None
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "9.9")
    assert worker_main._version("x") == "9.9"


@pytest.mark.parametrize("argv", [[], ["--null-audio"]])
def test_main_answers_hello(monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> None:
    inbuf = io.BytesIO()
    write_frame(inbuf, {"op": "hello"})
    inbuf.seek(0)
    outbuf = io.BytesIO()
    monkeypatch.setattr(worker_main, "claim_protocol_streams", lambda: (inbuf, outbuf))
    monkeypatch.setattr(worker_main, "configure_logging", lambda level: None)
    monkeypatch.setattr(worker_main, "_version", lambda name: None)

    assert worker_main.main(argv) == 0

    outbuf.seek(0)
    header, _ = read_frame(outbuf)
    assert header == {
        "event": EVENT_HELLO,
        "protocol": PROTOCOL_VERSION,
        "worker_version": "unknown",
        "ort_version": None,
    }
