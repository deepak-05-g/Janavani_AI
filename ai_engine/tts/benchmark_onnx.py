"""Benchmark a local MMS Kannada ONNX export with the CPU execution provider."""

import argparse
import json
import statistics
from pathlib import Path
from time import perf_counter

from .errors import TtsModelUnavailableError
from .export_onnx import TEST_TEXTS, _peak_rss_mib
from .model_store import verify_local_mms_model


def benchmark_model(
    model_path: Path, repeats: int = 5, cache_dir: Path | None = None
) -> dict:
    if repeats < 1:
        raise ValueError("repeats must be at least one.")
    model_path = model_path.expanduser().resolve()
    if not model_path.is_file():
        raise TtsModelUnavailableError(f"ONNX model file not found: {model_path}")
    snapshot = verify_local_mms_model(cache_dir)
    try:
        import onnxruntime as ort
        from transformers import AutoTokenizer
    except (ImportError, OSError) as exc:
        raise TtsModelUnavailableError(
            "Install the local Transformers and ONNX Runtime dependencies first."
        ) from exc

    tokenizer = AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)
    session_start = perf_counter()
    session = ort.InferenceSession(
        str(model_path), providers=["CPUExecutionProvider"]
    )
    session_load_ms = round((perf_counter() - session_start) * 1000, 3)

    results = []
    for text in TEST_TEXTS:
        tokens = tokenizer(text, return_tensors="np")
        inputs = {
            "input_ids": tokens["input_ids"],
            "attention_mask": tokens["attention_mask"],
        }
        latencies = []
        output_samples = 0
        for _ in range(repeats):
            start = perf_counter()
            waveform = session.run(["waveform"], inputs)[0]
            latencies.append((perf_counter() - start) * 1000)
            if waveform.ndim != 2 or waveform.shape[0] != 1 or waveform.shape[1] == 0:
                raise TtsModelUnavailableError("The ONNX model returned an invalid waveform shape.")
            output_samples = int(waveform.shape[1])
        results.append(
            {
                "tokens": int(tokens["input_ids"].shape[1]),
                "output_samples": output_samples,
                "latencies_ms": [round(value, 3) for value in latencies],
                "median_latency_ms": round(statistics.median(latencies), 3),
            }
        )

    return {
        "model_id": "facebook/mms-tts-kan",
        "revision": "30e3c5d533e8c559c10bf0d25637fea51b95bd7c",
        "onnx_bytes": model_path.stat().st_size,
        "runtime": f"onnxruntime {ort.__version__}, CPUExecutionProvider",
        "session_load_ms": session_load_ms,
        "repeats_per_input": repeats,
        "peak_process_rss_mib": round(_peak_rss_mib(), 2),
        "runs": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure local ONNX TTS startup, latency, and process peak RSS on CPU."
    )
    parser.add_argument("--model", type=Path, required=True, help="Local ONNX model path.")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--model-cache-dir", type=Path, help="Local MMS-TTS Hub cache.")
    args = parser.parse_args(argv)
    try:
        report = benchmark_model(args.model, args.repeats, args.model_cache_dir)
    except (TtsModelUnavailableError, ValueError) as exc:
        parser.exit(1, f"Benchmark failed: {exc}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
