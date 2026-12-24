"""Validate a reviewed IndicConformer snapshot in a dedicated Hub cache."""

import hashlib
import json
import os
import re
from pathlib import Path

from .errors import SpeechRecognitionError

MODEL_ID = "ai4bharat/indic-conformer-600m-multilingual"
MODEL_REVISION = "2a77d305038dfc502fd9464e7d028b90381976cb"
DEFAULT_CACHE = Path.home() / ".cache" / "janavani-ai" / "asr-hub"
REVIEW_NAME = "janavani-indicconformer-review.json"
MODEL_CODE = ("model_onnx.py", "model_onnx_1b_batched_rnnt.py", "model_ts.py")
REVIEWED_FILES = (*MODEL_CODE, "config.json", "assets/preprocessor.ts")
CTC_ASSETS = (
    "assets/encoder.onnx",
    "assets/ctc_decoder.onnx",
    "assets/language_masks.json",
    "assets/vocab.json",
)
SETUP = "See ai_engine/asr/README.md for the pinned checkpoint and review steps."


def cache_directory() -> Path:
    return Path(os.environ.get("HF_HUB_CACHE") or DEFAULT_CACHE).expanduser().resolve()


def _cached_repo(cache: Path) -> Path:
    return cache / ("models--" + MODEL_ID.replace("/", "--"))


def _fingerprint(cache: Path) -> dict:
    snapshot = _cached_repo(cache) / "snapshots" / MODEL_REVISION
    missing = [name for name in (*REVIEWED_FILES, *CTC_ASSETS) if not (snapshot / name).is_file()]
    if missing:
        raise SpeechRecognitionError(f"Missing IndicConformer snapshot files in {snapshot}. {SETUP}")

    try:
        python_files = {file.relative_to(snapshot).as_posix() for file in snapshot.rglob("*.py")}
        if python_files != set(MODEL_CODE):
            raise SpeechRecognitionError("The ASR snapshot contains unexpected Python files.")
        config = json.loads((snapshot / "config.json").read_text(encoding="utf-8"))
        mapping = config["auto_map"]
        allowed_modules = {Path(name).stem for name in MODEL_CODE}
        if "AutoModel" not in mapping:
            raise SpeechRecognitionError("The ASR snapshot has no AutoModel entry.")
        for key, reference in mapping.items():
            if key not in ("AutoConfig", "AutoModel") or not isinstance(reference, str):
                raise SpeechRecognitionError("The ASR config has an unsupported custom class entry.")
            module, _, name = reference.partition(".")
            if module not in allowed_modules or not re.fullmatch(r"[A-Za-z_]\w*", name):
                raise SpeechRecognitionError("The ASR config references code outside the reviewed snapshot.")
        hashes = {
            name: hashlib.sha256((snapshot / name).read_bytes()).hexdigest()
            for name in REVIEWED_FILES
        }
    except (AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
        raise SpeechRecognitionError("Could not read the ASR model source and config.") from exc
    return {"model_id": MODEL_ID, "revision": MODEL_REVISION, "sha256": hashes}


def _check_main_ref(cache: Path, *, create: bool = False) -> None:
    # Compatibility with wrapper asset lookups that may omit an explicit revision.
    ref = _cached_repo(cache) / "refs" / "main"
    try:
        if create and not ref.exists():
            ref.parent.mkdir(parents=True, exist_ok=True)
            try:
                with ref.open("x", encoding="ascii") as handle:
                    handle.write(MODEL_REVISION)
            except FileExistsError:
                pass
        if ref.read_text(encoding="ascii").strip() != MODEL_REVISION:
            raise SpeechRecognitionError("The cached main ref points to another revision. Use a fresh ASR cache.")
    except (OSError, UnicodeError) as exc:
        raise SpeechRecognitionError(f"Could not use the pinned ASR cache ref. {SETUP}") from exc


def record_review(cache: Path) -> Path:
    """Record checksums after a reviewer has inspected the pinned snapshot."""
    fingerprint = _fingerprint(cache)
    _check_main_ref(cache, create=True)
    record = _cached_repo(cache) / REVIEW_NAME
    try:
        with record.open("x", encoding="utf-8") as handle:
            json.dump(fingerprint, handle, indent=2)
            handle.write("\n")
    except FileExistsError as exc:
        raise SpeechRecognitionError("An ASR review record already exists in this cache.") from exc
    except OSError as exc:
        raise SpeechRecognitionError("Could not save the ASR review record.") from exc
    return record


def verify_review(cache: Path) -> None:
    fingerprint = _fingerprint(cache)
    try:
        record = json.loads((_cached_repo(cache) / REVIEW_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SpeechRecognitionError(f"A local IndicConformer code review record is required. {SETUP}") from exc
    if record != fingerprint:
        raise SpeechRecognitionError("ASR source, configuration, or TorchScript differs from the review record.")
    _check_main_ref(cache)
