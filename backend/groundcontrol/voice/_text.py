"""Turn LLM output into text that sounds natural when spoken.

LLMs often answer with markdown, links and emoji even when asked not to. Spoken aloud these
become noise ("asterisk asterisk"), so they are stripped before synthesis. The displayed answer
is never changed; only the text sent to the voice engine is.
"""

from __future__ import annotations

import re
from typing import Final

CODE_PLACEHOLDER: Final = "I've put the code in the transcript."

_FENCED_CODE = re.compile(r"```.*?(?:```|$)", re.DOTALL)
_INLINE_CODE = re.compile(r"`([^`]*)`")
_MD_LINK = re.compile(r"\[([^\]]+)\]\((?:[^)]+)\)")
_URL = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE)
_LIST_MARKER = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+", re.MULTILINE)
_BLOCKQUOTE = re.compile(r"^\s*>\s?", re.MULTILINE)
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$", re.MULTILINE)
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|~~)(?=\S)(.+?)(?<=\S)\1")
_HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
_UNTERMINATED_LINE = re.compile(r"(?<=[^\s.!?:;,])[ \t]*\n+")
_EMOJI = re.compile(
    "["
    "\U0001f000-\U0001faff"  # symbols, pictographs, emoticons, transport, flags
    "\U00002600-\U000027bf"  # misc symbols and dingbats
    "\U0000fe0f\U0000200d"  # variation selector, zero-width joiner
    "]+"
)
_WHITESPACE = re.compile(r"\s+")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([.,!?;:])")


def strip_code_blocks(text: str) -> tuple[str, bool]:
    """Replace fenced code blocks with a space; return the text and whether any were found."""
    replaced, count = _FENCED_CODE.subn(" ", text)
    return replaced, count > 0


def normalise_for_speech(text: str, *, announce_code: bool = True) -> str:
    """Return *text* without markdown, links, emoji or HTML, collapsed to single spaces.

    Fenced code blocks are dropped; when *announce_code* is ``True`` and the text contained one,
    :data:`CODE_PLACEHOLDER` is appended so the listener knows to look at the transcript.
    """
    text, had_code = strip_code_blocks(text)
    text = _INLINE_CODE.sub(r"\1", text)
    text = _MD_LINK.sub(r"\1", text)
    text = _URL.sub("a link", text)
    text = _TABLE_RULE.sub(" ", text)
    text = _HEADING.sub("", text)
    text = _BLOCKQUOTE.sub("", text)
    text = _LIST_MARKER.sub("", text)
    text = _EMPHASIS.sub(r"\2", text)
    text = _HTML_TAG.sub(" ", text)
    text = text.replace("|", ", ")
    text = _EMOJI.sub("", text)
    # Lines without final punctuation (list items, headings) get a full stop so they are
    # spoken as separate phrases instead of running together.
    text = _UNTERMINATED_LINE.sub(". ", text.strip())
    text = _WHITESPACE.sub(" ", text).strip()
    text = _SPACE_BEFORE_PUNCT.sub(r"\1", text)
    if had_code and announce_code:
        text = f"{text} {CODE_PLACEHOLDER}".strip()
    return text
