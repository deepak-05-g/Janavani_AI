"""Time local inference and report the process's peak resident memory."""

import json
import math
import platform
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import perf_counter

from .errors import TranslationError
from .model_store import MODEL_ID, MODEL_REVISION
from .translator import SOURCE_LANGUAGE, TARGET_LANGUAGE, Translator

DEFAULT_DATASET = Path(__file__).with_name("data") / "fictional_form_answers.jsonl"
_DATASET_FIELDS = ("id", "form", "field", "kannada", "reference_english")


def peak_rss_mib() -> float:
    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset / (1024**2)

    import resource

    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak_rss / (1024**2 if sys.platform == "darwin" else 1024)


def elapsed_ms(start: float) -> float:
    return (perf_counter() - start) * 1000


def load_dataset(path: Path) -> list[dict[str, str]]:
    rows = []
    identifiers = set()
    try:
        with path.open(encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError as exc:
                    raise TranslationError(f"Invalid JSON on dataset line {number}.") from exc
                if not isinstance(row, dict) or not all(
                    isinstance(row.get(key), str) and row[key].strip() for key in _DATASET_FIELDS
                ):
                    raise TranslationError(f"Missing or invalid fields on dataset line {number}.")
                if row["id"] in identifiers:
                    raise TranslationError(f"Duplicate ID on dataset line {number}.")
                identifiers.add(row["id"])
                rows.append({key: row[key] for key in _DATASET_FIELDS})
    except (OSError, UnicodeError) as exc:
        raise TranslationError("Could not read the dataset as a UTF-8 JSON Lines file.") from exc
    if not rows:
        raise TranslationError("The benchmark dataset is empty.")
    return rows


def _percentile(sorted_values: list[float], fraction: float) -> float | None:
    if not sorted_values:
        return None
    return round(sorted_values[math.ceil(len(sorted_values) * fraction) - 1], 3)


def run_benchmark(translator: Translator, dataset: Path) -> dict:
    rows = load_dataset(dataset)
    start = perf_counter()
    device = translator.load()
    load_ms = elapsed_ms(start)
    rss_after_load = peak_rss_mib()

    start = perf_counter()
    first_inference_error = None
    try:
        translator.translate(rows[0]["kannada"])
    except TranslationError as exc:
        first_inference_error = str(exc)
    first_inference_ms = elapsed_ms(start)

    durations = []
    results = []
    for row in rows:
        start = perf_counter()
        try:
            output = translator.translate(row["kannada"])
        except TranslationError as exc:
            results.append({**row, "error": str(exc)})
            continue
        duration = elapsed_ms(start)
        durations.append(duration)
        results.append({**row, "model_output": output, "latency_ms": round(duration, 3)})

    runtimes = {}
    for package in ("torch", "transformers", "indictranstoolkit"):
        try:
            runtimes[package] = version(package)
        except PackageNotFoundError:
            runtimes[package] = None
    durations.sort()
    return {
        "model": MODEL_ID,
        "revision": MODEL_REVISION,
        "source_language": SOURCE_LANGUAGE,
        "target_language": TARGET_LANGUAGE,
        "device": device,
        "system": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "python": platform.python_version(),
        "runtimes": runtimes,
        "dataset": str(dataset),
        "samples": len(rows),
        "successful": len(durations),
        "failed": len(rows) - len(durations),
        "model_load_ms": round(load_ms, 3),
        "first_inference_ms": round(first_inference_ms, 3),
        "first_inference_error": first_inference_error,
        "warm_latency_p50_ms": _percentile(durations, 0.50),
        "warm_latency_p95_ms": _percentile(durations, 0.95),
        "process_peak_rss_after_load_mib": round(rss_after_load, 2),
        "process_peak_rss_mib": round(peak_rss_mib(), 2),
        "results": results,
    }
