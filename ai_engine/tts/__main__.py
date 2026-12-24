"""Command line interface for offline Kannada text-to-speech synthesis and caching."""

import argparse
import json
import sys
from pathlib import Path

from ai_engine.forms import load_template

from .errors import TextToSpeechError
from .model_store import download_mms_model, verify_local_mms_model
from .playback import play_wav
from .synthesizer import KannadaSynthesizer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m ai_engine.tts",
        description="Offline Kannada text-to-speech synthesis, caching, and question pre-generation.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    speak = commands.add_parser("speak", help="Synthesize Kannada text to a local WAV file.")
    speak.add_argument("text", help="Kannada text to synthesize.")
    speak.add_argument("--output", type=Path, help="Optional destination WAV path.")
    speak.add_argument("--question-id", help="Optional question ID for prerecorded fallback lookup.")
    speak.add_argument("--backend", choices=("mms", "indic_tts"), default="mms")
    speak.add_argument("--fallback-policy", choices=("tts_first", "prerecorded_first", "prerecorded_only"), default="tts_first")
    speak.add_argument("--prerecorded-dir", type=Path, help="Folder of prerecorded Kannada question WAVs.")
    speak.add_argument("--model-cache-dir", type=Path, help="Local MMS-TTS hub cache directory.")
    speak.add_argument("--audio-cache-dir", type=Path, help="Disk WAV cache directory.")
    speak.add_argument("--indic-tts-dir", type=Path, help="Extracted AI4Bharat Indic-TTS Kannada folder.")
    speak.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
    speak.add_argument("--no-cache", action="store_true", help="Disable reusable WAV disk cache.")
    speak.add_argument("--play", action="store_true", help="Play synthesized WAV through local audio output.")
    speak.add_argument("--json", action="store_true", help="Print structured SynthesisResult JSON.")

    dl = commands.add_parser("download-mms", help="Download the pinned facebook/mms-tts-kan model for offline use.")
    dl.add_argument("--model-cache-dir", type=Path, help="Target Hub cache directory.")

    verify = commands.add_parser("verify", help="Verify local MMS-TTS model availability without downloading.")
    verify.add_argument("--model-cache-dir", type=Path, help="Local MMS-TTS hub cache directory.")

    cache_q = commands.add_parser("cache-questions", help="Pre-synthesize and cache all form questions.")
    cache_q.add_argument("--schema", type=Path, help="Form schema path (defaults to agricultural loan v1).")
    cache_q.add_argument("--model-cache-dir", type=Path)
    cache_q.add_argument("--audio-cache-dir", type=Path)
    cache_q.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")

    args = parser.parse_args(argv)
    try:
        if args.command == "download-mms":
            print(download_mms_model(args.model_cache_dir))
            return 0
        if args.command == "verify":
            print(verify_local_mms_model(args.model_cache_dir))
            return 0
        if args.command == "cache-questions":
            template = load_template(args.schema) if args.schema else load_template()
            synth = KannadaSynthesizer(
                model_cache_dir=args.model_cache_dir,
                audio_cache_dir=args.audio_cache_dir,
                device=args.device,
            )
            results = synth.cache_form_questions(template)
            print(json.dumps({k: v.model_dump(mode="json") for k, v in results.items()}, indent=2, ensure_ascii=False))
            return 0

        synth = KannadaSynthesizer(
            backend=args.backend,
            model_cache_dir=args.model_cache_dir,
            audio_cache_dir=args.audio_cache_dir,
            indic_tts_dir=args.indic_tts_dir,
            prerecorded_dir=args.prerecorded_dir,
            fallback_policy=args.fallback_policy,
            device=args.device,
        )
        result = synth.synthesize(
            args.text,
            output_path=args.output,
            question_id=args.question_id,
            use_cache=not args.no_cache,
        )
        playback = play_wav(result.audio_path, enabled=args.play)
        if args.json:
            payload = result.model_dump(mode="json")
            payload["playback"] = playback.model_dump(mode="json")
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"Audio path:      {result.audio_path}")
            print(f"Normalized text: {result.normalized_text}")
            print(f"Source/backend:  {result.source} ({result.backend}, {result.model_id})")
            print(f"Duration/rate:   {result.duration_seconds:.2f}s @ {result.sampling_rate_hz} Hz (rms={result.rms})")
            print(f"Latency (ms):    total={result.total_ms:.2f} (load={result.load_ms:.2f}, synth={result.synthesis_ms:.2f}, cache_hit={result.cache_hit})")
            if args.play:
                print(f"Playback:        played={playback.played} ({playback.backend}) {playback.detail or ''}".strip())
        return 0
    except TextToSpeechError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
