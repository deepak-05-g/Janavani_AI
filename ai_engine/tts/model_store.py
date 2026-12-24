"""Locate and verify locally provisioned Kannada TTS checkpoints."""

import json
import os
from pathlib import Path

from .errors import TtsModelUnavailableError

MMS_MODEL_ID = "facebook/mms-tts-kan"
MMS_MODEL_REVISION = "30e3c5d533e8c559c10bf0d25637fea51b95bd7c"
MMS_MODEL_LICENSE = "CC-BY-NC-4.0"
MMS_REQUIRED_FILES = (
    "config.json",
    "model.safetensors",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "vocab.json",
)
DEFAULT_TTS_HUB_CACHE = Path.home() / ".cache" / "janavani-ai" / "tts-hub"
DEFAULT_AUDIO_CACHE = Path.home() / ".cache" / "janavani-ai" / "tts-cache"

INDIC_TTS_REPO_URL = "https://github.com/AI4Bharat/Indic-TTS"
INDIC_TTS_RELEASE_URL = "https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release"
INDIC_TTS_LICENSE = "MIT"
INDIC_TTS_FILES = (
    "fastpitch/best_model.pth",
    "fastpitch/config.json",
    "hifigan/best_model.pth",
    "hifigan/config.json",
)

MMS_SETUP_HINT = "See ai_engine/tts/README.md or run: python -m ai_engine.tts download-mms"


def tts_hub_cache_directory(cache_dir: str | Path | None = None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir).expanduser().resolve()
    env_dir = os.environ.get("JANAVANI_TTS_DIR") or os.environ.get("HF_HUB_CACHE")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return DEFAULT_TTS_HUB_CACHE.expanduser().resolve()


def audio_cache_directory(cache_dir: str | Path | None = None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir).expanduser().resolve()
    env_dir = os.environ.get("JANAVANI_TTS_AUDIO_CACHE")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return DEFAULT_AUDIO_CACHE.expanduser().resolve()


def resolve_mms_snapshot(cache_dir: str | Path | None = None) -> Path:
    hub = tts_hub_cache_directory(cache_dir)
    repo_dir = hub / ("models--" + MMS_MODEL_ID.replace("/", "--"))
    return repo_dir / "snapshots" / MMS_MODEL_REVISION


def verify_local_mms_model(cache_dir: str | Path | None = None) -> Path:
    """Verify the pinned local MMS-TTS Kannada snapshot without executing external code."""
    snapshot = resolve_mms_snapshot(cache_dir)
    missing = [name for name in MMS_REQUIRED_FILES if not (snapshot / name).is_file()]
    if missing:
        raise TtsModelUnavailableError(
            f"Missing MMS-TTS Kannada files in {snapshot}: {', '.join(missing)}. {MMS_SETUP_HINT}"
        )
    try:
        unexpected_py = list(snapshot.rglob("*.py"))
        if unexpected_py:
            raise TtsModelUnavailableError("The MMS-TTS snapshot contains unexpected Python files.")
        config = json.loads((snapshot / "config.json").read_text(encoding="utf-8"))
        if config.get("model_type") != "vits" or "VitsModel" not in (config.get("architectures") or []):
            raise TtsModelUnavailableError("Unexpected MMS-TTS configuration; expected VitsModel.")
    except (OSError, TypeError, ValueError) as exc:
        raise TtsModelUnavailableError("Could not validate local MMS-TTS configuration.") from exc
    return snapshot


def download_mms_model(cache_dir: str | Path | None = None) -> Path:
    """Download the pinned facebook/mms-tts-kan safetensors checkpoint into the local TTS cache."""
    hub = tts_hub_cache_directory(cache_dir)
    hub.mkdir(parents=True, exist_ok=True)
    try:
        from huggingface_hub import snapshot_download
    except (ImportError, OSError) as exc:
        raise TtsModelUnavailableError("Install huggingface-hub before downloading the MMS-TTS model.") from exc

    snapshot_download(
        MMS_MODEL_ID,
        revision=MMS_MODEL_REVISION,
        cache_dir=str(hub),
        allow_patterns=[*MMS_REQUIRED_FILES, "README.md"],
    )
    return verify_local_mms_model(hub)


def verify_local_indic_tts_dir(model_dir: str | Path) -> Path:
    """Verify locally extracted AI4Bharat Indic-TTS Kannada FastPitch + HiFi-GAN artifacts."""
    root = Path(model_dir).expanduser().resolve()
    missing = [rel for rel in INDIC_TTS_FILES if not (root / rel).is_file()]
    if missing:
        raise TtsModelUnavailableError(
            f"Missing AI4Bharat Indic-TTS Kannada files in {root}: {', '.join(missing)}. "
            f"Download kn.zip from {INDIC_TTS_RELEASE_URL}."
        )
    return root
