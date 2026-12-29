"""Pure prompt-prefix detection tests for the MLX tone polisher."""

from __future__ import annotations

from pathlib import Path

from groundcontrol_phonon_worker.mlx_polish import MlxPolisher


class _FakeTokenizer:
    def apply_chat_template(self, messages: list[dict[str, str]], **_kwargs: object) -> str:
        return "\n".join(message["content"] for message in messages)


def test_static_prefix_ends_immediately_before_the_transcript() -> None:
    polisher = MlxPolisher(Path("/tmp/unused"))
    polisher._tokenizer = _FakeTokenizer()
    messages = [
        {"role": "system", "content": "Edit speech."},
        {
            "role": "user",
            "content": (
                "Rewrite professionally.\n\n"
                "Input: hey can you send the report tomorrow\n"
                "Output: Please send the report tomorrow.\n\n"
                "Input: hey can you um send it tomorrow\nOutput:"
            ),
        },
    ]
    prefix = polisher._static_prefix(messages)
    assert prefix is not None
    assert prefix.endswith("Input: ")
    assert "hey can you um send it tomorrow" not in prefix
    assert "Please send the report tomorrow." in prefix


def test_custom_prompt_without_input_shape_uses_full_prompt() -> None:
    polisher = MlxPolisher(Path("/tmp/unused"))
    polisher._tokenizer = _FakeTokenizer()
    assert (
        polisher._static_prefix([{"role": "user", "content": "Rewrite this text: hello there"}])
        is None
    )
