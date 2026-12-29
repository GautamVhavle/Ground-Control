"""Unit tests for :mod:`groundcontrol.voice._text` (speech normalisation)."""

from __future__ import annotations

import pytest

from groundcontrol.voice._text import CODE_PLACEHOLDER, normalise_for_speech, strip_code_blocks

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Plain sentence.", "Plain sentence."),
        ("This is **bold** text.", "This is bold text."),
        ("This is __bold__ text.", "This is bold text."),
        ("This is *italic* text.", "This is italic text."),
        ("This is _italic_ text.", "This is italic text."),
        ("This is ~~struck~~ text.", "This is struck text."),
        ("# Heading\nBody text.", "Heading. Body text."),
        ("### Deep heading", "Deep heading"),
        ("> Quoted words.", "Quoted words."),
        ("- first\n- second\n- third", "first. second. third"),
        ("* one\n+ two", "one. two"),
        ("1. alpha\n2) beta", "alpha. beta"),
        ("• bullet point", "bullet point"),
        ("Run `pip install x` now.", "Run pip install x now."),
        ("See [the docs](https://example.com/docs) please.", "See the docs please."),
        ("Visit https://example.com/path?q=1 today.", "Visit a link today."),
        ("Visit www.example.com today.", "Visit a link today."),
        ("Great job 😀🎉 friend.", "Great job friend."),
        ("Sun ☀️ shines.", "Sun shines."),
        ("Line <b>bold</b> end.", "Line bold end."),
        ("Break<br/>here.", "Break here."),
        ("Hello , world !", "Hello, world!"),
        ("Spaced    out\t\ttext.", "Spaced out text."),
        ("Ends with colon:\nnext line.", "Ends with colon: next line."),
        ("Done.\nNext.", "Done. Next."),
        ("", ""),
        ("   ", ""),
    ],
)
def test_normalise_for_speech(raw: str, expected: str) -> None:
    """Markdown, links, emoji and HTML are removed and whitespace is collapsed."""
    assert normalise_for_speech(raw) == expected


def test_table_is_spoken_as_comma_separated_cells() -> None:
    """Table rules disappear and pipes become pauses."""
    result = normalise_for_speech("| a | b |\n|---|:---:|\n| 1 | 2 |")
    assert "-" not in result
    assert "|" not in result
    for cell in ("a", "b", "1", "2"):
        assert cell in result


def test_fenced_code_is_removed_and_announced() -> None:
    """A fenced block is replaced by the placeholder at the end."""
    result = normalise_for_speech("Here:\n```python\nprint('secret')\n```\nThat is all.")
    assert "secret" not in result
    assert result.endswith(CODE_PLACEHOLDER)
    assert result.startswith("Here:")
    assert "That is all." in result


def test_fenced_code_not_announced_when_disabled() -> None:
    """``announce_code=False`` drops the code without the placeholder."""
    result = normalise_for_speech("Here:\n```\nx = 1\n```\nBye.", announce_code=False)
    assert CODE_PLACEHOLDER not in result
    assert "x = 1" not in result
    assert result == "Here: Bye."


def test_only_code_yields_only_placeholder() -> None:
    """A code-only answer still tells the listener where to look."""
    assert normalise_for_speech("```\ncode\n```") == CODE_PLACEHOLDER


def test_unclosed_fence_drops_rest_of_text() -> None:
    """An unclosed fence swallows everything after it."""
    result = normalise_for_speech("Start. ```py\nnever spoken", announce_code=True)
    assert result == f"Start. {CODE_PLACEHOLDER}"


def test_placeholder_absent_without_code() -> None:
    """No code means no placeholder."""
    assert CODE_PLACEHOLDER not in normalise_for_speech("Just words.")


@pytest.mark.parametrize(
    ("raw", "expected_text", "expected_found"),
    [
        ("no code", "no code", False),
        ("a ```x``` b", "a   b", True),
        ("a ```x\ny``` b ```z``` c", "a   b   c", True),
        ("open ```fence", "open  ", True),
    ],
)
def test_strip_code_blocks(raw: str, expected_text: str, expected_found: bool) -> None:
    """Fenced blocks become a single space and are reported."""
    assert strip_code_blocks(raw) == (expected_text, expected_found)
