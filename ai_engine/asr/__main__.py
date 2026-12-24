"""Transcribe Kannada WAV files and optionally translate the transcript."""

import argparse
import sys
from pathlib import Path
from time import perf_counter

from ai_engine.translation import TranslationError, Translator

from .errors import SpeechRecognitionError
from .model_store import cache_directory, record_review
from .recognizer import SpeechRecognizer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recognize Kannada speech from a local WAV file.")
    commands = parser.add_subparsers(dest="command", required=True)
    transcribe = commands.add_parser("transcribe", help="Transcribe a WAV locally and translate it to English.")
    transcribe.add_argument("wav", type=Path)
    transcribe.add_argument("--asr-only", action="store_true", help="Display the transcript without translation.")
    transcribe.add_argument("--translation-model-dir", type=Path, help="Use this reviewed IndicTrans2 directory.")
    review = commands.add_parser("record-review", help="Record hashes for an inspected IndicConformer snapshot.")
    review.add_argument(
        "--confirm-reviewed",
        action="store_true",
        required=True,
        help="Attest that the pinned local model code and configuration were inspected.",
    )
    args = parser.parse_args(argv)

    if args.command == "record-review":
        try:
            print(record_review(cache_directory()))
        except SpeechRecognitionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        return 0

    start = perf_counter()
    try:
        kannada = SpeechRecognizer().transcribe(args.wav)
    except SpeechRecognitionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    asr_ms = (perf_counter() - start) * 1000
    print(f"Original Kannada transcription: {kannada}")
    print(f"Transcription latency: {asr_ms:.1f} ms")
    if args.asr_only:
        return 0

    start = perf_counter()
    try:
        english = Translator(model_dir=args.translation_model_dir).translate(kannada)
    except TranslationError as exc:
        translation_ms = (perf_counter() - start) * 1000
        print("English translation: unavailable")
        print(f"Translation latency (failed attempt): {translation_ms:.1f} ms")
        print(f"Translation error: {exc}", file=sys.stderr)
        return 1
    translation_ms = (perf_counter() - start) * 1000
    print(f"English translation: {english}")
    print(f"Translation latency: {translation_ms:.1f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
