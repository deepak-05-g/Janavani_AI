"""Export the pinned local MMS Kannada VITS model for mobile runtime experiments."""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from time import perf_counter

from .errors import TtsModelUnavailableError
from .model_store import MMS_MODEL_ID, MMS_MODEL_LICENSE, MMS_MODEL_REVISION, verify_local_mms_model

TEST_TEXTS = (
    "ಹೌದು",
    "ನಿಮ್ಮ ಜಮೀನು ಎರಡೂವರೆ ಎಕರೆ ಇದು ಸರಿಯೇ",
    "ನಿಮ್ಮ ಜಮೀನು ಎರಡೂವರೆ ಎಕರೆ ಇದು ಸರಿಯೇ ದಯವಿಟ್ಟು ಪರಿಶೀಲಿಸಿ",
)


def _peak_rss_mib() -> float:
    if sys.platform == "win32":
        try:
            import psutil
        except ImportError as exc:
            raise TtsModelUnavailableError(
                "Install psutil to measure peak process memory on Windows, or run this export in WSL."
            ) from exc
        return psutil.Process().memory_info().peak_wset / (1024**2)

    import resource

    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak_rss / (1024**2 if sys.platform == "darwin" else 1024)


def export_model(output_path: Path, cache_dir: Path | None = None) -> dict:
    """Export and validate the model with local-only inputs and ONNX Runtime CPU."""
    output_path = output_path.expanduser().resolve()
    vocab_path = output_path.parent / "vocab.json"
    report_path = output_path.with_suffix(".report.json")
    if output_path.exists() or report_path.exists():
        raise TtsModelUnavailableError(
            f"Refusing to overwrite an existing export or report in {output_path.parent}."
        )

    snapshot = verify_local_mms_model(cache_dir)
    if vocab_path.exists() and vocab_path.read_bytes() != (snapshot / "vocab.json").read_bytes():
        raise TtsModelUnavailableError(f"Existing vocabulary does not match the pinned model: {vocab_path}")

    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        import numpy as np
        import onnx
        import onnxruntime as ort
        import torch
        from transformers import AutoTokenizer, VitsModel
    except (ImportError, OSError) as exc:
        raise TtsModelUnavailableError(
            "Install the local PyTorch, Transformers, ONNX, and ONNX Runtime dependencies first."
        ) from exc

    tokenizer = AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)
    model = VitsModel.from_pretrained(
        str(snapshot), local_files_only=True, use_safetensors=True
    ).eval()

    class WaveformModel(torch.nn.Module):
        def __init__(self, wrapped_model):
            super().__init__()
            self.wrapped_model = wrapped_model

        def forward(self, input_ids, attention_mask):
            return self.wrapped_model(
                input_ids=input_ids, attention_mask=attention_mask
            ).waveform

    output_path.parent.mkdir(parents=True, exist_ok=True)
    vocab_path.parent.mkdir(parents=True, exist_ok=True)
    example = tokenizer(TEST_TEXTS[1], return_tensors="pt")
    torch.manual_seed(555)
    export_start = perf_counter()
    torch.onnx.export(
        WaveformModel(model).eval(),
        (example["input_ids"], example["attention_mask"]),
        str(output_path),
        input_names=["input_ids", "attention_mask"],
        output_names=["waveform"],
        dynamic_axes={
            "input_ids": {1: "tokens"},
            "attention_mask": {1: "tokens"},
            "waveform": {1: "samples"},
        },
        opset_version=17,
        dynamo=False,
        do_constant_folding=True,
    )
    export_ms = round((perf_counter() - export_start) * 1000, 3)
    onnx.checker.check_model(str(output_path))
    shutil.copyfile(snapshot / "vocab.json", vocab_path)

    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(
        str(output_path),
        sess_options=options,
        providers=["CPUExecutionProvider"],
    )
    runs = []
    for text in TEST_TEXTS:
        tokens = tokenizer(text, return_tensors="np")
        start = perf_counter()
        waveform = session.run(
            ["waveform"],
            {
                "input_ids": tokens["input_ids"],
                "attention_mask": tokens["attention_mask"],
            },
        )[0]
        latency_ms = round((perf_counter() - start) * 1000, 3)
        if waveform.ndim != 2 or waveform.shape[0] != 1 or waveform.shape[1] == 0:
            raise TtsModelUnavailableError("The exported graph returned an invalid waveform shape.")
        if not np.isfinite(waveform).all():
            raise TtsModelUnavailableError("The exported graph returned non-finite audio samples.")
        runs.append(
            {
                "input_characters": len(text),
                "tokens": int(tokens["input_ids"].shape[1]),
                "output_samples": int(waveform.shape[1]),
                "latency_ms": latency_ms,
                "rms": round(float(np.sqrt(np.mean(np.square(waveform)))), 6),
            }
        )

    report = {
        "model_id": MMS_MODEL_ID,
        "revision": MMS_MODEL_REVISION,
        "license": MMS_MODEL_LICENSE,
        "source_weights_bytes": (snapshot / "model.safetensors").stat().st_size,
        "onnx_bytes": output_path.stat().st_size,
        "vocab_bytes": vocab_path.stat().st_size,
        "onnx_opset": 17,
        "runtime": f"onnxruntime {ort.__version__}, CPUExecutionProvider",
        "torch_version": torch.__version__,
        "export_ms": export_ms,
        "peak_process_rss_mib": round(_peak_rss_mib(), 2),
        "runs": runs,
    }
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export the pinned local MMS Kannada VITS checkpoint to a dynamic ONNX graph."
    )
    parser.add_argument("--output", type=Path, required=True, help="New ONNX file path.")
    parser.add_argument("--model-cache-dir", type=Path, help="Local MMS-TTS Hub cache.")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(export_model(args.output, args.model_cache_dir), indent=2, ensure_ascii=False))
    except TtsModelUnavailableError as exc:
        parser.exit(1, f"Export failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
