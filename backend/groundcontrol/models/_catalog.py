"""Static catalog of the models Ground Control knows about.

Every model is downloaded on demand when the user chooses it; nothing ships
inside the installer. Each entry pins the exact files, sizes and SHA-256
digests of the download so an installed model is byte-identical to a verified
release.

Exported symbols
----------------
CatalogEntry
    Immutable description of one catalog model.
MODEL_CATALOG
    Every catalog entry (speech, voice and on-device correction models).
SPEECH_CATALOG
    Backwards-compatible alias of :data:`MODEL_CATALOG`.
PHONON_MODEL_ID, KOKORO_MODEL_ID, PHONON_DISPLAY_NAME, WHISPER_ID_PREFIX
    Id and name constants shared with the engines.
DEFAULT_SPEECH_MODEL_ID, FALLBACK_SPEECH_MODEL_ID
    Model chosen when none is configured, and the multilingual fallback.
DEFAULT_CORRECTION_MODEL_ID, LIGHT_CORRECTION_MODEL_ID
    Recommended polish model and the lightweight alternative.
get_catalog_entry
    Look up a catalog entry by registry id.
normalize_speech_model_id
    Map a legacy bare Whisper size (``"small"``) to its registry id.
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass
from typing import Final

from groundcontrol.models._types import (
    ENGINE_CORRECTION,
    ENGINE_PHONON,
    ENGINE_VOICE,
    ENGINE_WHISPER,
    ModelFile,
    ModelType,
)

PHONON_MODEL_ID: Final = "phonon-2"
PHONON_DISPLAY_NAME: Final = "Phonon-2"
KOKORO_MODEL_ID: Final = "kokoro-82m"
WHISPER_ID_PREFIX: Final = "whisper-"

DEFAULT_SPEECH_MODEL_ID: Final = "phonon-2.5-en"
"""Speech model used when ``active_model_id`` is unset."""

FALLBACK_SPEECH_MODEL_ID: Final = "whisper-small"
"""Multilingual model used when the default is unavailable."""

LIGHT_CORRECTION_MODEL_ID: Final = "correction-qwen2.5-0.5b"
"""Lightweight polish model for fast, short edits on low-memory Macs."""

DEFAULT_CORRECTION_MODEL_ID: Final = "correction-qwen2.5-1.5b"
"""Recommended default polish model with reliable spoken-correction handling."""

# Backwards-compatible alias for callers that used the previous quality name.
BALANCED_CORRECTION_MODEL_ID: Final = DEFAULT_CORRECTION_MODEL_ID

_HF: Final = "https://huggingface.co"

_IS_APPLE_SILICON: Final = sys.platform == "darwin" and platform.machine().lower() in (
    "arm64",
    "aarch64",
)

# Pinned upstream revisions: a download always fetches the same bytes.
_WHISPER_REVISIONS: Final[dict[str, str]] = {
    "tiny": "d90ca5fe260221311c53c58e660288d3deb8d356",
    "base": "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
    "small": "536b0662742c02347bc0e980a01041f333bce120",
}
_PHONON_REPO: Final = "FermionResearch/Phonon-2"
_PHONON_REVISION: Final = "3e6ab3a81d73b4d424ff34cc72535deb606378ef"
_KOKORO_REVISION: Final = "1939ad2a8e416c0acfeecc08a694d14ef25f2231"

_PHONON_FILES: Final = ("config.json", "model.fermion", "packed_manifest.json")
_PHONON_SHA256: Final[tuple[tuple[str, str], ...]] = (
    ("config.json", "d0daad3b2a182893844f4abdc11e4f5b7083f7d42c8ad7e8203f71559785a31b"),
    ("packed_manifest.json", "3c1874501a1efb6ef569eab082aa68d91b93ec6e4d2fb00dbef7851edf2ae510"),
    ("model.fermion", "4b6bfa3a12cc3c4e0a54f2ab3ec4ca7a842b09e5c7ecfc8e7ca0ac6cc8c11468"),
)
_PHONON_FILE_SIZES: Final[tuple[tuple[str, int], ...]] = (
    ("config.json", 277_493),
    ("packed_manifest.json", 821),
    ("model.fermion", 177_438_361),
)
_PHONON_ARCHIVE: Final = ModelFile(
    name="phonon-2.bps.tar.zst",
    url=f"{_HF}/{_PHONON_REPO}/resolve/{_PHONON_REVISION}/phonon-2.bps.tar.zst",
    sha256="98125795b6dda72f5c6eee9ba33d19815df65dcb18b50a357bf9f73c9935309e",
    size_bytes=163_515_201,
)

_KOKORO_FILES: Final = (
    ModelFile(
        name="model_q8f16.onnx",
        url=(
            f"{_HF}/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/{_KOKORO_REVISION}"
            "/onnx/model_q8f16.onnx"
        ),
        sha256="04c658aec1b6008857c2ad10f8c589d4180d0ec427e7e6118ceb487e215c3cd0",
        size_bytes=86_033_585,
    ),
    ModelFile(
        name="voices-v1.0.bin",
        url=(
            "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
            "model-files-v1.0/voices-v1.0.bin"
        ),
        sha256="bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
        size_bytes=28_214_398,
    ),
)


def _whisper_files(size: str) -> tuple[ModelFile, ...]:
    """Return the four pinned CTranslate2 files of ``Systran/faster-whisper-<size>``."""
    revision = _WHISPER_REVISIONS[size]
    base = f"{_HF}/Systran/faster-whisper-{size}/resolve/{revision}"
    return (
        ModelFile(
            name="config.json",
            url=f"{base}/config.json",
            sha256={
                "tiny": "a73a28cdfe1c43ccc7202fa333d1f89c202477271407ae9a7f19afa52039cac8",
                "base": "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a",
                "small": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
            }[size],
            size_bytes={"tiny": 2_249, "base": 2_309, "small": 2_370}[size],
        ),
        ModelFile(
            name="model.bin",
            url=f"{base}/model.bin",
            sha256={
                "tiny": "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1",
                "base": "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9",
                "small": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
            }[size],
            size_bytes={
                "tiny": 75_538_270,
                "base": 145_217_532,
                "small": 483_546_902,
            }[size],
        ),
        ModelFile(
            name="tokenizer.json",
            url=f"{base}/tokenizer.json",
            sha256="fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
            size_bytes=2_203_239,
        ),
        ModelFile(
            name="vocabulary.txt",
            url=f"{base}/vocabulary.txt",
            sha256="34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
            size_bytes=459_861,
        ),
    )


@dataclass(frozen=True)
class CatalogEntry:
    """Immutable description of one catalog model.

    Attributes:
        id: Registry id (e.g. ``"whisper-small"``).
        name: Human-readable display name.
        model_type: Model category.
        engine: Identifier of the engine that runs the model.
        size_bytes: Total size of the installed model in bytes.
        description: Human-readable description.
        tags: Tags used for filtering and badges.
        dir_name: Sub-directory of the managed models root the model installs into.
        required_files: Files that must all exist (at their pinned size) for the
            model to count as installed.
        languages: Supported ISO 639-1 codes, or ``None`` when not restricted.
        measure_size: Report the on-disk size of the installed directory.
        files: Pinned files downloaded directly over HTTP; empty for archived models.
        archive: Pinned compressed archive that is downloaded and unpacked instead
            of fetching files individually.
        file_sha256: SHA-256 digests of files produced by unpacking *archive*.
        file_sizes: Sizes of files produced by unpacking *archive*.
        platforms: ``sys.platform`` values the model runs on.
        min_ram_mb: Recommended minimum system RAM, or ``0`` for no requirement.
        min_free_disk_mb: Free disk space required before downloading, or ``0`` to
            derive it from the download size plus a safety margin.
        requires_worker: Worker the model needs (``"phonon"``, ``"voice"``) or ``""``.
        gpu_optional: ``True`` when the model can also use a CUDA GPU.
        repo_url: Human-facing upstream page for the model.
    """

    id: str
    name: str
    model_type: ModelType
    engine: str
    size_bytes: int
    description: str
    tags: tuple[str, ...]
    dir_name: str = ""
    required_files: tuple[str, ...] = ()
    languages: tuple[str, ...] | None = None
    measure_size: bool = False
    files: tuple[ModelFile, ...] = ()
    archive: ModelFile | None = None
    file_sha256: tuple[tuple[str, str], ...] = ()
    file_sizes: tuple[tuple[str, int], ...] = ()
    platforms: tuple[str, ...] = ("win32", "darwin")
    min_ram_mb: int = 0
    min_free_disk_mb: int = 0
    requires_worker: str = ""
    gpu_optional: bool = False
    repo_url: str = ""


_MLX_1_5_REPO: Final = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"
_MLX_1_5_REVISION: Final = "8b403126fc14f14cfc99bb4cfa72ecbc129ea677"
_MLX_0_5_REPO: Final = "mlx-community/Qwen2.5-0.5B-Instruct-4bit"
_MLX_0_5_REVISION: Final = "a5339a4131f135d0fdc6a5c8b5bbed2753bbe0f3"

# (name, size_bytes, sha256) for every MLX snapshot file needed by mlx_lm.load.
_MLX_1_5_FILES: Final[tuple[tuple[str, int, str], ...]] = (
    ("added_tokens.json", 605, "58b54bbe36fc752f79a24a271ef66a0a0830054b4dfad94bde757d851968060b"),
    ("config.json", 784, "636d3e2a15e8914b8cf82b05cc2288a811f9bd93c3bf1afc00cab701a70b47c0"),
    (
        "model.safetensors",
        868_628_559,
        "0979f33d1bc58afcf696d13f57977644e7b11a6f0eec3e631d8e9463d18c0717",
    ),
    (
        "model.safetensors.index.json",
        51_569,
        "6b98634d5044f0e2ad45228a374f8445904e571f1082392d08a6ce54f5d517ca",
    ),
    (
        "special_tokens_map.json",
        613,
        "76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd",
    ),
    (
        "tokenizer.json",
        7_031_673,
        "a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf",
    ),
    (
        "tokenizer_config.json",
        7_308,
        "f7c61e32b7a17d19bf8e7037dcb74079a833e53ea9801f24008cac68458f03b7",
    ),
    ("vocab.json", 2_776_833, "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"),
)
_MLX_0_5_FILES: Final[tuple[tuple[str, int, str], ...]] = (
    ("added_tokens.json", 605, "58b54bbe36fc752f79a24a271ef66a0a0830054b4dfad94bde757d851968060b"),
    ("config.json", 783, "b045e57ea90b8f1b35f89f954b176a5c1faa02bd0af2c89bcec191239d66cef4"),
    (
        "model.safetensors",
        278_064_920,
        "ddffab9cbc7bf6dde941c6724841eeca8981fcfa81ca20ff8efff1396326d153",
    ),
    (
        "model.safetensors.index.json",
        44_209,
        "54001cb4c11197119c206dde28e7be08e5872aab6c6d271aed339ec77e84f870",
    ),
    (
        "special_tokens_map.json",
        613,
        "76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd",
    ),
    (
        "tokenizer.json",
        7_031_673,
        "a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf",
    ),
    (
        "tokenizer_config.json",
        7_308,
        "f7c61e32b7a17d19bf8e7037dcb74079a833e53ea9801f24008cac68458f03b7",
    ),
    ("vocab.json", 2_776_833, "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"),
)


def _mlx_model_files(
    repo: str, revision: str, files: tuple[tuple[str, int, str], ...]
) -> tuple[ModelFile, ...]:
    """Return pinned Hugging Face ModelFile entries for an MLX snapshot."""
    return tuple(
        ModelFile(
            name=name,
            url=f"{_HF}/{repo}/resolve/{revision}/{name}",
            sha256=sha256,
            size_bytes=size,
        )
        for name, size, sha256 in files
    )


def _mlx_correction_entries() -> tuple[CatalogEntry, ...]:
    """Apple Silicon Local Polish entries backed by the bundled MLX runtime."""
    return (
        CatalogEntry(
            id=DEFAULT_CORRECTION_MODEL_ID,
            name="Qwen2.5 1.5B Instruct",
            model_type=ModelType.CORRECTION,
            engine=ENGINE_CORRECTION,
            size_bytes=878_497_944,
            description=(
                "Recommended Local Polish model for Apple Silicon MLX. Reliably resolves "
                "spoken corrections and rewrites tone in roughly a quarter second warm. "
                "Apache-2.0, 4-bit quantised."
            ),
            tags=("correction", "polish", "default", "recommended", "on-device", "mlx"),
            dir_name=DEFAULT_CORRECTION_MODEL_ID,
            required_files=tuple(item[0] for item in _MLX_1_5_FILES),
            languages=None,
            files=_mlx_model_files(_MLX_1_5_REPO, _MLX_1_5_REVISION, _MLX_1_5_FILES),
            min_ram_mb=4096,
            repo_url=f"{_HF}/{_MLX_1_5_REPO}",
        ),
        CatalogEntry(
            id=LIGHT_CORRECTION_MODEL_ID,
            name="Qwen2.5 0.5B Instruct",
            model_type=ModelType.CORRECTION,
            engine=ENGINE_CORRECTION,
            size_bytes=287_926_944,
            description=(
                "Lightweight Local Polish model for fast, short edits on low-memory Macs. "
                "Choose it when speed matters more than complex corrections. "
                "Apache-2.0, 4-bit quantised."
            ),
            tags=("correction", "polish", "light", "on-device", "mlx"),
            dir_name=LIGHT_CORRECTION_MODEL_ID,
            required_files=tuple(item[0] for item in _MLX_0_5_FILES),
            languages=None,
            files=_mlx_model_files(_MLX_0_5_REPO, _MLX_0_5_REVISION, _MLX_0_5_FILES),
            min_ram_mb=2048,
            repo_url=f"{_HF}/{_MLX_0_5_REPO}",
        ),
    )


def _gguf_correction_entries() -> tuple[CatalogEntry, ...]:
    """Windows Local Polish entries backed by llama.cpp GGUF models."""
    return (
        CatalogEntry(
            id=DEFAULT_CORRECTION_MODEL_ID,
            name="Qwen2.5 1.5B Instruct",
            model_type=ModelType.CORRECTION,
            engine=ENGINE_CORRECTION,
            size_bytes=1_117_320_736,
            description=(
                "Recommended Local Polish model. Reliably resolves spoken corrections and "
                "rewrites tone on Windows. Apache-2.0, 4-bit GGUF."
            ),
            tags=("correction", "polish", "default", "recommended", "on-device", "gguf"),
            dir_name=DEFAULT_CORRECTION_MODEL_ID,
            required_files=("qwen2.5-1.5b-instruct-q4_k_m.gguf",),
            languages=None,
            files=(
                ModelFile(
                    name="qwen2.5-1.5b-instruct-q4_k_m.gguf",
                    url=(
                        f"{_HF}/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/"
                        "91cad51170dc346986eccefdc2dd33a9da36ead9/"
                        "qwen2.5-1.5b-instruct-q4_k_m.gguf"
                    ),
                    sha256="6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
                    size_bytes=1_117_320_736,
                ),
            ),
            platforms=("win32",),
            min_ram_mb=4096,
            repo_url=f"{_HF}/Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        ),
        CatalogEntry(
            id=LIGHT_CORRECTION_MODEL_ID,
            name="Qwen2.5 0.5B Instruct",
            model_type=ModelType.CORRECTION,
            engine=ENGINE_CORRECTION,
            size_bytes=491_400_032,
            description=(
                "Lightweight Local Polish model for fast, short edits on low-memory PCs. "
                "Choose it when speed matters more than complex corrections. "
                "Apache-2.0, 4-bit GGUF."
            ),
            tags=("correction", "polish", "light", "on-device", "gguf"),
            dir_name=LIGHT_CORRECTION_MODEL_ID,
            required_files=("qwen2.5-0.5b-instruct-q4_k_m.gguf",),
            languages=None,
            files=(
                ModelFile(
                    name="qwen2.5-0.5b-instruct-q4_k_m.gguf",
                    url=(
                        f"{_HF}/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/"
                        "9217f5db79a29953eb74d5343926648285ec7e67/"
                        "qwen2.5-0.5b-instruct-q4_k_m.gguf"
                    ),
                    sha256="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
                    size_bytes=491_400_032,
                ),
            ),
            platforms=("win32",),
            min_ram_mb=2048,
            repo_url=f"{_HF}/Qwen/Qwen2.5-0.5B-Instruct-GGUF",
        ),
    )


_CORRECTION_ENTRIES: Final[tuple[CatalogEntry, ...]] = (
    _mlx_correction_entries() if _IS_APPLE_SILICON else _gguf_correction_entries()
)


MODEL_CATALOG: Final[tuple[CatalogEntry, ...]] = (
    CatalogEntry(
        id=DEFAULT_SPEECH_MODEL_ID,
        name="Phonon 2.5 English",
        model_type=ModelType.PHONON,
        engine=ENGINE_PHONON,
        size_bytes=177_757_399,
        description=(
            "Fermion Research Phonon 2.5 for fast English dictation, running locally on "
            "Apple Silicon and CPU."
        ),
        tags=("phonon", "default", "recommended", "english-only", "on-device"),
        dir_name=DEFAULT_SPEECH_MODEL_ID,
        required_files=_PHONON_FILES,
        languages=("en",),
        measure_size=True,
        archive=ModelFile(
            name="phonon-2.5-en.bps.tar.zst",
            url=(
                f"{_HF}/FermionResearch/Phonon-2.5-English/resolve/"
                "da200358d638886bc96c758c672ad5568828b119/phonon-2.5-en.bps.tar.zst"
            ),
            sha256="6bd8119ac5a637e5ece0666f5c1e43dbcd99e1c36b3d0ef3ec5f9b58260a9dd4",
            size_bytes=163_693_770,
        ),
        file_sha256=(
            ("config.json", "9e5dfcc4e49a6c169d53540f07f4115e591007759b835132c849166b235dac95"),
            ("model.fermion", "c57119c0f04756932acc1d60d90506346e3708d69f00e654084acc7fe507fe27"),
            (
                "packed_manifest.json",
                "9584d9ad34be1fd5fa1347310fc8c37cd7ee185e10036b2b3615c9f989759ae0",
            ),
        ),
        file_sizes=(
            ("config.json", 277_503),
            ("model.fermion", 177_479_389),
            ("packed_manifest.json", 507),
        ),
        min_ram_mb=1024,
        min_free_disk_mb=400,
        requires_worker="phonon",
        repo_url=f"{_HF}/FermionResearch/Phonon-2.5-English",
    ),
    CatalogEntry(
        id=PHONON_MODEL_ID,
        name=PHONON_DISPLAY_NAME,
        model_type=ModelType.PHONON,
        engine=ENGINE_PHONON,
        size_bytes=177_716_675,
        description=(
            "Fermion Research Phonon-2 (Parakeet TDT 0.6B v3, 5-level quantised). "
            "Fastest and most accurate on CPU. English only."
        ),
        tags=("phonon", "english-only", "cpu"),
        dir_name=PHONON_MODEL_ID,
        required_files=_PHONON_FILES,
        languages=("en",),
        measure_size=True,
        archive=_PHONON_ARCHIVE,
        file_sha256=_PHONON_SHA256,
        file_sizes=_PHONON_FILE_SIZES,
        min_ram_mb=1024,
        min_free_disk_mb=400,
        requires_worker="phonon",
        repo_url=f"{_HF}/{_PHONON_REPO}",
    ),
    CatalogEntry(
        id="whisper-tiny",
        name="Whisper Tiny",
        model_type=ModelType.WHISPER,
        engine=ENGINE_WHISPER,
        size_bytes=78_203_619,
        description="Fastest model, lowest accuracy.  Best for simple commands.",
        tags=("whisper", "tiny"),
        dir_name="tiny",
        required_files=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
        files=_whisper_files("tiny"),
        min_ram_mb=1024,
        gpu_optional=True,
        repo_url=f"{_HF}/Systran/faster-whisper-tiny",
    ),
    CatalogEntry(
        id="whisper-base",
        name="Whisper Base",
        model_type=ModelType.WHISPER,
        engine=ENGINE_WHISPER,
        size_bytes=147_882_941,
        description="Good balance of speed and accuracy for most use cases.",
        tags=("whisper", "base"),
        dir_name="base",
        required_files=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
        files=_whisper_files("base"),
        min_ram_mb=1024,
        gpu_optional=True,
        repo_url=f"{_HF}/Systran/faster-whisper-base",
    ),
    CatalogEntry(
        id=FALLBACK_SPEECH_MODEL_ID,
        name="Whisper Small",
        model_type=ModelType.WHISPER,
        engine=ENGINE_WHISPER,
        size_bytes=486_212_372,
        description="Multilingual fallback with a good balance of accuracy and speed.",
        tags=("whisper", "small", "fallback"),
        dir_name="small",
        required_files=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
        files=_whisper_files("small"),
        min_ram_mb=2048,
        gpu_optional=True,
        repo_url=f"{_HF}/Systran/faster-whisper-small",
    ),
    CatalogEntry(
        id=KOKORO_MODEL_ID,
        name="Kokoro-82M",
        model_type=ModelType.VOICE,
        engine=ENGINE_VOICE,
        size_bytes=114_247_983,
        description=(
            "Kokoro-82M text-to-speech model (8-bit ONNX) and the 41-voice pack. "
            "Powers Ground Control Voice answers."
        ),
        tags=("voice", "kokoro", "tts", "cpu"),
        dir_name=KOKORO_MODEL_ID,
        required_files=("model_q8f16.onnx", "voices-v1.0.bin"),
        files=_KOKORO_FILES,
        min_ram_mb=1024,
        requires_worker="voice",
        repo_url=f"{_HF}/hexgrad/Kokoro-82M",
    ),
    # ------------------------------------------------------------------
    # On-device correction / tone models (selected per platform)
    # ------------------------------------------------------------------
    *_CORRECTION_ENTRIES,
)

# Backwards-compatible name: the catalog always covered speech and voice entries
# and now also includes text-correction models.
SPEECH_CATALOG: Final[tuple[CatalogEntry, ...]] = MODEL_CATALOG

_CATALOG_BY_ID: Final[dict[str, CatalogEntry]] = {entry.id: entry for entry in MODEL_CATALOG}
_CATALOG_IDS: Final = frozenset(_CATALOG_BY_ID)
_SPEECH_MODEL_IDS: Final = frozenset(
    entry.id for entry in MODEL_CATALOG if entry.model_type in (ModelType.WHISPER, ModelType.PHONON)
)


def get_catalog_entry(model_id: str) -> CatalogEntry | None:
    """Return the catalog entry for *model_id*, or ``None`` when it is not in the catalog."""
    return _CATALOG_BY_ID.get(model_id)


def normalize_speech_model_id(value: str) -> str:
    """Return the registry id for *value*, accepting a legacy bare Whisper size.

    Ids that already carry the ``whisper-`` prefix and other catalog ids pass through
    unchanged; anything else is treated as a bare Whisper size.
    """
    if value in _SPEECH_MODEL_IDS or value in _CATALOG_IDS or value.startswith(WHISPER_ID_PREFIX):
        return value
    return f"{WHISPER_ID_PREFIX}{value}"
