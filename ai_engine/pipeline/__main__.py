"""Terminal CLI for running the Janavani AI pipeline, interactive assistant, and demo."""

import argparse
import json
import sys
from pathlib import Path

from ai_engine.forms import load_template

from .assistant import InteractiveFormAssistant
from .config import MemoryConfig
from .demo import create_simulated_pipeline, run_demo_workflow
from .models import PipelineResponse
from .service import JanavaniPipeline
from .tts import KannadaTTSService


def _print_pipeline_summary(response: PipelineResponse) -> None:
    mode_banner = (
        "[SIMULATED DEMO - NOT REAL MODEL WEIGHTS]"
        if response.inference_mode == "simulated_demo"
        else "[REAL LOCAL PIPELINE]"
    )
    print(f"{mode_banner} request={response.request_id}")
    if response.expected_field:
        print(f"Field:                 {response.expected_field.field_id} ({response.expected_field.english_label})")
        print(f"Kannada prompt:        {response.expected_field.kannada_question}")
    print(f"Input mode:            {response.input_mode}")
    print(f"Memory mode:           {response.memory_mode}")
    if response.audio_info:
        print(
            f"Audio preprocessed:    {response.audio_info.duration_seconds}s "
            f"@ {response.audio_info.sample_rate_hz} Hz (rms={response.audio_info.rms})"
        )
    if response.transcription is not None:
        print(f"Kannada transcription: {response.transcription}")
    elif response.kannada_text is not None:
        print(f"Kannada input:         {response.kannada_text}")
    if response.translation is not None:
        print(f"English translation:   {response.translation}")
    if response.extracted_values:
        print(f"Extracted values:      {json.dumps(response.extracted_values, ensure_ascii=False)}")
    print(f"Validation status:     {response.validation.status} (valid={response.validation.is_valid})")
    for err in response.validation.errors:
        print(f"Validation error:      {err}")
    if response.confirmation_request:
        print(f"Confirmation action:   {response.confirmation_request.action}")
        print(f"Confirmation (kn):     {response.confirmation_request.prompt_kn}")
        print(f"Confirmation (en):     {response.confirmation_request.prompt_en}")
    if not response.success and response.error:
        print(f"FAILED STAGE:          {response.failed_stage} ({response.error.error_type})")
        print(f"Error message:         {response.error.message}")
    t = response.processing_times_ms
    print(
        f"Processing times (ms): total={t.total:.2f}, input={t.input_validation:.2f}, "
        f"audio_pre={t.audio_preprocessing:.2f}, asr={t.kannada_transcription:.2f}, "
        f"translation={t.english_translation:.2f}, extraction={t.field_extraction:.2f}, "
        f"validation={t.validation:.2f}, confirmation={t.confirmation_request:.2f}"
    )
    lc = response.model_lifecycle
    print(
        f"Model lifecycle:       asr_loaded={lc.asr_loaded} (loads={lc.asr_load_count}, hits={lc.asr_cache_hits}, "
        f"unloads={lc.asr_unload_count}), translator_loaded={lc.translator_loaded} "
        f"(loads={lc.translator_load_count}, hits={lc.translator_cache_hits}, unloads={lc.translator_unload_count})"
    )


def _build_pipeline(args: argparse.Namespace) -> JanavaniPipeline:
    template = load_template(args.schema) if getattr(args, "schema", None) else load_template()
    memory_config = MemoryConfig.from_mode(
        args.memory_mode,
        translation_num_beams=getattr(args, "num_beams", None),
        translation_dtype=getattr(args, "dtype", None),
    )
    if args.simulate:
        transcript_map = None
        if getattr(args, "audio", None) and getattr(args, "simulated_transcript", None):
            transcript_map = {
                str(args.audio): args.simulated_transcript,
                args.audio.name: args.simulated_transcript,
            }
        return create_simulated_pipeline(
            memory_mode=args.memory_mode,
            memory_config=memory_config,
            device=args.device,
            template=template,
            audio_transcripts=transcript_map,
        )
    return JanavaniPipeline(
        memory_config=memory_config,
        translation_model_dir=getattr(args, "translation_model_dir", None),
        device=args.device,
        template=template,
        inference_mode="real",
    )


def _add_shared_runtime_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--memory-mode",
        choices=("standard", "balanced", "low_memory"),
        default="standard",
        help="Memory-saving inference preset.",
    )
    parser.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
    parser.add_argument("--translation-model-dir", type=Path, help="Reviewed IndicTrans2 checkpoint directory.")
    parser.add_argument("--schema", type=Path, help="Path to a form JSON Schema contract.")
    parser.add_argument("--num-beams", type=int, help="Override IndicTrans2 beam width (e.g. 1 for greedy).")
    parser.add_argument(
        "--dtype",
        choices=("float32", "bfloat16", "float16", "auto"),
        help="Override IndicTrans2 weight precision.",
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Explicitly use labeled simulated ASR/translation doubles for demonstration without model weights.",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m ai_engine.pipeline",
        description="Unified Janavani AI pipeline for Kannada speech/text form extraction and validation.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    run_cmd = commands.add_parser("run", help="Run the complete AI pipeline for one form field.")
    run_cmd.add_argument("--field", required=True, help="Expected form field ID from the schema.")
    source = run_cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("--audio", type=Path, help="Path to a Kannada WAV recording.")
    source.add_argument("--text", help="Kannada text answer.")
    run_cmd.add_argument("--skip-translation", action="store_true", help="Skip English translation stage.")
    run_cmd.add_argument("--simulated-transcript", help="Optional transcript override when using --simulate --audio.")
    run_cmd.add_argument("--json", action="store_true", help="Print full structured PipelineResponse JSON.")
    _add_shared_runtime_flags(run_cmd)

    assist_cmd = commands.add_parser(
        "assist",
        help="Start the interactive sequential agricultural loan form-filling assistant.",
    )
    assist_cmd.add_argument("--output", type=Path, help="Destination path for completed fictional JSON export.")
    assist_cmd.add_argument("--skip-translation", action="store_true", help="Skip English translation stage.")
    assist_cmd.add_argument("--yes", action="store_true", help="Auto-confirm final JSON export after all fields.")
    assist_cmd.add_argument(
        "--play-audio",
        action="store_true",
        help="Speak Kannada questions and normalized read-backs using an explicit local TTS backend.",
    )
    assist_cmd.add_argument(
        "--tts-backend",
        choices=("indic-tts", "espeak-ng", "mms"),
        default="mms",
        help="Local Kannada TTS backend; no cloud fallback is used.",
    )
    assist_cmd.add_argument("--tts-model-dir", type=Path, help="Local MMS hub or Indic-TTS checkpoint directory.")
    assist_cmd.add_argument("--tts-cache-dir", type=Path, help="Directory for generated question/read-back WAV cache.")
    assist_cmd.add_argument(
        "--question-audio-dir",
        type=Path,
        help="Directory of prerecorded <field_id>.wav Kannada question fallbacks.",
    )
    assist_cmd.add_argument("--tts-speaker", choices=("male", "female"), default="female")
    _add_shared_runtime_flags(assist_cmd)

    demo_cmd = commands.add_parser(
        "demo",
        help="Run an end-to-end demonstration (real models if provisioned, or clearly labeled --simulate).",
    )
    demo_cmd.add_argument("--audio", type=Path, help="Optional real Kannada WAV to include in the demo.")
    demo_cmd.add_argument("--output", type=Path, help="Optional output path to write completed demo JSON.")
    demo_cmd.add_argument("--json", action="store_true", help="Print full demo output as JSON.")
    _add_shared_runtime_flags(demo_cmd)

    args = parser.parse_args(argv)

    if args.command == "run":
        with _build_pipeline(args) as pipeline:
            response = pipeline.process(
                args.field,
                audio_path=args.audio,
                kannada_text=args.text,
                skip_translation=args.skip_translation,
            )
        if args.json:
            print(response.model_dump_json(indent=2))
        else:
            _print_pipeline_summary(response)
        return 0 if response.success else 1

    if args.command == "assist":
        with _build_pipeline(args) as pipeline:
            assistant = InteractiveFormAssistant(
                pipeline,
                skip_translation=args.skip_translation,
                auto_confirm_export=args.yes,
                tts_service=(
                    KannadaTTSService(
                        backend=args.tts_backend,
                        model_dir=args.tts_model_dir,
                        cache_dir=args.tts_cache_dir,
                        prerecorded_question_dir=args.question_audio_dir,
                        speaker=args.tts_speaker,
                    )
                    if args.play_audio
                    else None
                ),
                audio_playback=args.play_audio,
            )
            exported = assistant.run(output_path=args.output)
        return 0 if exported is not None else 1

    result = run_demo_workflow(
        simulate=args.simulate,
        memory_mode=args.memory_mode,
        device=args.device,
        audio_path=args.audio,
        translation_model_dir=args.translation_model_dir,
        export_path=args.output,
    )
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        if not result["executed"]:
            print(f"[REAL MODELS UNAVAILABLE] {result['message']}", file=sys.stderr)
            print(json.dumps(result["model_availability"], indent=2), file=sys.stderr)
            return 1
        banner = (
            "[SIMULATED DEMONSTRATION - GATED ASR/TRANSLATION WEIGHTS NOT PROVISIONED]"
            if result["inference_mode"] == "simulated_demo"
            else "[REAL MODEL DEMONSTRATION]"
        )
        print(banner)
        print(
            f"Real audio preprocessing: {result['audio_preprocessing_real']} | "
            f"Real form extraction/validation: {result['form_extraction_real']}"
        )
        print(f"Audio turn status:          {result['audio_turn']['status']} -> {result['audio_turn']['extracted_values']}")
        print(
            f"Text reuse turn status:     {result['text_reuse_turn']['status']} -> "
            f"{result['text_reuse_turn']['extracted_values']} "
            f"(translator_cache_hits={result['text_reuse_turn']['model_lifecycle']['translator_cache_hits']})"
        )
        print(
            f"Validation rejection turn:  {result['validation_rejection_turn']['status']} "
            f"(validation={result['validation_rejection_turn']['validation']['status']})"
        )
        print(
            f"Error stage tracking turn:  failed_stage={result['error_stage_tracking_turn']['failed_stage']}"
        )
        if result["exported_application"]:
            print(
                f"Completed fictional form:   {len(result['exported_application']['fields'])} fields exported"
            )
            print(json.dumps(result["exported_application"]["fields"], indent=2, ensure_ascii=False))
    return 0 if result["executed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
