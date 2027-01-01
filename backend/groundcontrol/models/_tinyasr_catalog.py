"""Pinned Telegram TinyASR runtime packs for the on-demand model catalog.

The upstream ``models.json`` is the runtime compatibility authority. The 37 packs
below are copied from that file at the pinned Hugging Face revision. The repository
also contains an unlisted ``en-fa.tzf.gz`` file and float32 training checkpoints;
neither is a selectable inference model in this release.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from groundcontrol.models._types import ENGINE_TINYASR, ModelFile, ModelType

if TYPE_CHECKING:
    from groundcontrol.models._catalog import CatalogEntry

TINYASR_REPO: Final = "TelegramMessenger/TinyASR"
TINYASR_REVISION: Final = "688bb321efd4609a4ff1378647faba0a6ce4e48e"
TINYASR_RUNTIME_VERSION: Final = 10
TINYASR_REPO_URL: Final = f"https://huggingface.co/{TINYASR_REPO}"
_MODEL_BASE_URL: Final = f"https://huggingface.co/{TINYASR_REPO}/resolve/{TINYASR_REVISION}/models"

_TINYASR_HELPERS: Final[tuple[ModelFile, ...]] = (
    ModelFile(
        name="silero_vad.onnx.gz",
        url=f"{_MODEL_BASE_URL}/silero_vad.onnx.gz",
        sha256="4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
        size_bytes=1_936_861,
    ),
    ModelFile(
        name="tinylid.bin.gz",
        url=f"{_MODEL_BASE_URL}/tinylid.bin.gz",
        sha256="40237963d6012b31ac8a62a3efe887f0a1a1a07ed6dd99bf0b3e48b739029876",
        size_bytes=3_877_996,
    ),
    ModelFile(
        name="tinypar.tpar.gz",
        url=f"{_MODEL_BASE_URL}/tinypar.tpar.gz",
        sha256="cc84c450dd4e4fd84932e09f1e4154cced22ce2026a2e949d26ceeca072a4d50",
        size_bytes=714_826,
    ),
)
_HELPER_BYTES: Final = sum(file.size_bytes for file in _TINYASR_HELPERS)

# pack slug, human title, exact recognition codes from models.json, compressed bytes, gzip SHA-256.
_TINYASR_PACKS: Final[tuple[tuple[str, str, tuple[str, ...], int, str], ...]] = (
    (
        "en-ru-uk",
        "English, Russian & Ukrainian",
        ("en", "ru", "uk"),
        33_400_935,
        "5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53",
    ),
    (
        "en-es-it-pt",
        "Spanish, Italian & Portuguese",
        ("es", "it", "pt"),
        32_201_841,
        "7f2dcfcf16abd076769291aff538afa48ae08697c1ec69b90c7b9896f28b2e20",
    ),
    (
        "fr-de",
        "French & German",
        ("fr", "de"),
        32_274_593,
        "bad824503ae2250abab9004e36e863746e540209e01200a2294314e185a6b226",
    ),
    (
        "pl-cs-sk",
        "Polish, Czech & Slovak",
        ("pl", "cs", "sk"),
        31_813_763,
        "66ecf9a7b787e9dc77e8b1eb56357e38f309101ea8c531825b34961f8da891fd",
    ),
    (
        "nl-sv-no-da-is-af",
        "Dutch, Swedish, Norwegian, Danish, Icelandic & Afrikaans",
        ("nl", "sv", "no-Bokmål", "no-Nynorsk", "da", "is", "af"),
        38_278_216,
        "f3953e13b986071c11fc333ae6d9ca973fc0a67e9364fb5203e4ac7082e8d234",
    ),
    (
        "ro-sq",
        "Romanian & Albanian",
        ("ro", "sq"),
        36_809_390,
        "3ded1e7a2330cf38ebabbf1521d90f91ab6f3c32fbf01be009910fc190546d91",
    ),
    (
        "hu-fi-et",
        "Hungarian, Finnish & Estonian",
        ("hu", "fi", "et"),
        37_774_766,
        "1a9748a89206e1dd0d34111d36e9c26e6ce81118da9258287601adcaaebca353",
    ),
    (
        "el",
        "Greek",
        ("el",),
        35_845_004,
        "d3f8672c1908d2bcc34c92ee33b32ea89deea0c0e94559b923d5b4a7f3cc2361",
    ),
    (
        "bg-sr-hr-bs-sl-mk",
        "Bulgarian, Serbian, Croatian, Bosnian, Slovenian & Macedonian",
        ("bg", "sr", "sr-Latn", "hr", "bs", "sl", "mk"),
        36_792_910,
        "5a0818f88129b4ca15a6e5684901329a056661d9b8b8025d69ac8bb242d9d189",
    ),
    (
        "be",
        "Belarusian",
        ("be",),
        36_771_925,
        "550c75a2e67f7d9a8f9a294a30d174ea3d4e6823035ce7905581f034c406f744",
    ),
    (
        "lt-lv",
        "Lithuanian & Latvian",
        ("lt", "lv"),
        36_807_639,
        "908d833e27a77289c20ff114b9567e45836d33eb7b79af037df649906b7d6991",
    ),
    (
        "hi-mr-ur",
        "Hindi, Marathi & Urdu",
        ("hi", "hi-Deva", "mr", "mr-Deva", "ur"),
        31_845_582,
        "e3e961db0dfb0fc7508b70015280a1e7aae97d5a458840ca08b7d475e59a94ed",
    ),
    (
        "bn",
        "Bengali",
        ("bn",),
        35_834_382,
        "acf676cdf33b97072f83224a5af7af105f1a4d86d7e448b6a4afc5d387cba791",
    ),
    (
        "gu-bn-pa-si-or-as",
        "Gujarati, Punjabi, Sinhala, Odia & Assamese",
        ("gu", "pa", "si", "or", "as"),
        38_290_793,
        "5199fb8981ed019731d7baa1b078043607814b9c10ee76f0ef741a4583d9c83d",
    ),
    (
        "ta-te-kn-ml",
        "Tamil, Telugu, Kannada & Malayalam",
        ("ta", "te", "kn", "ml"),
        38_749_394,
        "650a602c38c3472f0edc7aed79419fa059dc1b8887dc2e49e2333503add04853",
    ),
    (
        "zh",
        "Chinese (Simplified & Traditional)",
        ("zh-Hans", "zh-Hant"),
        37_248_428,
        "533cd1ccf30fc6f4e0308dfa81f80f0323bacc51a927c1850a24e7a8e176bb59",
    ),
    (
        "ja",
        "Japanese",
        ("ja", "ja-Hira", "ja-Kana"),
        38_764_152,
        "a45ae9ceefd835f445129186d305162ee40a2c7603b2c8bd762e4a51cbb303d7",
    ),
    (
        "yue",
        "Cantonese",
        ("yue",),
        39_728_127,
        "8e7cce5aed5c546930259bb7f0eb5073b72194c2a403775b5b30e00c32fec29e",
    ),
    (
        "ko",
        "Korean",
        ("ko",),
        37_771_646,
        "90628502ceb88b0d06f7d47a0d01f2a2c5be7ff5df940050c8a58837396a24f0",
    ),
    (
        "ar",
        "Arabic",
        (
            "ar",
            "ar-EG",
            "ar-Levantine",
            "ar-Gulf",
            "ar-IQ",
            "ar-MA",
            "ar-DZ",
            "ar-TN",
            "ar-LY",
            "ar-SD",
            "ar-YE",
            "ar-MR",
        ),
        31_288_180,
        "ab77dcb6a17fd2b4b0d0ecf1534f6b1147ab28dbabcd6e5a4c4340bdd5eeb4e3",
    ),
    (
        "fa",
        "Persian",
        ("fa",),
        35_815_690,
        "88dce8f9af55e337f325834222808017fe5764a35e5a8ac52375b4779808e71f",
    ),
    (
        "am",
        "Amharic",
        ("am",),
        36_730_123,
        "51a75b6df8bdc1b1d220015c5a9849499dfe63b8e1c59b7e9d4fa5777f6bb827",
    ),
    (
        "ku",
        "Kurdish (Kurmanji & Sorani)",
        ("ku-Kurmanji", "ku-Sorani"),
        36_787_158,
        "142e1985f19571e75761fecd7d40d27d67f6c21090e4245cdebbb28205b08ae8",
    ),
    (
        "he",
        "Hebrew",
        ("he",),
        37_799_563,
        "dcda824d137c690816796803af6dfccaab82beb3a1d9387e446803b12aa2d365",
    ),
    (
        "id-ms",
        "Indonesian & Malay",
        ("id", "ms"),
        31_307_736,
        "5f4dc3a9a59b4ffbac3dfcef3cbd487c1859cb3967f38c1400e7a85230ae7eac",
    ),
    (
        "vi",
        "Vietnamese",
        ("vi",),
        36_794_068,
        "57435cb0ccc03aabd571b15fe550dcb5474f7abc75d4e7f541aaa7d5cf6d25fe",
    ),
    (
        "th-lo",
        "Thai & Lao",
        ("th", "lo"),
        36_804_870,
        "0293cfe94a3a344c308365e348570427d6436f7bcc737da961d69eedc4c2b7d8",
    ),
    (
        "my",
        "Burmese",
        ("my",),
        35_838_550,
        "d0deec7b8c745e5f66424c3b98e745d300b0c5f881372a040216dfcbdffda7ce",
    ),
    (
        "en-km",
        "Khmer",
        ("km",),
        30_127_841,
        "3c967ecf85208ef859f8610084df306b844f01a82f072aeda1413f960774d590",
    ),
    (
        "tr-az",
        "Turkish & Azerbaijani",
        ("tr", "az"),
        31_313_496,
        "8c24de3262e4615cb0734a32be7ebf9e48eaddf60d9a9bfd4f95d16bb0691a78",
    ),
    (
        "uz",
        "Uzbek (Latin, Mixed & Cyrillic)",
        ("uz-Latn", "uz-Latin-Russian", "uz-Cyrl"),
        34_192_838,
        "28593eb4d94907077162a508c3953913e25ee1ae7e1c49888812e86e4a955546",
    ),
    (
        "kk-ky",
        "Kazakh & Kyrgyz",
        ("kk", "ky"),
        37_766_858,
        "9af0bc3bb49824d7c5e02a9f81118b19d5d8984af75479a8ab18e8e0ccc7bd12",
    ),
    (
        "tg",
        "Tajik",
        ("tg",),
        36_742_394,
        "362f72d70df36b7c7dfeb78b440165d2c3035468dcb39eed0997aa371ebe2f69",
    ),
    (
        "tk",
        "Turkmen",
        ("tk",),
        36_778_359,
        "17c8a03f92f6a80f3d20536fea81b685b8fe801f7b2226c767cf0f27fb27c967",
    ),
    (
        "mn",
        "Mongolian",
        ("mn",),
        36_715_471,
        "4ad0c074a4996f2e7de27a96504b5967fb53dc218b1c701c7c7b34d87f50f295",
    ),
    (
        "tt-ba",
        "Tatar & Bashkir",
        ("tt", "ba"),
        37_754_681,
        "3417ec872ce7cd9fff0935534a01d788d05b66d5c3e1b6c84f2b46d020442052",
    ),
    (
        "ka-hy",
        "Armenian & Georgian",
        ("ka", "hy"),
        36_813_389,
        "28977ea8f4dae34968e1bc8f717dc8c34773fdbad97e5991c4fa369e22e5d73b",
    ),
)

_PACK_LANGUAGES: Final[dict[str, tuple[str, ...]]] = {
    pack: languages for pack, _title, languages, _size, _sha in _TINYASR_PACKS
}


def tinyasr_pack_languages(stem: str) -> tuple[str, ...] | None:
    """Return the official language codes for a TinyASR pack filename stem, if known."""
    normalized = stem.strip().lower()
    for suffix in (".tzf.gz", ".tzf"):
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)]
            break
    if normalized.startswith("tinyasr-"):
        normalized = normalized[len("tinyasr-") :]
    return _PACK_LANGUAGES.get(normalized)


def tinyasr_catalog_entries() -> tuple[CatalogEntry, ...]:
    """Build the pinned TinyASR catalog entries from the upstream pack manifest."""
    from groundcontrol.models._catalog import CatalogEntry

    entries: list[CatalogEntry] = []
    for pack, title, languages, pack_bytes, pack_sha in _TINYASR_PACKS:
        pack_file = ModelFile(
            name=f"{pack}.tzf.gz",
            url=f"{_MODEL_BASE_URL}/{pack}.tzf.gz",
            sha256=pack_sha,
            size_bytes=pack_bytes,
        )
        files = (pack_file, *_TINYASR_HELPERS)
        tags: tuple[str, ...] = (
            "tinyasr",
            "telegram",
            "pack",
            "cpu",
            "multilingual" if len(languages) > 1 else "single-language",
        )
        entries.append(
            CatalogEntry(
                id=f"tinyasr-{pack}",
                name=f"TinyASR {title}",
                model_type=ModelType.TINYASR,
                engine=ENGINE_TINYASR,
                size_bytes=pack_bytes + _HELPER_BYTES,
                description=(
                    f"Telegram TinyASR INT4 pack for {title}. Fast CPU transcription "
                    "with punctuation and word timestamps."
                ),
                tags=tags,
                dir_name=f"tinyasr-{pack}",
                required_files=(
                    f"{pack}.tzf.gz",
                    "silero_vad.onnx.gz",
                    "tinylid.bin.gz",
                    "tinypar.tpar.gz",
                ),
                languages=languages,
                measure_size=True,
                files=files,
                platforms=("darwin",),
                min_ram_mb=1024,
                min_free_disk_mb=512,
                requires_worker="tinyasr",
                repo_url=TINYASR_REPO_URL,
            )
        )
    return tuple(entries)


def tinyasr_catalog_summary() -> dict[str, Any]:
    """Return lightweight counts used by tests and diagnostics."""
    codes = {code for _pack, _title, langs, _size, _sha in _TINYASR_PACKS for code in langs}
    helpers = {
        file.name: {"size": file.size_bytes, "sha256": file.sha256} for file in _TINYASR_HELPERS
    }
    return {"packs": len(_TINYASR_PACKS), "codes": len(codes), "helpers": helpers}
