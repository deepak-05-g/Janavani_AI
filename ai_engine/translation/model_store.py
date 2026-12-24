"""Locate and verify a locally provisioned IndicTrans2 checkpoint."""

import hashlib
import json
import os
from pathlib import Path

from .errors import ModelUnavailableError

MODEL_ID = "ai4bharat/indictrans2-indic-en-dist-200M"
MODEL_REVISION = "d66a2122ad6d28184f3dc3797b652bd80ae3f65f"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
REVIEW_RECORD = "janavani-reviewed-code.json"
MODEL_CODE = (
    "configuration_indictrans.py",
    "modeling_indictrans.py",
    "tokenization_indictrans.py",
)
MODEL_CONFIG = ("config.json", "tokenizer_config.json", "generation_config.json")
MODEL_DATA = ("dict.SRC.json", "dict.TGT.json", "model.SRC", "model.TGT", "model.safetensors")
SETUP_HINT = "See ai_engine/translation/README.md for checkpoint setup."


def resolve_model_dir(path: str | Path | None = None) -> Path:
    if path is not None:
        return Path(path).expanduser().resolve()
    cache_root = Path(os.getenv("JANAVANI_MODEL_DIR") or "artifacts/models").expanduser()
    return (PROJECT_ROOT / cache_root / MODEL_ID.split("/")[1] / MODEL_REVISION).resolve()


def _require_files(model_dir: Path, names: tuple[str, ...]) -> None:
    missing = [name for name in names if not (model_dir / name).is_file()]
    if missing:
        raise ModelUnavailableError(
            f"Local model files are missing from {model_dir}: {', '.join(missing)}. {SETUP_HINT}"
        )


def _review_fingerprint(model_dir: Path) -> dict:
    _require_files(model_dir, MODEL_CODE + MODEL_CONFIG)
    allowed_modules = {Path(name).stem for name in MODEL_CODE}
    try:
        python_files = {path.relative_to(model_dir).as_posix() for path in model_dir.rglob("*.py")}
        if python_files != set(MODEL_CODE):
            raise ModelUnavailableError("The model directory contains unexpected Python files.")
        for filename in MODEL_CONFIG:
            config = json.loads((model_dir / filename).read_text(encoding="utf-8"))
            auto_map = config.get("auto_map") or {}
            for value in auto_map.values():
                references = value if isinstance(value, list) else [value]
                for reference in references:
                    if reference is None:
                        continue
                    module, _, name = reference.partition(".")
                    if module not in allowed_modules or not name.isidentifier():
                        raise ModelUnavailableError(
                            "Model configuration references a class outside the expected local source files."
                        )
        hashes = {
            name: hashlib.sha256((model_dir / name).read_bytes()).hexdigest()
            for name in MODEL_CODE + MODEL_CONFIG
        }
    except (AttributeError, OSError, TypeError, ValueError) as exc:
        raise ModelUnavailableError("Could not read the local model code and configuration.") from exc
    return {"model_id": MODEL_ID, "revision": MODEL_REVISION, "sha256": hashes}


def record_review(model_dir: Path, revision: str) -> Path:
    """Record fingerprints after a reviewer has inspected the checkpoint."""
    if revision != MODEL_REVISION:
        raise ModelUnavailableError(f"The reviewed revision must be {MODEL_REVISION}.")
    fingerprint = _review_fingerprint(model_dir)
    path = model_dir / REVIEW_RECORD
    try:
        with path.open("x", encoding="utf-8") as handle:
            json.dump(fingerprint, handle, indent=2)
            handle.write("\n")
    except FileExistsError as exc:
        raise ModelUnavailableError(
            "A review record already exists. Use a fresh cache directory for a new review."
        ) from exc
    except OSError as exc:
        raise ModelUnavailableError("Could not save the local model review record.") from exc
    return path


def verify_local_model(model_dir: Path) -> None:
    _require_files(model_dir, MODEL_CODE + MODEL_CONFIG + MODEL_DATA)
    try:
        recorded = json.loads((model_dir / REVIEW_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ModelUnavailableError(f"A local code review record is required. {SETUP_HINT}") from exc
    if recorded != _review_fingerprint(model_dir):
        raise ModelUnavailableError("The model code or configuration differs from the local review record.")
