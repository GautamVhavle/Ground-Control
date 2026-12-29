# Contributing to Ground Control

Thank you for your interest in contributing. This document covers everything you need to get started, from filing a bug report to submitting a pull request.

---

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Ways to Contribute](#ways-to-contribute)
- [Development Setup](#development-setup)
- [Submitting Changes](#submitting-changes)
- [Engineering Standards](#engineering-standards)
- [Adding a New Module](#adding-a-new-module)
- [Adding a New LLM Provider](#adding-a-new-llm-provider)
- [Adding a New Speech Engine](#adding-a-new-speech-engine)

---

## Code of Conduct

Be respectful, constructive, and patient. All contributors are expected to maintain a welcoming environment regardless of experience level, background, or tooling preferences.

---

## Ways to Contribute

| Type               | How                                                                                      |
| ------------------ | ---------------------------------------------------------------------------------------- |
| 🐛 Bug report      | Open an issue with steps to reproduce, expected vs actual behavior, and your environment |
| 💡 Feature request | Open an issue describing the problem you want to solve, not just the solution            |
| 📖 Documentation   | Fix errors, add missing detail, clarify confusing sections                               |
| 🔧 Bug fix         | Fork → branch → fix → test → PR                                                          |
| ✨ New feature     | Discuss in an issue first - especially for large changes                                 |
| 🧩 New provider    | New LLM or speech engine implementations are especially welcome                          |

---

## Development Setup

Follow the [Development Guide](DEVELOPMENT.md) to get your environment running. Once the app starts successfully and you can run tests, you are ready to contribute.

Quick summary:

```powershell
git clone https://github.com/GautamVhavle/Ground-Control.git
cd SieprFlow
pnpm install
uv venv .venv --python 3.12
.venv\Scripts\Activate.ps1
uv pip install -e "backend/[all,dev]"
```

---

## Submitting Changes

### Before opening a PR

- [ ] All existing tests pass (`pytest`, `pnpm test`)
- [ ] TypeScript is clean (`pnpm typecheck` - zero errors)
- [ ] Python types are clean (`pyright` - zero errors)
- [ ] Lint passes (`ruff check backend/`, `pnpm lint` - zero warnings)
- [ ] New code has tests (target ≥ 90% coverage per module)
- [ ] New API endpoints are documented in `docs/API.md`
- [ ] New database tables/columns are documented in `docs/DATABASE.md`
- [ ] No `print()`, `console.log`, commented-out code, or `TODO` comments

### PR description

Include:

1. **What** changed and **why** (not just "what" - the diff shows that)
2. Link to the related issue if one exists
3. Any testing notes (e.g. "requires an Azure OpenAI key to test the happy path")
4. Screenshots for UI changes

### Branch naming

```
feat/azure-openai-provider
fix/pipeline-stale-singleton
docs/improve-architecture-doc
chore/update-faster-whisper
```

### Commit format

```
<type>(<scope>): <imperative summary, max 72 chars>
```

Types: `feat` · `fix` · `refactor` · `test` · `docs` · `chore` · `perf` · `style`

Examples:

```
feat(llm): add Azure OpenAI provider with credential validation
fix(pipeline): call get_pipeline() fresh on each hotkey trigger
docs(api): document LLM generate and status endpoints
```

---

## Engineering Standards

These are non-negotiable. PRs that violate these will not be merged.

### Python

- All parameters and return types annotated. `from __future__ import annotations` in every file.
- Use `X | None` (not `Optional[X]`), `list[X]` (not `List[X]`).
- Every public function and class has a docstring.
- Use `loguru` for all logging - never `print()` or stdlib `logging`.
- Every module boundary defines a `Protocol` in `__init__.py`. Implementations are injected, never directly imported.
- Domain-specific exceptions inherit from `GroundControlError`.

### TypeScript

- `strict: true` - no exceptions.
- No `any`. Use `unknown` and narrow explicitly.
- No non-null assertions (`!`) without a comment explaining why it's safe.
- Explicit return types on all exported functions.
- No `console.log` in committed code.

### Both

- No hardcoded paths, ports, model names, or version strings.
- Every new feature works fully offline (unless it's explicitly a remote API feature).
- Privacy first: nothing is logged, uploaded, or tracked.

---

## Adding a New Module

Every backend module follows this layout:

```
backend/groundcontrol/<module>/
  __init__.py    # Protocol definition(s) and exported types only
  _impl.py       # Default concrete implementation
  _mock.py       # Test double used in unit tests
  _routes.py     # FastAPI router (only if the module has HTTP endpoints)
```

### Steps

1. Create the module directory
2. Define the `Protocol` in `__init__.py` with `runtime_checkable=True`
3. Implement the concrete class in `_impl.py`
4. Create a `_mock.py` test double that satisfies the protocol
5. Register the module in `startup/bootstrap.py`
6. Add routes in `_routes.py` and include the router in `api/app.py`
7. Write unit tests in `tests/unit/test_<module>.py` using the mock
8. Document new endpoints in `docs/API.md`

---

## Adding a New LLM Provider

LLM providers implement the `LLMProvider` protocol defined in `backend/groundcontrol/llm/__init__.py`:

```python
class LLMProvider(Protocol):
    def initialize(self) -> None: ...
    def generate(self, prompt: str, *, temperature: float, max_tokens: int) -> str: ...
    def shutdown(self) -> None: ...
    def metadata(self) -> LLMProviderMetadata: ...
```

### Steps

1. Add a new class in `backend/groundcontrol/llm/` (e.g. `_my_provider.py`)
2. Implement all four protocol methods
3. Register the provider ID in `create_provider()` in `llm/__init__.py`
4. Add the provider to `detect_available_providers()` in `llm/__init__.py`
5. Add a branch in `LLMs.tsx` for the provider's credential form fields
6. Add the provider ID to the `LLMSettings.provider` TypeScript union type
7. Write unit tests in `tests/unit/test_llm.py` using the mock provider

### Provider metadata

`metadata()` must return an `LLMProviderMetadata` with at minimum:

- `provider_id` - unique string identifier (snake_case)
- `display_name` - human-readable name
- `is_local` - `True` if running on the user's machine, `False` if hitting a remote API
- `model_name` - the model being used

---

## Adding a New Speech Engine

Speech engines implement the `SpeechEngine` protocol defined in `backend/groundcontrol/speech/__init__.py`:

```python
class SpeechEngine(Protocol):
    def load(self, model_size: str, **kwargs: Any) -> None: ...
    def unload(self) -> None: ...
    def is_loaded(self) -> bool: ...
    def transcribe(self, audio: np.ndarray, sample_rate: int, *, language: str | None) -> TranscriptionResult: ...
    def metadata(self) -> SpeechEngineMetadata: ...
```

### Steps

1. Create a new implementation file (e.g. `_parakeet.py`) in `backend/groundcontrol/speech/`
2. Implement all five protocol methods
3. Register the engine in the speech module factory
4. Write tests in `tests/unit/test_speech.py`
5. Document supported model variants in `docs/API.md`

---

## Questions?

Open a GitHub issue with the `question` label. Please search existing issues before opening a new one.

---

## License

Ground Control is released under the [MIT License](../LICENSE). By contributing, you agree that
your contributions are licensed under the same terms. Third-party components keep their own
licences (see [`THIRD_PARTY_NOTICES.txt`](../apps/desktop/src-tauri/resources/THIRD_PARTY_NOTICES.txt)
and [`licenses/voice-worker/`](../licenses/voice-worker/)).
