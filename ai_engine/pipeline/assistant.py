"""Interactive command-line form filling assistant for agricultural loans."""

import json
import unicodedata
from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import uuid4

from ai_engine.asr import SpeechRecognitionError
from ai_engine.forms import FormSession
from ai_engine.forms.models import FieldValues

from .models import CompletedApplicationExport, CompletedFieldProvenance, PipelineResponse
from .service import JanavaniPipeline
from .tts import (
    AudioPlaybackError,
    KannadaTTSService,
    TTSUnavailableError,
    format_kannada_confirmation,
    play_wav,
)

DEFAULT_EXPORT_DIR = Path("artifacts") / "applications"


def _default_export_path() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return DEFAULT_EXPORT_DIR / f"agricultural_loan_{stamp}.json"


def _parse_user_input(
    raw: str,
) -> tuple[Literal["quit", "status", "help", "repeat", "audio", "manual_english", "text"], str]:
    stripped = raw.strip()
    lower = stripped.casefold()
    if lower in {"quit", "exit", ":q"}:
        return "quit", ""
    if lower in {"status", "draft"}:
        return "status", ""
    if lower in {"help", "?"}:
        return "help", ""
    if lower in {"repeat", "again", "ಮತ್ತೆ"}:
        return "repeat", ""
    if lower.startswith(("audio:", "wav:")):
        return "audio", stripped.split(":", 1)[1].strip()
    if lower.startswith(("en:", "english:")):
        return "manual_english", stripped.split(":", 1)[1].strip()
    if lower.startswith(("kn:", "kannada:")):
        return "text", stripped.split(":", 1)[1].strip()
    if lower.endswith(".wav") and not any("\u0c80" <= ch <= "\u0cff" for ch in stripped):
        return "audio", stripped
    return "text", stripped


def _parse_confirmation_choice(
    raw: str,
) -> Literal["confirm", "reject", "correct", "repeat", "audio", "quit", "unknown"]:
    choice = raw.strip().casefold()
    if choice in {"y", "yes", "confirm"}:
        return "confirm"
    if choice in {"r", "n", "no", "reject"}:
        return "reject"
    if choice in {"c", "e", "edit", "correct"}:
        return "correct"
    if choice in {"p", "repeat", "again"}:
        return "repeat"
    if choice.startswith(("audio:", "wav:")):
        return "audio"
    if choice in {"q", "quit", "exit"}:
        return "quit"
    return "unknown"


def _parse_spoken_confirmation(raw: str) -> Literal["confirm", "reject", "correct", "unknown"]:
    text = unicodedata.normalize("NFC", raw).casefold()
    text = " ".join("".join(char if char.isalnum() or "\u0c80" <= char <= "\u0cff" else " " for char in text).split())
    positive = {"ಹೌದು", "ಸರಿ", "ಹೌದು ಸರಿ", "ಹೌದು ಸರಿಯಾಗಿದೆ", "ಸರಿಯಾಗಿದೆ", "yes", "yes correct"}
    negative = {"ಇಲ್ಲ", "ಬೇಡ", "ತಪ್ಪು", "ಸರಿಯಿಲ್ಲ", "ಇಲ್ಲ ಸರಿಯಿಲ್ಲ", "no", "no incorrect"}
    corrections = {"ಬದಲಾಯಿಸಿ", "ತಿದ್ದು", "ತಪ್ಪಾಗಿದೆ", "correct", "change"}
    if text in positive:
        return "confirm"
    if text in negative:
        return "reject"
    if text in corrections:
        return "correct"
    return "unknown"


class InteractiveFormAssistant:
    """Walk users sequentially through the agricultural loan schema with explicit confirmation."""

    def __init__(
        self,
        pipeline: JanavaniPipeline | None = None,
        *,
        input_fn: Callable[[str], str] | None = None,
        output_fn: Callable[[str], None] | None = None,
        skip_translation: bool = False,
        auto_confirm_export: bool = False,
        tts_service: KannadaTTSService | None = None,
        audio_playback: bool = False,
        audio_player: Callable[[str | Path], None] | None = None,
        confirmation_recognizer=None,
    ):
        self.pipeline = pipeline if pipeline is not None else JanavaniPipeline()
        self.input_fn = input_fn or input
        self.output_fn = output_fn or print
        self.skip_translation = skip_translation
        self.auto_confirm_export = auto_confirm_export
        self.tts_service = tts_service
        self.audio_playback = audio_playback
        self.audio_player = audio_player or play_wav
        self.confirmation_recognizer = confirmation_recognizer
        self.tts_latency_ms = 0.0

    def _speak(self, text: str, *, question_id: str | None = None) -> None:
        if not self.audio_playback or self.tts_service is None:
            return
        artifact = None
        try:
            artifact = (
                self.tts_service.synthesize_question(question_id, text)
                if question_id is not None
                else self.tts_service.synthesize(text)
            )
            self.audio_player(artifact.path)
            self.tts_latency_ms += artifact.latency_ms
            self.output_fn(
                f"  Audio: {artifact.backend}, {artifact.latency_ms:.1f} ms"
                f"{' (cached)' if artifact.cached else ''}"
            )
        except (TTSUnavailableError, AudioPlaybackError) as exc:
            self.output_fn(f"  [AUDIO UNAVAILABLE] {exc}")
            self.output_fn("  Continue using the displayed Kannada text and manual controls.")
        finally:
            if artifact is not None and artifact.ephemeral:
                try:
                    artifact.path.unlink(missing_ok=True)
                except OSError:
                    self.output_fn("  [AUDIO CLEANUP ERROR] Could not remove temporary read-back audio.")

    def _transcribe_confirmation(self, wav_path: str) -> str | None:
        try:
            recognizer = self.confirmation_recognizer
            if recognizer is None:
                recognizer = self.pipeline.lifecycle.ensure_asr_loaded()
            return recognizer.transcribe(wav_path)
        except SpeechRecognitionError as exc:
            self.output_fn(f"  [VOICE CONFIRMATION UNAVAILABLE] {exc}")
            return None

    def _emit_response(self, response: PipelineResponse) -> None:
        mode_tag = "[SIMULATED DEMO]" if response.inference_mode == "simulated_demo" else "[REAL INFERENCE]"
        self.output_fn(f"  {mode_tag} input={response.input_mode}, memory_mode={response.memory_mode}")
        if response.transcription is not None:
            self.output_fn(f"  Kannada transcription: {response.transcription}")
        if response.translation is not None:
            self.output_fn(f"  English translation:   {response.translation}")
        if not response.success:
            stage = response.failed_stage or "unknown"
            msg = response.error.message if response.error else "Unknown error"
            self.output_fn(f"  [ERROR] Failed at stage '{stage}': {msg}")
            self.output_fn(f"  Total processing time: {response.processing_times_ms.total:.2f} ms")
            return

        if response.extracted_values:
            self.output_fn(f"  Extracted values:      {json.dumps(response.extracted_values, ensure_ascii=False)}")
        elif response.validation.candidate_values:
            self.output_fn(
                f"  Candidate values:      {json.dumps(response.validation.candidate_values, ensure_ascii=False)}"
            )
        self.output_fn(
            f"  Validation status:     {response.validation.status} (comparison={response.validation.comparison})"
        )
        for err in response.validation.errors:
            self.output_fn(f"  Validation detail:     {err}")
        t = response.processing_times_ms
        self.output_fn(
            f"  Processing times (ms): total={t.total:.2f} | pre={t.audio_preprocessing:.2f} | "
            f"asr={t.kannada_transcription:.2f} | tr={t.english_translation:.2f} | "
            f"extract={t.field_extraction:.2f} | val={t.validation:.2f}"
        )

    def _validate_completed_fields(self, fields: FieldValues) -> None:
        template = self.pipeline.template
        missing = [req for req in template.required if req not in fields]
        if missing:
            raise ValueError(f"Cannot export incomplete application; missing: {', '.join(missing)}.")
        for key, value in fields.items():
            rule = template.properties[key]
            check_val = value if rule.type == "string" else Decimal(str(value))
            if err := rule.validation_error(check_val):
                raise ValueError(f"Field {key!r} failed final validation: {err}")

    def run(self, output_path: str | Path | None = None) -> CompletedApplicationExport | None:
        """Run the interactive sequential form workflow and optionally export completed JSON."""
        session = FormSession(self.pipeline.form_engine)
        template = self.pipeline.template
        provenance: dict[str, CompletedFieldProvenance] = {}
        total_turns = 0
        total_processing_ms = 0.0

        self.output_fn(f"=== Janavani AI Interactive Form Assistant ({template.title}) ===")
        self.output_fn("Notice: Use fictional personal, land, and loan values only.")
        if self.pipeline.lifecycle.inference_mode == "simulated_demo":
            self.output_fn("[SIMULATED DEMO MODE] ASR and translation use curated fixture doubles, not real checkpoints.")
        self.output_fn(
            "Commands: enter Kannada text, 'audio:<path.wav>', 'en:<English value>', "
            "'repeat', 'status', 'help', or 'quit'."
        )

        override_raw: str | None = None
        while session.current_question is not None:
            question = session.current_question
            draft = session.draft()
            total_fields = len(template.question_order)
            if override_raw is None:
                self.output_fn("")
                self.output_fn(
                    f"[{len(draft.confirmed)}/{total_fields} confirmed] Field: {question.english_label} "
                    f"({question.field_id}, {question.data_type})"
                )
                self.output_fn(f"Kannada prompt: {question.kannada_question}")
                self._speak(question.kannada_question, question_id=question.field_id)
                try:
                    raw = self.input_fn("Answer (Kannada text or 'audio:<wav>'): ")
                except EOFError:
                    self.output_fn("Input stream ended before form completion. Exiting without export.")
                    return None
            else:
                raw = override_raw
                override_raw = None

            kind, payload = _parse_user_input(raw)
            if kind == "quit":
                self.output_fn("Session aborted by user. No application was exported.")
                return None
            if kind == "status":
                self.output_fn(f"Confirmed fields so far: {json.dumps(draft.confirmed, ensure_ascii=False)}")
                continue
            if kind == "help":
                self.output_fn(
                    "Enter Kannada text directly, 'audio:path/to/answer.wav' for voice input, "
                    "'en:value' for typed English entry/correction, 'repeat' to hear the question again, "
                    "'status' to view confirmed fields, or 'quit'."
                )
                continue
            if kind == "repeat":
                continue

            total_turns += 1
            if kind == "manual_english":
                if not payload:
                    self.output_fn("  [ERROR] Manual English entry cannot be empty.")
                    continue
                result = session.submit(english=payload)
                proposed_mode: Literal["audio", "text", "manual_english"] = "manual_english"
                turn_ms = 0.0
                if result.status != "needs_confirmation":
                    detail = result.english.detail if result.english and result.english.detail else "Invalid value."
                    self.output_fn(f"  Validation status: invalid ({detail})")
                    self.output_fn(f"  Prompt (kn): {result.prompt_kn}")
                    continue
                self.output_fn(f"  Manual English entry:  {payload}")
                self.output_fn(f"  Extracted values:      {json.dumps(result.values, ensure_ascii=False)}")
                prompt_kn = format_kannada_confirmation(question.field_id, result.values)
                self.output_fn(f"  Read-back (kn):        {prompt_kn}")
                self._speak(prompt_kn)
                confirmation_prompt = prompt_kn
            else:
                response = self.pipeline.process(
                    question.field_id,
                    audio_path=payload if kind == "audio" else None,
                    kannada_text=payload if kind == "text" else None,
                    confirmed_values=draft.confirmed,
                    skip_translation=self.skip_translation or (
                        self.pipeline.lifecycle.inference_mode == "real" and
                        template.properties[question.field_id].extractor != "text"
                    ),
                )
                total_processing_ms += response.processing_times_ms.total
                turn_ms = response.processing_times_ms.total
                self._emit_response(response)
                if not response.success or response.status != "needs_confirmation":
                    if response.confirmation_request:
                        self.output_fn(f"  Prompt (kn): {response.confirmation_request.prompt_kn}")
                        self.output_fn(f"  Prompt (en): {response.confirmation_request.prompt_en}")
                    continue

                submitted = session.submit(kannada=response.kannada_text, english=response.translation)
                if submitted.status != "needs_confirmation":
                    self.output_fn(f"  Prompt (kn): {submitted.prompt_kn}")
                    self._speak(submitted.prompt_kn, question_id=question.field_id)
                    continue
                proposed_mode = "audio" if kind == "audio" else "text"
                if response.confirmation_request:
                    confirmation_prompt = format_kannada_confirmation(
                        question.field_id, response.validation.validated_values
                    )
                    self.output_fn(f"  Read-back (kn): {confirmation_prompt}")
                    self._speak(confirmation_prompt)
                    self.output_fn(f"  Confirm (en): {response.confirmation_request.prompt_en}")

            while True:
                try:
                    action_raw = self.input_fn(
                        "Action ([y] confirm / [r] reject / [c] correct / [p] repeat / "
                        "'audio:<wav>' voice / [q] quit): "
                    )
                except EOFError:
                    self.output_fn("Input stream ended before confirmation. Exiting without export.")
                    return None
                action = _parse_confirmation_choice(action_raw)
                if action == "audio":
                    wav_path = action_raw.strip().split(":", 1)[1].strip()
                    transcript = self._transcribe_confirmation(wav_path)
                    if transcript is None:
                        try:
                            action_raw = self.input_fn(
                                "Manual action ([y] confirm / [r] reject / [c] correct): "
                            )
                        except EOFError:
                            self.output_fn("Input stream ended before confirmation. Exiting without export.")
                            return None
                        action = _parse_confirmation_choice(action_raw)
                    else:
                        self.output_fn(f"  Kannada confirmation transcription: {transcript}")
                        action = _parse_spoken_confirmation(transcript)
                        if action == "unknown":
                            self.output_fn("  Speech was not an unambiguous yes/no/correction phrase.")
                            try:
                                action_raw = self.input_fn(
                                    "Manual action ([y] confirm / [r] reject / [c] correct): "
                                )
                            except EOFError:
                                self.output_fn(
                                    "Input stream ended before confirmation. Exiting without export."
                                )
                                return None
                            action = _parse_confirmation_choice(action_raw)
                if action == "quit":
                    self.output_fn("Session aborted by user. No application was exported.")
                    return None
                if action == "repeat":
                    self._speak(confirmation_prompt)
                    continue
                if action == "confirm":
                    before = set(session.draft().confirmed)
                    updated_draft = session.confirm()
                    for field_key in updated_draft.confirmed:
                        if field_key not in before:
                            provenance[field_key] = CompletedFieldProvenance(
                                field_id=field_key,
                                english_label=template.properties[field_key].title,
                                value=updated_draft.confirmed[field_key],
                                input_mode=proposed_mode,
                                validation_status="valid",
                                processing_ms=round(turn_ms, 3),
                                confirmed=True,
                            )
                    self.output_fn(f"  Confirmed {question.field_id}.")
                    break
                if action == "reject":
                    session.reject()
                    self.output_fn("  Proposal rejected. Re-asking current question.")
                    break
                if action == "correct":
                    session.reject()
                    try:
                        override_raw = self.input_fn(
                            "Enter corrected Kannada text, 'audio:<path.wav>', or 'en:<English value>': "
                        )
                    except EOFError:
                        self.output_fn("Input stream ended before correction. Exiting without export.")
                        return None
                    break
                self.output_fn("  Unrecognized action. Enter 'y' (confirm), 'r' (reject), 'c' (correct), or 'q' (quit).")

        final_draft = session.draft()
        self._validate_completed_fields(final_draft.confirmed)

        self.output_fn("")
        self.output_fn("=== Completed Fictional Application Summary ===")
        self.output_fn(json.dumps(final_draft.confirmed, indent=2, ensure_ascii=False))

        if not self.auto_confirm_export:
            try:
                confirm_export = self.input_fn("Export completed fictional application as JSON? [y/n]: ")
            except EOFError:
                self.output_fn("Input stream ended before export confirmation. Exiting without export.")
                return None
            if confirm_export.strip().casefold() not in {"y", "yes", "confirm"}:
                self.output_fn("Export declined by user. Nothing was written.")
                return None

        target = Path(output_path) if output_path is not None else _default_export_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        export_doc = CompletedApplicationExport(
            application_id=str(uuid4()),
            fictional_demo=True,
            template_id=final_draft.template_id,
            template_version=final_draft.template_version,
            status="completed",
            created_at=datetime.now(timezone.utc).isoformat(),
            inference_mode=self.pipeline.lifecycle.inference_mode,
            memory_mode=self.pipeline.memory_config.mode,
            fields=final_draft.confirmed,
            field_provenance=provenance,
            metrics={
                "total_turns": total_turns,
                "total_processing_ms": round(total_processing_ms, 3),
                "tts_latency_ms": round(self.tts_latency_ms, 3),
                "model_lifecycle": self.pipeline.lifecycle.snapshot().model_dump(mode="json"),
            },
        )
        target.write_text(export_doc.model_dump_json(indent=2) + "\n", encoding="utf-8")
        self.output_fn(f"Exported completed fictional application to: {target}")
        return export_doc
