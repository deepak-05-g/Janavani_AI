"""Command line access to the local Kannada-to-English translator."""

import argparse
import json
import os
import sys
from pathlib import Path
from time import perf_counter

from .benchmark import DEFAULT_DATASET, elapsed_ms, peak_rss_mib, run_benchmark
from .errors import TranslationError
from .model_store import record_review, resolve_model_dir
from .translator import Translator


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Translate fictional Kannada form answers with IndicTrans2.")
    commands = parser.add_subparsers(dest="command", required=True)
    translate = commands.add_parser("translate", help="Print one English translation.")
    translate.add_argument("text", help="One Kannada answer.")
    translate.add_argument("--metrics", action="store_true", help="Print latency and peak RSS to stderr.")
    benchmark = commands.add_parser("benchmark", help="Print latency, peak RSS, and results as JSON.")
    benchmark.add_argument("--dataset", type=Path, default=DEFAULT_DATASET, help="A UTF-8 JSON Lines file.")
    review = commands.add_parser("record-review", help="Save checksums after inspecting the local model code.")
    review.add_argument("--revision", required=True, help="The exact Hugging Face commit that was reviewed.")
    review.add_argument(
        "--confirm-reviewed",
        required=True,
        action="store_true",
        help="Attest that you inspected the exact local code and configuration.",
    )
    for command in (translate, benchmark, review):
        command.add_argument("--model-dir", type=Path, help="Use this exact checkpoint directory.")
    for command in (translate, benchmark):
        command.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
        command.add_argument(
            "--offline",
            action="store_true",
            help="Also set Hugging Face offline mode for this process.",
        )

    args = parser.parse_args(argv)
    try:
        if args.command == "record-review":
            print(record_review(resolve_model_dir(args.model_dir), args.revision))
            return 0
        if args.offline:
            os.environ["HF_HUB_OFFLINE"] = "1"
        translator = Translator(model_dir=args.model_dir, device=args.device)
        if args.command == "benchmark":
            report = run_benchmark(translator, args.dataset)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 1 if report["failed"] else 0

        start = perf_counter()
        output = translator.translate(args.text)
        latency_ms = elapsed_ms(start)
        print(output)
        if args.metrics:
            print(json.dumps({
                "latency_ms_including_initial_load": round(latency_ms, 3),
                "process_peak_rss_mib": round(peak_rss_mib(), 2),
            }), file=sys.stderr)
        return 0
    except TranslationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
