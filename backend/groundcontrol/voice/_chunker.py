"""Split a streaming LLM answer at complete sentence boundaries for natural speech.

The worker synthesises sentence *n+1* while sentence *n* plays. A normal sentence is never
split at a comma, semicolon, dash or space. Text without a boundary is capped at ``MAX_CHARS``
and only then falls back to clause, word, or hard boundaries. Fenced code is never spoken.
"""

from __future__ import annotations

import re
from typing import Final

from groundcontrol.voice._text import CODE_PLACEHOLDER, normalise_for_speech

FIRST_MIN_CHARS: Final = 16
MAX_CHARS: Final = 420

_SENTENCE_END = re.compile(r"[.!?…]+[\"')\]*_~]*(?=\s)|\n+")
_CLAUSE_END = re.compile(r"[,;:](?=\s)|\s[-\u2013-](?=\s)")
_CLOSED_FENCE = re.compile(r"```.*?```", re.DOTALL)
_INITIAL = re.compile(r"[a-z]\.")
_ABBREVIATIONS: Final[frozenset[str]] = frozenset(
    {
        "e.g.",
        "i.e.",
        "etc.",
        "vs.",
        "dr.",
        "mr.",
        "mrs.",
        "ms.",
        "prof.",
        "st.",
        "jr.",
        "sr.",
        "no.",
        "approx.",
        "fig.",
        "u.s.",
        "u.k.",
    }
)


class SentenceChunker:
    """Incremental chunker: feed LLM deltas, receive speakable chunks.

    Chunks are already normalised for speech (see :func:`normalise_for_speech`).
    """

    def __init__(
        self,
        *,
        first_min_chars: int = FIRST_MIN_CHARS,
        max_chars: int = MAX_CHARS,
    ) -> None:
        """Create an empty chunker with the given size policy."""
        self._first_min = first_min_chars
        self._max = max_chars
        self._buffer = ""
        self._index = 0
        self._code_seen = False

    @property
    def chunks_emitted(self) -> int:
        """Number of chunks returned so far."""
        return self._index

    def feed(self, delta: str) -> list[str]:
        """Append *delta* and return every chunk that is ready."""
        self._buffer += delta
        return self._drain(final=False)

    def flush(self) -> list[str]:
        """Return the remaining text as chunks; call once when the answer is complete."""
        chunks = self._drain(final=True)
        if self._code_seen:
            chunks.append(self._accept(CODE_PLACEHOLDER) or CODE_PLACEHOLDER)
            self._code_seen = False
        return chunks

    # ------------------------------------------------------------------

    def _min_len(self) -> int:
        # The opening chunk merges a tiny fragment such as "Sure!" with the next
        # sentence. Later sentences are emitted whole even when they are short.
        return self._first_min if self._index == 0 else 1

    def _drain(self, *, final: bool) -> list[str]:
        self._strip_closed_fences()
        # Whitespace between chunks (including the newline after a removed code fence) carries
        # no speech and must not count towards the next chunk's length.
        self._buffer = self._buffer.lstrip()
        chunks: list[str] = []
        while True:
            cut = self._next_cut(final=final)
            if cut is None:
                break
            raw, self._buffer = self._buffer[:cut], self._buffer[cut:].lstrip()
            chunk = self._accept(raw)
            if chunk:
                chunks.append(chunk)
        if final:
            self._buffer = ""
        return chunks

    def _accept(self, raw: str) -> str | None:
        chunk = normalise_for_speech(raw, announce_code=False)
        if not chunk:
            return None
        self._index += 1
        return chunk

    def _strip_closed_fences(self) -> None:
        stripped, count = _CLOSED_FENCE.subn("\n", self._buffer)
        if count:
            self._buffer = stripped.lstrip()
            self._code_seen = True

    def _usable_length(self, *, final: bool) -> int:
        """Length of the buffer prefix that may be spoken (stops before an open code fence)."""
        fence = self._buffer.find("```")
        if fence >= 0:
            if final:
                self._code_seen = True
            return fence
        if not final:
            # A trailing backtick run may be the start of a fence still being streamed.
            return len(self._buffer.rstrip("`"))
        return len(self._buffer)

    def _next_cut(self, *, final: bool) -> int | None:
        usable_len = self._usable_length(final=final)
        usable = self._buffer[:usable_len]
        if not usable.strip():
            return None
        min_len = self._min_len()
        bounds = self._sentence_bounds(usable)
        if final and usable_len == len(self._buffer):
            # The end of the answer is a sentence boundary even without trailing whitespace.
            bounds.append(len(usable.rstrip()))
        for boundary in bounds:
            if min_len <= boundary <= self._max and _is_safe_cut(usable, boundary):
                return boundary
        if len(usable) > self._max:
            return self._fallback_cut(usable, self._max, min_len, self._max)
        if final:
            return usable_len
        return None

    def _sentence_bounds(self, text: str) -> list[int]:
        bounds: list[int] = []
        for match in _SENTENCE_END.finditer(text):
            end = match.end()
            if match.group().startswith("\n"):
                bounds.append(end)
                continue
            words = text[:end].split()
            token = words[-1].lower().strip("\"')]") if words else ""
            if token in _ABBREVIATIONS or _INITIAL.fullmatch(token):
                continue
            bounds.append(end)
        return bounds

    @staticmethod
    def _fallback_cut(text: str, target: int, min_len: int, window: int) -> int:
        """Cut an overlong sentence at its last clause, word, or hard character limit."""
        clause_window = text[:window]
        clauses = [
            m.end()
            for m in _CLAUSE_END.finditer(clause_window)
            if m.end() >= min_len and _is_safe_cut(text, m.end())
        ]
        if clauses:
            return clauses[-1]
        spaces = [i for i, ch in enumerate(text[:target]) if ch == " " and i >= min_len]
        safe = [i for i in spaces if _is_safe_cut(text, i)]
        if safe:
            return safe[-1]
        return spaces[-1] if spaces else target


def _is_safe_cut(text: str, pos: int) -> bool:
    """``False`` when *pos* lies inside inline code, bold text or a markdown link."""
    prefix = text[:pos]
    if prefix.count("`") % 2 or prefix.count("**") % 2:
        return False
    opened = prefix.rfind("[")
    if opened == -1:
        return True
    tail = prefix[opened:]
    inside_label = "]" not in tail
    inside_url = "](" in tail and ")" not in tail[tail.index("](") + 2 :]
    return not (inside_label or inside_url)
