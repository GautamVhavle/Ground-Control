"""Prompts and output hygiene for the small on-device correction model.

Tiny instruct models follow short, direct instructions best. Built-in mode prompts live
in settings so they can be edited, while this module provides the shared system prompt,
fallbacks and strict output cleaning that protects the raw transcript from runaway or
decorated generations.
"""

from __future__ import annotations

import re
from typing import Final

from groundcontrol.config.settings import ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID, _default_modes

#: Modes that need the general LLM (agent answers, open-ended questions).
GENERAL_LLM_MODE_IDS: Final[frozenset[str]] = frozenset({ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID})

SYSTEM_PROMPT: Final = (
    "Edit dictated text as instructed. Keep all meaning. Output only the final text, "
    "with no commentary, labels, quotes or markdown."
)

_BUILTIN_PROMPTS: Final[dict[str, str]] = {
    mode.id: mode.prompt_template for mode in _default_modes()
}

_FALLBACK_PROMPTS: Final[dict[str, str]] = {
    "default": _BUILTIN_PROMPTS["default"],
    "professional": _BUILTIN_PROMPTS["professional"],
    "friendly": _BUILTIN_PROMPTS["friendly"],
    "casual": _BUILTIN_PROMPTS["casual"],
    "technical": _BUILTIN_PROMPTS["technical"],
}

_CODE_FENCE_RE: Final = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")
_PREAMBLE_RE: Final = re.compile(
    r"^(?:(?:sure|certainly|of course)[!,]?\s+)?"
    r"(?:here(?:'s| is| are)\b[^\n:]*[:\-]\s*|i(?:'d| would) be happy to help\b[^\n:]*[:\-]\s*)",
    re.IGNORECASE,
)
_LABEL_RE: Final = re.compile(
    r"^(?:cleaned|corrected|rewritten|final|output|result|text|answer)\s*:\s*",
    re.IGNORECASE,
)
_REFUSAL_RE: Final = re.compile(
    r"^(?:i'?m sorry[,\s]+i can(?:'t|not)|i can(?:'t|not) (?:provide|help|assist|comply|do that)|"
    r"as an ai\b|sure,? i(?:'ll| will) do my best|"
    r"here(?:'s| is) the (?:revised|rewritten|cleaned|corrected))",
    re.IGNORECASE,
)
_FILLER_PATTERN: Final = r"(?:u+m+|u+h+m*|u+h+|a+h+|h+a{2,}|e+r+m?|e+h+m*|h+m+|m+h*m+)"
_LEADING_FILLER_RE: Final = re.compile(
    rf"^(?:(?:{_FILLER_PATTERN}|basically|so basically|okay so|ok so|you know)\b[\s,]+)+",
    re.IGNORECASE,
)
_QUOTE_PAIRS: Final[tuple[tuple[str, str], ...]] = (
    ('"', '"'),
    ("“", "”"),
    ("'", "'"),
    ("‘", "’"),
)

_EXPLICIT_MARKER_RE: Final = re.compile(
    r"\b(?:no\s*,?\s*wait|wait\s*,?\s*no|sorry\s*[,.]?\s*i\s+mean(?:t)?"
    r"|actually\s*,?\s*wait)\b",
    re.IGNORECASE,
)
_TRAILING_SEPARATOR_RE: Final = re.compile(r"(?:,\s*|\s+)\Z")
_NOT_TOKEN_RE: Final = re.compile(r"\bnot\b", re.IGNORECASE)
_WORD_TOKEN_RE: Final = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?")
_PREPOSITIONS: Final[frozenset[str]] = frozenset(
    {"to", "at", "on", "in", "for", "with", "by", "from", "of", "about", "into", "onto"}
)
_DETERMINERS: Final[frozenset[str]] = frozenset(
    {
        "the",
        "a",
        "an",
        "my",
        "our",
        "your",
        "their",
        "his",
        "her",
        "its",
        "this",
        "that",
        "these",
        "those",
    }
)
_BOUNDARY_WORDS: Final[frozenset[str]] = frozenset(
    {
        "in",
        "on",
        "at",
        "by",
        "for",
        "with",
        "from",
        "to",
        "because",
        "and",
        "but",
        "or",
        "so",
        "then",
        "when",
        "while",
        "before",
        "after",
        "until",
        "if",
        "that",
        "which",
        "who",
        "where",
        "about",
        "into",
        "onto",
    }
)
_NUMBER_WORDS: Final[frozenset[str]] = frozenset(
    {
        "zero",
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "eleven",
        "twelve",
        "thirteen",
        "fourteen",
        "fifteen",
        "sixteen",
        "seventeen",
        "eighteen",
        "nineteen",
        "twenty",
        "thirty",
        "forty",
        "fifty",
        "sixty",
        "seventy",
        "eighty",
        "ninety",
        "hundred",
        "thousand",
        "half",
        "quarter",
    }
)
_UNIT_WORDS: Final[frozenset[str]] = frozenset(
    {
        "am",
        "pm",
        "oclock",
        "percent",
        "dollars",
        "bucks",
        "minutes",
        "hours",
        "days",
        "weeks",
        "months",
    }
)

_COMMA_FILLER_RE: Final = re.compile(rf"(?i)\s*,\s*{_FILLER_PATTERN}(?!\w)[,\s]*")
_FILLER_WORD_RE: Final = re.compile(rf"(?i)(?<!\w){_FILLER_PATTERN}(?!\w)[,\s]*")
_REPEATED_WORD_RE: Final = re.compile(r"\b([A-Za-z]+(?:['’][A-Za-z]+)?)(?:\s+\1\b)+", re.IGNORECASE)
_RESTART_REPEAT_WORDS: Final = frozenset(
    {
        "the",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "to",
        "of",
        "and",
        "this",
        "i",
        "we",
        "you",
        "they",
        "it",
        "in",
        "on",
        "for",
        "with",
        "will",
        "can",
        "around",
        "about",
    }
)
_PRONOUN_RESTART_RE: Final = re.compile(r"\b(?:we|you|they|he|she)\s+(I)\b", re.IGNORECASE)
_TIME_ABBREVIATION_RE: Final = re.compile(r"\b([ap])\s*\.\s*m\s*\.?", re.IGNORECASE)
_GREETING_RE: Final = re.compile(r"^(hey|okay|ok)(?:\s+|$)", re.IGNORECASE)
_LEADING_DISCOURSE_RE: Final = re.compile(r"^(?:so|well|basically)\b[,\s]+", re.IGNORECASE)
_QUESTION_START_RE: Final = re.compile(
    r"^(?:(?:hey|hi|hello|okay|ok),?\s+)?(?:can|could|would|will|do|does|did|is|are|"
    r"was|were|have|has|should|who|what|when|where|why|how)\b",
    re.IGNORECASE,
)
_NUMBER_WORDS_TO_DIGITS: Final[dict[str, str]] = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
}
_TIME_NUMBER_RE: Final = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+"
    r"(?=(?:a\.?m\.?|p\.?m\.?|o['’]?clock)\b)",
    re.IGNORECASE,
)
_SPOKEN_TIME_VALUE_RE: Final = re.compile(
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d{1,2})\b",
    re.IGNORECASE,
)
_SPOKEN_TIME_UNIT_RE: Final = re.compile(
    r"\b(?:o['’]?clock|[ap]\.?m\.?)\b",
    re.IGNORECASE,
)
_NUMERIC_TIME_RESTATEMENT_RE: Final = re.compile(
    r"(?P<lead>(?:^|(?<=[.!?])\s+))"
    r"(?:(?:uh+|um+|ah+|er+)\b[\s,]*)?"
    r"(?:(?:okay|ok)\b[\s,]*)?"
    r"not\s+(?P<wrong>one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d{1,2})\b"
    r"(?:\s+(?P<wrong_unit>o['’]?clock|[ap]\.?m\.?))?[.!?]\s*"
    r"(?:actually|wait)\b(?P<rest>[^.!?]*)[.!?]",
    re.IGNORECASE,
)
_CAPITALIZED_WORDS: Final = {
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
}
_NOT_COMMA_AT_RE: Final = re.compile(
    r"not\s+(?P<wrong>[^,.;]+?)\s*,\s*(?P<right>[^.!?]+?)(?P<end>[.!?])",
    re.IGNORECASE,
)
_NOT_AROUND_AT_RE: Final = re.compile(
    r"not\s+(?P<wrong>[^,.]+?)\s+(?P<right>around\s+[^.!?]+?)(?P<end>[.!?])",
    re.IGNORECASE,
)
_TRAILING_DISCOURSE_RE: Final = re.compile(
    r"(?:[.!?]\s+)?(?:no|okay|ok|actually)\s*,?\s*\Z", re.IGNORECASE
)
_REPEATED_TIME_CONFIRM_RE: Final = re.compile(
    r"\b(?P<time>\d{1,2}\s*[ap]m)\s*[.!?]?\s*(?:okay|ok|alright)[, ]+(?P=time)\b",
    re.IGNORECASE,
)
_NUMBER_WORD_PATTERN: Final = r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_CLOCK_VALUE_PATTERN: Final = (
    rf"(?:(?:{_NUMBER_WORD_PATTERN}|\d{{1,2}}(?::\d{{2}})?)"
    r"\s*(?:o['’]?clock|[ap]\.?m\.?)|noon|midnight)"
)
_LEADING_CLOCK_RE: Final = re.compile(rf"(?P<clock>{_CLOCK_VALUE_PATTERN})\b", re.IGNORECASE)
_TRAILING_CLOCK_RE: Final = re.compile(rf"(?P<clock>{_CLOCK_VALUE_PATTERN})\s*$", re.IGNORECASE)
_FULL_CLOCK_RE: Final = re.compile(rf"(?:{_CLOCK_VALUE_PATTERN})\Z", re.IGNORECASE)
_CORRECTION_CUE_RE: Final = re.compile(
    rf"(?P<cue>(?<!\w)(?:(?:{_FILLER_PATTERN}|oh|well)\s*,?\s+)*"
    r"(?:(?:no\s*,?\s*)?sorry"
    r"(?:\s*,?\s*(?:i\s+mean(?:t)?|make\s+that))?"
    r"|no\s*,?\s*(?:wait|i\s+mean(?:t)?)"
    r"|wait\s*,?\s*no"
    r"|i\s+mean(?:t)?"
    r"|or\s+rather"
    r"|actually(?:\s*,?\s*wait)?"
    r"|correction"
    r"|make\s+that"
    r"|no))\b\.?",
    re.IGNORECASE,
)
_TOKEN_RE: Final = re.compile(
    r"(?:[A-Za-z]+\d+[A-Za-z0-9]*|\d+[A-Za-z]+[A-Za-z0-9]*"
    r"|[A-Za-z]+(?:['’][A-Za-z]+)?|\d+(?:[.,]\d+)*)"
)
_PADDING_RE: Final = re.compile(r"[\s,;:]+")
_CORRECTION_FILLER_RE: Final = re.compile(rf"(?:{_FILLER_PATTERN}|oh|well)\b[\s,]*", re.IGNORECASE)
_TAIL_TAG_RE: Final = re.compile(
    r"\s*,?\s*(?:(?P<tag>okay|ok|right|alright)\b)?\s*(?P<punct>[.!?])?\s*$",
    re.IGNORECASE,
)
_TRAILING_SPOKEN_TAG_RE: Final = re.compile(
    r"(?:^|,\s*)(?P<tag>okay|ok|right|alright)\b\s*(?P<punct>[.!?])?\s*$",
    re.IGNORECASE,
)
_INDIRECT_QUESTION_RE: Final = re.compile(
    r"(?P<lead>\b(?:know|knows|knew|wonder|wondered|ask|asked|tell\s+me)\b[^.!?]*?)"
    r"\b(?P<question>what(?:\s+time)?|where|when|why|how|who)\s+"
    r"(?P<auxiliary>are|is|was|were|can|could|would|will|should)\s+"
    r"(?P<subject>(?:the|these|those|my|our|your|his|her|its)\s+[A-Za-z]+"
    r"|we|you|they|he|she|it|i|this|that)\b",
    re.IGNORECASE,
)
_REPLACEMENT_STOPWORDS: Final = frozenset(
    {
        "a",
        "am",
        "an",
        "and",
        "are",
        "at",
        "be",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "he",
        "her",
        "him",
        "his",
        "i",
        "in",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "pm",
        "oclock",
        "she",
        "should",
        "so",
        "that",
        "the",
        "their",
        "them",
        "they",
        "this",
        "to",
        "us",
        "was",
        "we",
        "were",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)
_REPLACEMENT_LEAD_WORDS: Final = _REPLACEMENT_STOPWORDS | frozenset(
    {
        "call",
        "called",
        "change",
        "choose",
        "liked",
        "make",
        "meant",
        "means",
        "meet",
        "move",
        "named",
        "need",
        "needs",
        "pick",
        "prefer",
        "said",
        "say",
        "says",
        "send",
        "set",
        "spell",
        "use",
        "want",
        "wants",
    }
)
_TONE_MODES: Final = frozenset({"professional", "friendly", "casual", "technical"})
_PLACEHOLDER_RE: Final = re.compile(
    r"[\[\]{}]|\b(?:recipient|your name|position|company name)\b", re.IGNORECASE
)
_NUMBER_TOKEN_RE: Final = re.compile(r"\b\d+(?:[.,:]\d+)*%?\b")
_PROPER_TOKEN_RE: Final = re.compile(r"\b(?:[A-Z]{2,}|[A-Za-z]+[A-Z][A-Za-z]*)\b")
_CONTENT_STOPWORDS: Final = frozenset(
    {
        "the",
        "a",
        "an",
        "and",
        "or",
        "but",
        "to",
        "of",
        "in",
        "on",
        "at",
        "for",
        "from",
        "with",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "am",
        "i",
        "you",
        "we",
        "they",
        "he",
        "she",
        "it",
        "me",
        "my",
        "our",
        "your",
        "this",
        "that",
        "these",
        "those",
        "can",
        "could",
        "would",
        "should",
        "will",
        "please",
        "have",
        "has",
        "had",
        "do",
        "does",
        "did",
        "as",
        "if",
        "then",
        "so",
        "too",
        "very",
    }
)


def _dedupe_restarts(text: str) -> str:
    """Collapse accidental repeated function words without deleting emphasis."""

    def replace(match: re.Match[str]) -> str:
        word = match.group(1)
        return word if word.lower() in _RESTART_REPEAT_WORDS else match.group(0)

    return _REPEATED_WORD_RE.sub(replace, text)


def _normalize_spoken_time_abbreviations(text: str) -> str:
    return _TIME_ABBREVIATION_RE.sub(lambda m: f"{m.group(1).lower()}m", text)


def _resolve_numeric_time_restatements(text: str) -> str:
    """Resolve explicit numeric/time restatements such as ``not seven ... actually eight``."""
    match = _NUMERIC_TIME_RESTATEMENT_RE.search(text)
    if match is None:
        return text
    rest = match.group("rest")
    right = _SPOKEN_TIME_VALUE_RE.search(rest)
    if right is None or right.group(0).lower() == match.group("wrong").lower():
        return text
    right_unit_match = _SPOKEN_TIME_UNIT_RE.search(rest, right.end())
    right_phrase = right.group(0)
    if right_unit_match is not None:
        right_phrase = f"{right_phrase} {right_unit_match.group(0).replace(' ', '')}"

    prefix = text[: match.start()].rstrip()
    wrong = match.group("wrong")
    wrong_pattern = re.compile(rf"\b{re.escape(wrong)}\b(?:\s+\S+)?", re.IGNORECASE)
    matches = list(wrong_pattern.finditer(prefix))
    if not matches:
        return text
    last = matches[-1]
    prefix = f"{prefix[: last.start()]}{right_phrase}{prefix[last.end() :]}"
    tail = text[match.end() :].lstrip()
    return f"{prefix.rstrip()} {tail}".strip()


def _tone_output_is_faithful(source: str, output: str, mode_id: str) -> bool:
    """Reject common small-model tone failures: invented framing, lost facts or placeholders."""
    if mode_id not in _TONE_MODES:
        return True
    if _PLACEHOLDER_RE.search(output) and not _PLACEHOLDER_RE.search(source):
        return False
    if mode_id == "professional":
        invented_email = re.search(
            r"\b(?:dear\s+\w|sincerely|best regards|kind regards)\b", output, re.I
        )
        source_email = re.search(r"\b(?:dear|sincerely|regards)\b", source, re.I)
        if invented_email and not source_email:
            return False
    out_lower = output.lower()
    if any(number not in output for number in _NUMBER_TOKEN_RE.findall(source)):
        return False
    for token in _PROPER_TOKEN_RE.findall(source):
        if token.lower() not in out_lower:
            return False
    source_content = {
        token.lower()
        for token in _WORD_TOKEN_RE.findall(source)
        if len(token) > 2 and token.lower() not in _CONTENT_STOPWORDS
    }
    if len(source_content) >= 3:
        out_tokens = {token.lower() for token in _WORD_TOKEN_RE.findall(output)}
        if len(source_content & out_tokens) / len(source_content) < 0.6:
            return False
    return True


def _normalize_clock_display(match: re.Match[str]) -> str:
    unit = "o'clock" if match.group(2).lower().startswith("o") else match.group(2).lower()
    return f"{match.group(1)} {unit}"


def fast_default_polish(text: str) -> str:
    """Apply high-confidence cleanup for Default mode without model latency.

    Only unambiguous mechanics are handled here: spoken self-corrections, fillers,
    repeated words, time numbers, common names and sentence punctuation. Default mode
    is deterministic; tone changes and open-ended rewriting use the selected model.
    """
    out = resolve_spoken_corrections(text.strip())
    if not out:
        return out
    out = _normalize_spoken_time_abbreviations(out)
    out = _COMMA_FILLER_RE.sub(" ", out)
    out = _FILLER_WORD_RE.sub("", out)
    out = re.sub(r"^[\s,.;:!?]+", "", out)
    out = _LEADING_DISCOURSE_RE.sub("", out.strip())
    out = _dedupe_restarts(out)
    out = _resolve_indirect_questions(out)
    out = _REPEATED_TIME_CONFIRM_RE.sub(lambda m: f"{m.group('time')}.", out)
    out = _PRONOUN_RESTART_RE.sub("I", out)
    out = re.sub(r"\s+", " ", out).strip()
    out = re.sub(r",\s*([,.;:?!])", r"\1", out)
    out = re.sub(r"\s+([,.;:?!])", r"\1", out).strip(" ,")

    out = _TIME_NUMBER_RE.sub(
        lambda m: f"{_NUMBER_WORDS_TO_DIGITS.get(m.group(1).lower(), m.group(1))} ", out
    )
    out = re.sub(
        r"\b(\d{1,2}(?::\d{2})?)\s*(am|pm|o['’]?clock)\b",
        _normalize_clock_display,
        out,
        flags=re.IGNORECASE,
    )

    out = re.sub(r"\bi\b", "I", out)
    out = re.sub(r"\bi([’'])", lambda m: f"I{m.group(1)}", out)
    out = re.sub(
        r"\b([A-Za-z]+)\b",
        lambda m: (
            m.group(0).capitalize() if m.group(0).lower() in _CAPITALIZED_WORDS else m.group(0)
        ),
        out,
    )
    out = _GREETING_RE.sub(lambda m: f"{m.group(1).capitalize()}, ", out)
    out = re.sub(
        r"(^|[.!?]\s+)([a-z])",
        lambda m: f"{m.group(1)}{m.group(2).upper()}",
        out,
    )
    out = out.strip()
    if not out:
        return out
    if out[-1] not in ".!?":
        out += "?" if _QUESTION_START_RE.match(out) else "."
    return out


def resolve_spoken_corrections(text: str) -> str:
    """Resolve explicit spoken self-corrections such as "X, no wait, Y".

    Tiny language models can drop the corrected words while keeping the wrong ones.
    This conservative pre-pass rewrites the common, syntactically clear cases before
    the model sees the transcript. Ambiguous corrections are left untouched for the
    model to handle, so the pass never invents or drops content it cannot align.
    """
    current = _normalize_spoken_time_abbreviations(text)
    current = _resolve_spoken_time_corrections(current)
    current = _resolve_word_replacements(current)
    current = _resolve_numeric_time_restatements(current)
    for _ in range(3):
        marker = _resolve_explicit_marker_correction(current)
        if marker is not None:
            current = marker
            continue

        replaced = _resolve_not_correction(current)
        if replaced is None:
            break
        current = replaced
    return current


def _clock_identity(value: str) -> str:
    normalized = value.strip().lower().replace("’", "'")
    if normalized in {"noon", "midnight"}:
        return normalized
    match = re.fullmatch(
        rf"(?P<number>{_NUMBER_WORD_PATTERN}|\d{{1,2}}(?::\d{{2}})?)"
        r"\s*(?P<unit>o'?clock|[ap]\.?m\.?)",
        normalized,
    )
    if match is None:
        return " ".join(normalized.split())
    number = _NUMBER_WORDS_TO_DIGITS.get(match.group("number"), match.group("number"))
    unit = match.group("unit").replace(".", "").replace("'", "")
    return f"{number} {'oclock' if unit.startswith('o') else unit}"


def _is_number_token(token: str) -> bool:
    lowered = token.lower()
    return lowered in _NUMBER_WORDS or lowered in _NUMBER_WORDS_TO_DIGITS or token.isdigit()


def _skip_correction_padding(text: str, position: int) -> int:
    """Skip punctuation and spoken fillers between a cue and its replacement."""
    while position < len(text):
        padding = _PADDING_RE.match(text, position)
        if padding is not None:
            position = padding.end()
        filler = _CORRECTION_FILLER_RE.match(text, position)
        if filler is not None:
            position = filler.end()
            continue
        break
    return position


def _content_tokens(text: str) -> set[str]:
    ignored = {"okay", "ok", "right", "alright"}
    return {
        token.lower()
        for token in _TOKEN_RE.findall(text)
        if len(token) > 1 and token.lower() not in ignored
    }


def _is_redundant_restatement(body: str, prefix: str) -> bool:
    body_tokens = _content_tokens(body)
    return not body_tokens or body_tokens <= _content_tokens(prefix)


def _render_correction_tail(
    prefix: str,
    tail: str,
    *,
    clock: bool,
    wrong: str,
    right: str,
    allow_continuation: bool,
) -> str | None:
    """Keep only text that can safely follow a resolved correction."""
    terminal = _TAIL_TAG_RE.fullmatch(tail)
    if terminal is not None:
        tag = terminal.group("tag")
        punctuation = terminal.group("punct") or ""
        if tag:
            return f"{prefix}, {tag}{punctuation}"
        return f"{prefix}{punctuation}"

    retraction = re.match(r"^\s*,\s*(?:not|instead\s+of)\s+", tail, re.IGNORECASE)
    if retraction is not None:
        position = retraction.end()
        if clock:
            echoed = _LEADING_CLOCK_RE.match(tail, position)
            matches_wrong = echoed is not None and _clock_identity(echoed.group("clock")) == wrong
            end = echoed.end() if echoed is not None else position
        else:
            echoed = re.match(re.escape(wrong) + r"\b", tail[position:], re.IGNORECASE)
            matches_wrong = echoed is not None
            end = position + echoed.end() if echoed is not None else position
        if matches_wrong:
            remainder = tail[end:].rstrip()
            if not remainder:
                return prefix
            if re.fullmatch(r"[.!?]", remainder):
                return f"{prefix}{remainder}"
            if remainder.startswith(","):
                return f"{prefix}{remainder}"

    sentence = re.match(r"^\s*(?P<punct>[.!?])\s*(?P<rest>.+?)\s*$", tail, re.DOTALL)
    if sentence is not None:
        punctuation = sentence.group("punct")
        rest = sentence.group("rest")
        if clock:
            repeated = _LEADING_CLOCK_RE.match(rest)
            if repeated is not None and _clock_identity(repeated.group("clock")) == right:
                after_repeat = rest[repeated.end() :].lstrip()
                tag = _TRAILING_SPOKEN_TAG_RE.search(after_repeat)
                body = after_repeat[: tag.start()] if tag is not None else after_repeat
                if _is_redundant_restatement(body, prefix):
                    if tag is None:
                        return f"{prefix}{punctuation}"
                    tag_punctuation = tag.group("punct") or punctuation
                    return f"{prefix}, {tag.group('tag')}{tag_punctuation}"
        return f"{prefix}{punctuation} {rest}"

    if allow_continuation:
        continuation = re.match(r"^\s*,\s*(?P<rest>.+?)\s*$", tail, re.DOTALL)
        if continuation is not None:
            return f"{prefix}, {continuation.group('rest')}"
    return None


def _resolve_spoken_time_corrections(text: str) -> str:
    """Replace explicit clock self-corrections without leaving both times behind."""
    for _ in range(3):
        replacement: str | None = None
        for cue in _CORRECTION_CUE_RE.finditer(text):
            prefix_core = text[: cue.start()].rstrip(" \t\r\n,.;:!?")
            wrong = _TRAILING_CLOCK_RE.search(prefix_core)
            if wrong is None:
                continue

            after = text[cue.end() :]
            position = _skip_correction_padding(after, 0)
            echo = re.match(r"(?:not|instead\s+of)\s+", after[position:], re.IGNORECASE)
            if echo is not None:
                position = _skip_correction_padding(after, position + echo.end())
                echoed_clock = _LEADING_CLOCK_RE.match(after, position)
                if echoed_clock is not None:
                    position = _skip_correction_padding(after, echoed_clock.end())

            right = _LEADING_CLOCK_RE.match(after, position)
            if right is None:
                continue
            rebuilt = f"{prefix_core[: wrong.start()]}{right.group('clock')}"
            result = _render_correction_tail(
                rebuilt,
                after[right.end() :],
                clock=True,
                wrong=_clock_identity(wrong.group("clock")),
                right=_clock_identity(right.group("clock")),
                allow_continuation=True,
            )
            if result is not None:
                replacement = result
                break
        if replacement is None:
            break
        text = replacement
    return text


def _resolve_word_replacements(text: str) -> str:
    """Resolve anchored word, name, unit and short value self-corrections."""
    for _ in range(3):
        replacement: str | None = None
        for cue in _CORRECTION_CUE_RE.finditer(text):
            if cue.group("cue").strip(" .,").lower() == "no":
                continue
            prefix_core = text[: cue.start()].rstrip(" \t\r\n,.;:!?")
            prefix_tokens = list(_TOKEN_RE.finditer(prefix_core))
            if not prefix_tokens:
                continue

            after = text[cue.end() :]
            position = _skip_correction_padding(after, 0)
            first = _TOKEN_RE.match(after, position)
            if first is None:
                continue

            second = None
            between = re.match(r"[ \t]+", after[first.end() :])
            if between is not None:
                second = _TOKEN_RE.match(after, first.end() + between.end())

            actual_only = "actually" in cue.group("cue").lower()
            candidates: list[tuple[str, str, str, str, bool]] = []
            last = prefix_tokens[-1]
            previous = prefix_tokens[-2] if len(prefix_tokens) >= 2 else None
            previous_gap = (
                prefix_core[previous.end() : last.start()] if previous is not None else None
            )

            if (
                second is not None
                and previous is not None
                and previous_gap is not None
                and previous_gap.isspace()
            ):
                if first.group(0).lower() == previous.group(0).lower():
                    candidates.append(
                        (
                            last.group(0),
                            second.group(0),
                            f"{prefix_core[: last.start()]}{second.group(0)}",
                            after[second.end() :],
                            True,
                        )
                    )
                if second.group(0).lower() == last.group(0).lower():
                    rebuilt = (
                        f"{prefix_core[: previous.start()]}{first.group(0)}"
                        f"{prefix_core[previous.end() :]}"
                    )
                    candidates.append(
                        (
                            previous.group(0),
                            first.group(0),
                            rebuilt,
                            after[second.end() :],
                            True,
                        )
                    )

            candidates.append(
                (
                    last.group(0),
                    first.group(0),
                    f"{prefix_core[: last.start()]}{first.group(0)}",
                    after[first.end() :],
                    False,
                )
            )

            for wrong, right, rebuilt, tail, anchored in candidates:
                wrong_lower = wrong.lower()
                right_lower = right.lower()
                if (
                    wrong_lower == right_lower
                    or "'" in wrong_lower
                    or "’" in wrong_lower
                    or "'" in right_lower
                    or "’" in right_lower
                    or wrong_lower in _REPLACEMENT_STOPWORDS
                    or right_lower in _REPLACEMENT_STOPWORDS
                    or _FULL_CLOCK_RE.fullmatch(wrong) is not None
                    or _FULL_CLOCK_RE.fullmatch(right) is not None
                ):
                    continue
                wrong_number = _is_number_token(wrong)
                right_number = _is_number_token(right)
                if wrong_number != right_number:
                    continue
                if not anchored:
                    previous_word = (
                        prefix_tokens[-2].group(0).lower() if len(prefix_tokens) >= 2 else None
                    )
                    looks_like_code = any(char.isdigit() for char in wrong) and any(
                        char.isdigit() for char in right
                    )
                    proper_pair = wrong[:1].isupper() and right[:1].isupper()
                    if not (
                        wrong_number
                        or looks_like_code
                        or proper_pair
                        or previous_word in _REPLACEMENT_LEAD_WORDS
                    ):
                        continue
                result = _render_correction_tail(
                    rebuilt,
                    tail,
                    clock=False,
                    wrong=wrong_lower,
                    right=right_lower,
                    allow_continuation=not actual_only,
                )
                if result is not None:
                    replacement = result
                    break
            if replacement is not None:
                break
        if replacement is None:
            break
        text = replacement
    return text


def _resolve_indirect_questions(text: str) -> str:
    """Use statement word order after verbs such as know or wonder."""

    def replace(match: re.Match[str]) -> str:
        subject = match.group("subject")
        if " " in subject:
            remainder = match.string[match.end() :].lstrip()
            if remainder and remainder[0] not in ".!?":
                return match.group(0)
        return (
            f"{match.group('lead')}{match.group('question')} {subject} {match.group('auxiliary')}"
        )

    return _INDIRECT_QUESTION_RE.sub(replace, text)


def _resolve_explicit_marker_correction(text: str) -> str | None:
    """Resolve the first explicit correction marker in linear time."""
    for marker in _EXPLICIT_MARKER_RE.finditer(text):
        before = text[: marker.start()]
        separator = _TRAILING_SEPARATOR_RE.search(before)
        if separator is None:
            continue
        prefix = before[: separator.start()]
        if not prefix.strip():
            continue
        post = text[marker.end() :].lstrip(" ,")
        return _resolve_one_correction(prefix, post)
    return None


def _resolve_not_correction(text: str) -> str | None:
    """Resolve ``not X, Y`` and ``not X around Y`` without quadratic regex searches."""
    for token in _NOT_TOKEN_RE.finditer(text):
        prefix = text[: token.start()].rstrip()
        prefix = _TRAILING_DISCOURSE_RE.sub("", prefix).rstrip(" ,;:")
        matched_structure = False
        for pattern in (_NOT_COMMA_AT_RE, _NOT_AROUND_AT_RE):
            match = pattern.match(text, token.start())
            if match is None:
                continue
            matched_structure = True
            wrong = match.group("wrong").strip()
            right = match.group("right").strip()
            end = match.group("end")
            found = list(re.finditer(re.escape(wrong) + r"\b", prefix, re.IGNORECASE))
            if not found:
                continue
            last = found[-1]
            replaced = f"{prefix[: last.start()]}{right}{prefix[last.end() :]}{end}"
            tail = text[match.end() :].lstrip()
            if tail:
                replaced = f"{replaced} {tail}"
            return replaced
        if matched_structure:
            return None
    return None


def _resolve_one_correction(pre: str, post: str) -> str | None:
    pre_words = pre.rstrip(" ,;:").split()
    post_clean = post.lstrip(" ,;:").strip()
    if not pre_words or not post_clean:
        return None
    pre_lower = [word.lower().strip(",;:") for word in pre_words]
    post_tokens = _WORD_TOKEN_RE.findall(post_clean)
    if not post_tokens:
        return None
    post_lower = [token.lower() for token in post_tokens]

    first_post = post_lower[0]
    # "send it to John, no wait, to Sarah" -> replace from the earlier preposition.
    if first_post in _PREPOSITIONS:
        indices = [index for index, word in enumerate(pre_lower) if word == first_post]
        if not indices:
            return None
        before = pre_words[: indices[-1]]
        return " ".join([*before, post_clean]).strip()

    if first_post in _BOUNDARY_WORDS:
        return None

    if first_post.isdigit() or first_post in _NUMBER_WORDS:
        unit_len = 2 if len(post_lower) >= 2 and post_lower[1] in _UNIT_WORDS else 1
    elif first_post in _DETERMINERS:
        if len(post_lower) >= 2 and post_lower[1] not in _BOUNDARY_WORDS:
            unit_len = 2
        else:
            return None
    else:
        # Only a single-word replacement followed by a boundary is unambiguous.
        if len(post_lower) == 1 or post_lower[1] in _BOUNDARY_WORDS:
            unit_len = 1
        else:
            return None

    if len(pre_words) < unit_len:
        return None
    kept = pre_words[:-unit_len]
    return " ".join([*kept, post_clean]).strip()


def build_messages(
    text: str,
    *,
    mode_id: str = "default",
    mode_prompt: str | None = None,
) -> list[dict[str, str]]:
    """Build chat messages for a correction request."""
    # Built-in prompts stay compact even when older settings contain the verbosity of
    # an earlier release. Custom modes keep their user-authored prompt verbatim.
    template = _BUILTIN_PROMPTS.get(mode_id) or mode_prompt or _FALLBACK_PROMPTS["default"]
    if "{text}" in template:
        user_content = template.format(text=text)
    else:
        user_content = f"{template.strip()}\n\n{text}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def sanitize_output(raw: str | None, source_text: str, mode_id: str = "default") -> str | None:
    """Clean a raw model reply and reject likely runaway or empty generations.

    Returns ``None`` when the reply should be ignored so the caller falls back to the
    raw transcript instead of pasting corrupted text.
    """
    if not isinstance(raw, str):
        return None
    out = raw.strip()
    if not out:
        return None

    out = _CODE_FENCE_RE.sub("", out).strip()
    # Drop a leading "Here is the cleaned text:" style preamble line when present.
    out = _PREAMBLE_RE.sub("", out).strip()
    out = _LABEL_RE.sub("", out).strip()
    for opening, closing in _QUOTE_PAIRS:
        if len(out) >= 2 and out.startswith(opening) and out.endswith(closing):
            inner = out[1:-1].strip()
            if inner:
                out = inner
            break
    if not out:
        return None
    if _REFUSAL_RE.search(out):
        return None

    if mode_id == "default":
        out = _LEADING_FILLER_RE.sub("", out).strip()
        if not out:
            return None
        out = _capitalize_first(out)
        out = _ensure_terminal_punctuation(out)

    # Guard against runaway or hallucinated expansions.
    source_words = max(1, len(source_text.split()))
    if mode_id == "default" and source_words >= 6 and len(out.split()) < source_words * 0.45:
        return None
    if len(out) > len(source_text) * 3 + 80:
        return None
    if len(out.split()) > source_words * 2 + 12:
        return None
    if not _tone_output_is_faithful(source_text, out, mode_id):
        return None
    return out


def _capitalize_first(text: str) -> str:
    for index, char in enumerate(text):
        if char.isalpha():
            if char.islower():
                return text[:index] + char.upper() + text[index + 1 :]
            return text
    return text


def _ensure_terminal_punctuation(text: str) -> str:
    stripped = text.rstrip()
    if not stripped:
        return stripped
    last = stripped[-1]
    if last.isalnum():
        return f"{stripped}."
    return stripped
