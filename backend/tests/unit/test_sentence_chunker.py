"""Unit tests for :mod:`groundcontrol.voice._chunker` (streaming sentence chunker)."""

from __future__ import annotations

import pytest

from groundcontrol.voice._chunker import (
    FIRST_MIN_CHARS,
    FIRST_TARGET_CHARS,
    GROWTH,
    MAX_CHARS,
    SentenceChunker,
)
from groundcontrol.voice._text import CODE_PLACEHOLDER

pytestmark = pytest.mark.unit

_LONG_ANSWER = (
    "Sure! Here is a short summary of the meeting. The team agreed to ship the release on "
    "Friday after the final round of testing. Anna will update the documentation and the "
    "changelog before then. Marco is going to look at the remaining crash reports from the "
    "beta channel. If anything blocks the release, we will meet again on Thursday morning to "
    "decide. Otherwise the plan stays as it is. Thanks everyone for the hard work this week."
)

_STREAM_TEXTS: tuple[str, ...] = (
    _LONG_ANSWER,
    (
        "Version v1.2.0 costs 3.5 dollars, e.g. cheap. Dr. Smith and J. Smith met in the U.S. "
        "yesterday. It was fine."
    ),
    "Steps:\n- install the thing\n- run it now\n- check output\nDone.",
    "word " * 120,
    "**Great question.** The capital of France is _Paris_. It is known for the Eiffel Tower.",
    "Short. Another short one. And one more short sentence here. Then a final one.",
    (
        "No punctuation at all in this rather long piece of text that keeps going and going "
        "without ever reaching a full stop because the model forgot"
    ),
    "Before code.\n```python\nprint('hello')\n```\n",
)


def _target(index: int) -> int:
    return min(MAX_CHARS, round(FIRST_TARGET_CHARS * GROWTH**index))


def _run(text: str, step: int | None = None, chunker: SentenceChunker | None = None) -> list[str]:
    """Feed *text* in deltas of *step* characters (all at once when ``None``) and flush."""
    c = chunker if chunker is not None else SentenceChunker()
    out: list[str] = []
    if step is None:
        out += c.feed(text)
    else:
        for start in range(0, len(text), step):
            out += c.feed(text[start : start + step])
    return out + c.flush()


# ----------------------------------------------------------------------
# Streaming invariance
# ----------------------------------------------------------------------


@pytest.mark.parametrize("text", _STREAM_TEXTS)
def test_delta_size_does_not_change_chunks(text: str) -> None:
    """One char at a time, 7-char deltas and all at once yield identical chunks."""
    whole = _run(text)
    assert whole
    assert _run(text, 1) == whole
    assert _run(text, 7) == whole
    assert _run(text, 3) == whole


def test_delta_size_invariance_with_late_clause_boundary() -> None:
    """A clause boundary just past the target must be found whether or not it has arrived."""
    text = (
        "Sure! Here is the plan for today. First we wake up early and drink some coffee. "
        "Then we go for a long walk in the park, which is lovely in spring; after that we "
        "have lunch."
    )
    assert _run(text, 1) == _run(text)


def test_delta_size_invariance_after_code_fence() -> None:
    """Text after a fence must chunk the same whether the fence streamed in or not."""
    text = (
        "Look at this code:\n```python\nprint('hi')\n```\n"
        "After the code block we continue talking for a while. And more."
    )
    assert _run(text, 1) == _run(text)


# ----------------------------------------------------------------------
# Size policy
# ----------------------------------------------------------------------


def test_first_chunk_at_first_sentence_end_within_window() -> None:
    """The first chunk ends at the first sentence end in [first_min, first_target]."""
    chunker = SentenceChunker()
    chunks = chunker.feed("The weather today is sunny. It will rain tomorrow afternoon though.")
    assert chunks == ["The weather today is sunny."]
    assert FIRST_MIN_CHARS <= len(chunks[0]) <= FIRST_TARGET_CHARS


def test_first_chunk_emitted_before_target_is_reached() -> None:
    """The first chunk is emitted as soon as a fitting sentence end streams in."""
    chunker = SentenceChunker()
    assert chunker.feed("The weather today is sunny.") == []
    assert chunker.feed(" ") == ["The weather today is sunny."]


def test_short_first_sentence_is_not_emitted_alone() -> None:
    """'Sure!' is shorter than first_min_chars and is merged with the next sentence."""
    chunks = _run("Sure! The answer to your question is forty two. More text follows here.")
    assert chunks[0] != "Sure!"
    assert chunks[0].startswith("Sure! ")


def test_short_answer_is_only_emitted_at_flush() -> None:
    """A complete short answer stays buffered until flush."""
    chunker = SentenceChunker()
    assert chunker.feed("Sure!") == []
    assert chunker.flush() == ["Sure!"]


@pytest.mark.parametrize("text", [_LONG_ANSWER, "word " * 200, "alpha, beta; " * 60])
def test_chunk_lengths_bounded_by_geometric_targets(text: str) -> None:
    """Chunk n never exceeds 1.25 x target(n) (clause lookahead) plus a little slack."""
    chunks = _run(text, 5)
    assert len(chunks) > 3
    for index, chunk in enumerate(chunks):
        assert len(chunk) <= round(1.25 * _target(index)) + 2, (index, chunk)


def test_chunks_grow_over_time() -> None:
    """Later chunks are allowed (and tend) to be longer than the first one."""
    chunks = _run("word " * 300)
    assert len(chunks[0]) <= FIRST_TARGET_CHARS
    assert max(len(c) for c in chunks) > 2 * FIRST_TARGET_CHARS
    assert all(len(c) <= MAX_CHARS for c in chunks)


def test_long_text_without_punctuation_is_split_at_whitespace() -> None:
    """Without punctuation the cut lands on a word boundary."""
    words = [f"token{i}" for i in range(80)]
    chunks = _run(" ".join(words))
    assert len(chunks) > 1
    assert " ".join(chunks).split() == words


def test_text_without_whitespace_is_hard_split_at_max() -> None:
    """A single huge word is hard-cut and no chunk exceeds max_chars."""
    chunker = SentenceChunker(first_min_chars=5, first_target_chars=20, max_chars=30)
    text = "x" * 200
    chunks = _run(text, 9, chunker)
    assert "".join(chunks) == text
    assert all(len(c) <= 30 for c in chunks)


def test_custom_max_chars_caps_every_chunk() -> None:
    """max_chars bounds every chunk for space-separated text too."""
    chunker = SentenceChunker(max_chars=60)
    chunks = _run("lorem ipsum dolor sit amet " * 40, 4, chunker)
    assert all(len(c) <= 60 for c in chunks)


def test_clause_boundary_preferred_over_word_boundary() -> None:
    """Past the target, a comma within the lookahead window wins over a bare space."""
    chunker = SentenceChunker(first_min_chars=5, first_target_chars=24)
    chunks = chunker.feed("one two three four five six, seven eight nine ten eleven twelve")
    assert chunks[0] == "one two three four five six,"


# ----------------------------------------------------------------------
# Boundaries that must not split
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "unsplit"),
    [
        ("The price rose to 3.5 percent this quarter. Analysts were surprised.", "3.5 percent"),
        ("Please install version v1.2.0 of the package. Then restart.", "v1.2.0 of"),
        ("Bring fruit, e.g. apples and pears, to the picnic. See you.", "e.g. apples"),
        ("Use a short name, i.e. one word only, for the file. Thanks.", "i.e. one"),
        ("Yesterday I met Dr. Watson at the station. He was late.", "Dr. Watson"),
        ("Please ask Mr. Brown about the invoice today. He knows.", "Mr. Brown"),
        ("The meeting is in the U.S. office next week. Be on time.", "U.S. office"),
        ("The report was written by J. Smith last year. It is long.", "J. Smith"),
        ("Revenue was 12.75 million dollars in total. That is good.", "12.75 million"),
    ],
)
def test_no_split_inside_tokens(text: str, unsplit: str) -> None:
    """Decimals, versions, abbreviations and initials never end a chunk."""
    for step in (None, 1, 7):
        chunks = _run(text, step)
        assert any(unsplit in chunk for chunk in chunks), (step, chunks)


@pytest.mark.parametrize(
    "text",
    [
        "Sentence one is here. Sentence two is here!",
        "Is this a question? Yes it really is.",
        "Wait for it... Here it comes now.",
        'She said "stop." Then she left the room.',
    ],
)
def test_sentence_ends_are_boundaries(text: str) -> None:
    """Terminal punctuation (with closing quotes) ends the first chunk."""
    chunker = SentenceChunker(first_min_chars=5)
    first = chunker.feed(text)[0]
    assert text.startswith(first)
    assert first[-1] in '.!?"'


def test_newline_list_items_are_boundaries() -> None:
    """Each newline-separated list item is a candidate boundary."""
    chunker = SentenceChunker(first_min_chars=5, first_target_chars=12, growth=1.0)
    chunks = _run("- apples\n- bananas\n- cherries\n- dates\n", None, chunker)
    assert chunks == ["apples", "bananas", "cherries", "dates"]


# ----------------------------------------------------------------------
# Code blocks
# ----------------------------------------------------------------------


@pytest.mark.parametrize("step", [None, 1, 7])
def test_closed_code_block_is_not_spoken(step: int | None) -> None:
    """Code is dropped and the placeholder is the very last chunk, exactly once."""
    text = (
        "Here is the function you asked for:\n```python\ndef secret():\n    return 42\n```\n"
        "Call it whenever you need the answer. It has no side effects at all.\n"
        "```\nmore_secret()\n```\nThat's everything."
    )
    chunks = _run(text, step)
    assert not any("secret" in c for c in chunks)
    assert not any("`" in c for c in chunks)
    assert chunks.count(CODE_PLACEHOLDER) == 1
    assert chunks[-1] == CODE_PLACEHOLDER
    joined = " ".join(chunks)
    assert "Call it whenever you need the answer." in joined
    assert "That's everything." in joined


@pytest.mark.parametrize("step", [None, 1, 7])
def test_unclosed_code_block_announced_at_flush(step: int | None) -> None:
    """An unclosed fence at flush still yields the placeholder once."""
    chunks = _run("Some words here first. ```python\nunfinished = True", step)
    assert chunks == ["Some words here first.", CODE_PLACEHOLDER]


def test_open_fence_holds_back_text_until_closed() -> None:
    """Text after an open fence is not spoken until the fence closes."""
    chunker = SentenceChunker(first_min_chars=5, first_target_chars=10)
    assert chunker.feed("```\ncode line one\ncode line two\n") == []
    later = chunker.feed("```\nAfter the code the explanation continues. More words follow.")
    assert later
    assert not any("code line" in c for c in later)
    rest = chunker.flush()
    assert rest[-1] == CODE_PLACEHOLDER


def test_trailing_backtick_run_held_back() -> None:
    """A trailing backtick run may start a fence and is not spoken yet."""
    chunker = SentenceChunker(first_min_chars=5, first_target_chars=10)
    chunks = chunker.feed("Hello there friend ``")
    assert not any("`" in c for c in chunks)
    assert chunker._buffer.endswith("``")
    more = chunker.feed("`\nhidden()\n```\nVisible again.")
    assert not any("hidden" in c for c in more)
    final = chunker.flush()
    assert not any("hidden" in c for c in final)
    assert CODE_PLACEHOLDER in final


def test_inline_code_is_spoken() -> None:
    """Single-backtick inline code keeps its text."""
    assert _run("Run `make test` before you push your branch.") == [
        "Run make test before you push your branch."
    ]


# ----------------------------------------------------------------------
# Counters, flush and normalisation
# ----------------------------------------------------------------------


def test_flush_on_empty_chunker_returns_empty_list() -> None:
    """Nothing fed means nothing to speak."""
    chunker = SentenceChunker()
    assert chunker.flush() == []
    assert chunker.chunks_emitted == 0


def test_flush_on_whitespace_only_returns_empty_list() -> None:
    """Whitespace is never spoken."""
    chunker = SentenceChunker()
    assert chunker.feed("   \n  ") == []
    assert chunker.flush() == []


def test_markup_only_chunk_is_dropped() -> None:
    """A chunk that normalises to nothing is not emitted and not counted."""
    chunker = SentenceChunker()
    assert chunker.feed("😀😀😀") == []
    assert chunker.flush() == []
    assert chunker.chunks_emitted == 0


def test_chunks_emitted_counts_every_chunk_including_placeholder() -> None:
    """The counter matches the number of returned chunks."""
    chunker = SentenceChunker()
    chunks = _run(_LONG_ANSWER + "\n```\ncode\n```", 7, chunker)
    assert chunker.chunks_emitted == len(chunks)
    assert chunks[-1] == CODE_PLACEHOLDER


def test_flush_resets_code_flag() -> None:
    """The placeholder belongs to one answer only."""
    chunker = SentenceChunker()
    _run("Text before. ```x``` after.", None, chunker)
    assert chunker.flush() == []


def test_markdown_inside_chunks_is_normalised() -> None:
    """Chunks are already free of markdown, links and emoji."""
    chunks = _run(
        "## Summary\n**Bold** says [docs](https://x.y) 🎉. "
        "Then *more* text and https://example.com here.",
        3,
    )
    joined = " ".join(chunks)
    for token in ("**", "##", "](", "🎉", "https://", "*"):
        assert token not in joined
    assert "Bold says docs." in joined
    assert "a link here." in joined


def test_markdown_link_never_split_across_chunks() -> None:
    """A link whose label straddles the cut point is still normalised."""
    chunks = _run("## Summary\n**Bold claim** about [a link](https://x.y) now. Then more text.")
    assert not any("[" in c or "](" in c for c in chunks)


def test_sentence_ending_inside_emphasis_is_a_boundary() -> None:
    chunker = SentenceChunker()
    chunks = chunker.feed("**Great question, let me explain!** The connection was closed early. ")
    assert chunks[0] == "Great question, let me explain!"
