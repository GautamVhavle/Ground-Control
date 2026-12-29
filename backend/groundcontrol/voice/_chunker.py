"""Split a streaming LLM answer into chunks sized for gapless, low-latency speech.

The voice worker synthesises chunk *n+1* while chunk *n* plays. Kokoro runs at a real-time
factor of about 0.75-0.85 on a busy laptop CPU, so a chunk may be at most about 1/0.85 = 1.18-1.33
times longer than the previous one, or playback runs dry. Chunks therefore start short (fast
first audio) and each one may be at most 1.15 times the previous chunk (measured in spoken
characters), up to a cap. Cuts prefer sentence boundaries, then clause boundaries, then word
boundaries. Fenced code blocks are never spoken.
"""

from __future__ import annotations

import re
from typing import Final

from groundcontrol.voice._text import CODE_PLACEHOLDER, normalise_for_speech

FIRST_MIN_CHARS: Final = 16
FIRST_TARGET_CHARS: Final = 36
GROWTH: Final = 1.15
MAX_CHARS: Final = 220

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
        first_target_chars: int = FIRST_TARGET_CHARS,
        growth: float = GROWTH,
        max_chars: int = MAX_CHARS,
    ) -> None:
        """Create an empty chunker with the given size policy."""
        self._first_min = first_min_chars
        self._first_target = first_target_chars
        self._growth = growth
        self._max = max_chars
        self._buffer = ""
        self._index = 0
        self._last_len = 0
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

    def _target(self) -> int:
        """Size limit of the next chunk: relative to the previous chunk, so it never outgrows
        the audio that is already buffered."""
        if self._index == 0:
            return self._first_target
        base = max(self._first_target, self._last_len)
        return min(self._max, round(base * self._growth))

    def _min_len(self) -> int:
        return self._first_min if self._index == 0 else max(self._first_min, self._target() // 2)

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
        self._last_len = len(chunk)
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
        target = self._target()
        min_len = self._min_len()
        window = self._clause_window(target)
        bounds = self._sentence_bounds(usable)
        if final and usable_len == len(self._buffer):
            # The end of the answer is a sentence boundary even without trailing whitespace.
            bounds.append(len(usable.rstrip()))
        # The first chunk may end at a sentence boundary inside the look-ahead window, so a
        # short opening sentence is spoken whole instead of being split before its last word.
        limit = window if self._index == 0 else target
        fitting = [b for b in bounds if min_len <= b <= limit and _is_safe_cut(usable, b)]

        if self._index == 0 and fitting:
            return fitting[0]
        if len(usable) > target:
            if fitting:
                return fitting[-1]
            # Wait until the text runs past the look-ahead window, so the cut never depends on
            # how the text happened to be split into deltas.
            if final or len(usable) > window:
                return self._fallback_cut(usable, target, min_len, window)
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

    def _clause_window(self, target: int) -> int:
        """Only the first chunk may extend to a clause boundary past its target."""
        return round(target * 1.25) if self._index == 0 else target

    @staticmethod
    def _fallback_cut(text: str, target: int, min_len: int, window: int) -> int:
        """Cut at the last clause boundary, else the last space, else hard at *target*.

        A clause boundary may lie up to 25% past *target*: a natural pause is worth a slightly
        longer chunk, while a bare word boundary is not.
        """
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
