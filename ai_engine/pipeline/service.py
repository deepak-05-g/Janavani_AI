"""Central reusable AI pipeline service integrating ASR, translation, and form extraction."""

import gc
from decimal import Decimal, InvalidOperation
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from ai_engine.asr.audio import SAMPLE_RATE, load_wav
from ai_engine.asr.errors import SpeechRecognitionError
from ai_engine.forms import FormEngine, FormTemplate, load_template
from ai_engine.forms.errors import ParseError
from ai_engine.forms.models import ExtractionResult, FieldValues, Question
from ai_engine.translation.errors import TranslationError

from .config import DeviceType, MemoryConfig, MemoryMode
from .lifecycle import ModelLifecycleManager
from .models import (
    STAGE_ORDER,
    AudioMetadata,
    ConfirmationRequest,
    InferenceMode,
    PipelineErrorDetail,
    PipelineResponse,
    PipelineStage,
    ProcessingTimes,
    StageExecution,
    ValidationSummary,
)


def _elapsed_ms(start: float) -> float:
    return round((perf_counter() - start) * 1000, 3)


def _format_english_confirmation(template: FormTemplate, values: FieldValues) -> str:
    parts = [f"{template.properties[field_id].title} = {value}" for field_id, value in values.items()]
    return f"Please review and confirm: {', '.join(parts)}."


def _format_english_correction(question: Question, validation: ValidationSummary) -> str:
    if validation.errors:
        return f"{' '.join(validation.errors)} Please provide {question.english_label.lower()} again."
    return f"Please provide a valid value for {question.english_label.lower()}."


class JanavaniPipeline:
    """Orchestrate audio preprocessing, Kannada ASR, English translation, extraction, validation, and confirmation."""

    def __init__(
        self,
        *,
        memory_mode: MemoryMode = "standard",
        memory_config: MemoryConfig | None = None,
        translation_model_dir: str | Path | None = None,
        device: DeviceType = "cpu",
        template: FormTemplate | None = None,
        form_engine: FormEngine | None = None,
        recognizer: Any | None = None,
        translator: Any | None = None,
        inference_mode: InferenceMode = "real",
        unload_on_close: bool = False,
    ):
        self.memory_config = (
            memory_config if memory_config is not None else MemoryConfig.from_mode(memory_mode)
        )
        resolved_template = template if template is not None else (
            form_engine.template if form_engine is not None else load_template()
        )
        self.lifecycle = ModelLifecycleManager(
            memory_config=self.memory_config,
            translation_model_dir=translation_model_dir,
            device=device,
            template=resolved_template,
            form_engine=form_engine,
            recognizer=recognizer,
            translator=translator,
            inference_mode=inference_mode,
        )
        self.unload_on_close = unload_on_close

    def __enter__(self) -> "JanavaniPipeline":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @property
    def form_engine(self) -> FormEngine:
        return self.lifecycle.form_engine

    @property
    def template(self) -> FormTemplate:
        return self.lifecycle.form_engine.template

    def close(self) -> None:
        if self.unload_on_close:
            self.lifecycle.unload_all()
        self.lifecycle.restore_thread_config()

    def _validate_extracted_values(
        self,
        field_id: str,
        extraction: ExtractionResult,
        confirmed_values: FieldValues | None,
    ) -> ValidationSummary:
        template = self.template
        candidate_values: FieldValues = dict(extraction.values)
        if not candidate_values:
            if extraction.kannada and extraction.kannada.values:
                candidate_values.update(extraction.kannada.values)
            elif extraction.english and extraction.english.values:
                candidate_values.update(extraction.english.values)

        if extraction.disagreements:
            details = []
            for key in extraction.disagreements:
                label = template.properties[key].title
                kn_val = extraction.kannada.values.get(key) if extraction.kannada else None
                en_val = extraction.english.values.get(key) if extraction.english else None
                details.append(f"{label} disagreed between Kannada ({kn_val}) and English ({en_val}).")
            return ValidationSummary(
                status="disagree",
                is_valid=False,
                comparison=extraction.comparison,
                disagreements=list(extraction.disagreements),
                errors=details,
                validated_values={},
                candidate_values=candidate_values,
            )

        if extraction.status == "needs_confirmation":
            schema_errors: list[str] = []
            for key, value in extraction.values.items():
                rule = template.properties.get(key)
                if rule is None:
                    schema_errors.append(f"Extracted field {key!r} is not part of the active schema.")
                    continue
                check_value: str | Decimal
                if rule.type == "string":
                    check_value = value if isinstance(value, str) else str(value)
                else:
                    try:
                        check_value = Decimal(str(value))
                    except InvalidOperation:
                        schema_errors.append(f"Field {key!r} has a non-numeric value.")
                        continue
                if detail := rule.validation_error(check_value):
                    schema_errors.append(detail)
            if schema_errors:
                return ValidationSummary(
                    status="invalid",
                    is_valid=False,
                    comparison=extraction.comparison,
                    disagreements=[],
                    errors=schema_errors,
                    validated_values={},
                    candidate_values=candidate_values,
                )

            if confirmed_values:
                conflicts = [
                    key for key, value in extraction.values.items()
                    if key in confirmed_values and confirmed_values[key] != value
                ]
                if conflicts:
                    conflict_msg = (
                        f"Proposed value for {', '.join(conflicts)} conflicts with previously confirmed form values."
                    )
                    return ValidationSummary(
                        status="conflict",
                        is_valid=False,
                        comparison=extraction.comparison,
                        disagreements=[],
                        errors=[conflict_msg],
                        validated_values={},
                        candidate_values=candidate_values,
                    )

            return ValidationSummary(
                status="valid",
                is_valid=True,
                comparison=extraction.comparison,
                disagreements=[],
                errors=[],
                validated_values=dict(extraction.values),
                candidate_values=dict(extraction.values),
            )

        errors: list[str] = []
        status_candidate: str | None = None
        for source in (extraction.kannada, extraction.english):
            if source is None:
                continue
            if source.status != "valid":
                if status_candidate is None:
                    status_candidate = source.status
                if source.detail and source.detail not in errors:
                    errors.append(source.detail)
        if status_candidate not in ("invalid", "missing", "ambiguous", "unsupported"):
            status_candidate = "invalid"
        return ValidationSummary(
            status=status_candidate,
            is_valid=False,
            comparison=extraction.comparison,
            disagreements=[],
            errors=errors,
            validated_values={},
            candidate_values=candidate_values,
        )

    def process(
        self,
        field_id: str,
        *,
        audio_path: str | Path | None = None,
        kannada_text: str | None = None,
        confirmed_values: FieldValues | None = None,
        skip_translation: bool = False,
    ) -> PipelineResponse:
        """Run the end-to-end AI pipeline for one expected form field."""
        request_id = str(uuid4())
        total_start = perf_counter()
        input_mode = "audio" if audio_path is not None else "text"
        stages: dict[PipelineStage, StageExecution] = {
            stage: StageExecution(stage=stage, status="pending") for stage in STAGE_ORDER
        }

        expected_field: Question | None = None
        audio_info: AudioMetadata | None = None
        transcription: str | None = None
        active_kannada: str | None = None
        translation: str | None = None
        extraction: ExtractionResult | None = None
        validation = ValidationSummary()
        confirmation_request: ConfirmationRequest | None = None
        extracted_values: FieldValues = {}
        extracted_value = None

        def fail(stage: PipelineStage, exc: Exception, stage_start: float) -> PipelineResponse:
            duration = _elapsed_ms(stage_start)
            message = str(exc) or type(exc).__name__
            stages[stage] = StageExecution(
                stage=stage,
                status="failed",
                duration_ms=duration,
                error=message,
            )
            if stage == "validation":
                validation.status = "error"
                validation.is_valid = False
                if message not in validation.errors:
                    validation.errors.append(message)
            times = ProcessingTimes(
                input_validation=stages["input_validation"].duration_ms,
                audio_preprocessing=stages["audio_preprocessing"].duration_ms,
                kannada_transcription=stages["kannada_transcription"].duration_ms,
                english_translation=stages["english_translation"].duration_ms,
                field_extraction=stages["field_extraction"].duration_ms,
                validation=stages["validation"].duration_ms,
                confirmation_request=stages["confirmation_request"].duration_ms,
                total=_elapsed_ms(total_start),
            )
            return PipelineResponse(
                request_id=request_id,
                success=False,
                status="failed",
                input_mode=input_mode,
                expected_field=expected_field,
                inference_mode=self.lifecycle.inference_mode,
                memory_mode=self.memory_config.mode,
                audio_info=audio_info,
                transcription=transcription,
                kannada_text=active_kannada,
                translation=translation,
                extracted_value=extracted_value,
                extracted_values=extracted_values,
                extraction=extraction,
                validation=validation,
                confirmation_request=confirmation_request,
                failed_stage=stage,
                error=PipelineErrorDetail(stage=stage, error_type=type(exc).__name__, message=message),
                stages=stages,
                processing_times_ms=times,
                model_lifecycle=self.lifecycle.snapshot(),
            )

        # Stage 1: Input & field context validation
        stage_start = perf_counter()
        try:
            if (audio_path is None) == (kannada_text is None):
                raise ValueError("Provide exactly one of audio_path or kannada_text.")
            if not isinstance(field_id, str) or field_id not in self.template.properties:
                available = ", ".join(self.template.question_order)
                raise ValueError(f"Unknown form field {field_id!r}. Available fields: {available}.")
            expected_field = self.template.properties[field_id].question(field_id)
            if kannada_text is not None:
                if not isinstance(kannada_text, str) or not kannada_text.strip():
                    raise ValueError("Kannada text input must be a non-empty string.")
                active_kannada = kannada_text.strip()
            stages["input_validation"] = StageExecution(
                stage="input_validation",
                status="completed",
                duration_ms=_elapsed_ms(stage_start),
                detail=f"mode={input_mode}, field_id={field_id}",
            )
        except Exception as exc:
            return fail("input_validation", exc, stage_start)

        waveform = None
        # Stage 2 & 3: Audio preprocessing + Kannada transcription (audio mode)
        if audio_path is not None:
            stage_start = perf_counter()
            try:
                waveform = load_wav(audio_path)
                num_samples = int(waveform.shape[1])
                audio_info = AudioMetadata(
                    path=str(audio_path),
                    sample_rate_hz=SAMPLE_RATE,
                    channels=int(waveform.shape[0]),
                    num_samples=num_samples,
                    duration_seconds=round(num_samples / SAMPLE_RATE, 3),
                    rms=round(float(waveform.std(unbiased=False).item()), 6),
                )
                stages["audio_preprocessing"] = StageExecution(
                    stage="audio_preprocessing",
                    status="completed",
                    duration_ms=_elapsed_ms(stage_start),
                    detail=f"{audio_info.duration_seconds}s mono {SAMPLE_RATE} Hz",
                )
            except Exception as exc:
                return fail("audio_preprocessing", exc, stage_start)

            stage_start = perf_counter()
            try:
                recognizer = self.lifecycle.ensure_asr_loaded()
                transcribe_wave = getattr(type(recognizer), "transcribe_waveform", None)
                if callable(transcribe_wave):
                    transcript = recognizer.transcribe_waveform(waveform)
                else:
                    transcript = recognizer.transcribe(audio_path)
                if not isinstance(transcript, str) or not transcript.strip():
                    raise SpeechRecognitionError("ASR returned an empty transcript.")
                transcription = transcript.strip()
                active_kannada = transcription
                stages["kannada_transcription"] = StageExecution(
                    stage="kannada_transcription",
                    status="completed",
                    duration_ms=_elapsed_ms(stage_start),
                    detail=f"chars={len(transcription)}",
                )
            except Exception as exc:
                return fail("kannada_transcription", exc, stage_start)
            finally:
                if self.memory_config.clear_audio_after_asr:
                    waveform = None
                    gc.collect()
                self.lifecycle.finish_asr_stage()
        else:
            stages["audio_preprocessing"] = StageExecution(
                stage="audio_preprocessing",
                status="skipped",
                detail="Skipped for Kannada text input.",
            )
            stages["kannada_transcription"] = StageExecution(
                stage="kannada_transcription",
                status="skipped",
                detail="Skipped for Kannada text input.",
            )

        # Stage 4: English translation
        if not skip_translation:
            stage_start = perf_counter()
            try:
                translator = self.lifecycle.ensure_translator_loaded()
                translated_text = translator.translate(active_kannada)
                if not isinstance(translated_text, str) or not translated_text.strip():
                    raise TranslationError("Translator returned an empty English string.")
                translation = translated_text.strip()
                stages["english_translation"] = StageExecution(
                    stage="english_translation",
                    status="completed",
                    duration_ms=_elapsed_ms(stage_start),
                    detail=f"chars={len(translation)}",
                )
            except Exception as exc:
                return fail("english_translation", exc, stage_start)
            finally:
                self.lifecycle.finish_translation_stage()
        else:
            stages["english_translation"] = StageExecution(
                stage="english_translation",
                status="skipped",
                detail="Translation skipped by request configuration.",
            )

        # Stage 5: Structured field extraction
        stage_start = perf_counter()
        try:
            extraction = self.form_engine.extract(
                field_id,
                kannada=active_kannada,
                english=translation,
            )
            extracted_values = dict(extraction.values)
            extracted_value = extracted_values.get(field_id)
            stages["field_extraction"] = StageExecution(
                stage="field_extraction",
                status="completed",
                duration_ms=_elapsed_ms(stage_start),
                detail=f"comparison={extraction.comparison}",
            )
        except (ParseError, KeyError, ValueError, Exception) as exc:
            return fail("field_extraction", exc, stage_start)

        # Stage 6: Schema & cross-field validation
        stage_start = perf_counter()
        try:
            validation = self._validate_extracted_values(field_id, extraction, confirmed_values)
            if not validation.is_valid:
                extracted_values = {}
                extracted_value = None
            stages["validation"] = StageExecution(
                stage="validation",
                status="completed",
                duration_ms=_elapsed_ms(stage_start),
                detail=f"validation_status={validation.status}",
            )
        except Exception as exc:
            return fail("validation", exc, stage_start)

        # Stage 7: Confirmation request
        stage_start = perf_counter()
        try:
            if validation.is_valid:
                prompt_kn = extraction.prompt_kn
                prompt_en = _format_english_confirmation(self.template, validation.validated_values)
                action = "confirm"
                response_status = "needs_confirmation"
            else:
                prompt_kn = (
                    "ಹಿಂದೆ ದೃಢೀಕರಿಸಿದ ಮೌಲ್ಯಕ್ಕೆ ಹೊಂದುವ ಉತ್ತರವನ್ನು ಮತ್ತೆ ನೀಡಿ."
                    if validation.status == "conflict"
                    else extraction.prompt_kn
                )
                prompt_en = _format_english_correction(expected_field, validation)
                action = "correct"
                response_status = "needs_correction"

            confirmation_request = ConfirmationRequest(
                action=action,
                field_id=expected_field.field_id,
                english_label=expected_field.english_label,
                kannada_question=expected_field.kannada_question,
                proposed_values=dict(validation.validated_values),
                prompt_kn=prompt_kn,
                prompt_en=prompt_en,
                requires_explicit_confirmation=True,
            )
            stages["confirmation_request"] = StageExecution(
                stage="confirmation_request",
                status="completed",
                duration_ms=_elapsed_ms(stage_start),
                detail=f"action={action}",
            )
        except Exception as exc:
            return fail("confirmation_request", exc, stage_start)

        times = ProcessingTimes(
            input_validation=stages["input_validation"].duration_ms,
            audio_preprocessing=stages["audio_preprocessing"].duration_ms,
            kannada_transcription=stages["kannada_transcription"].duration_ms,
            english_translation=stages["english_translation"].duration_ms,
            field_extraction=stages["field_extraction"].duration_ms,
            validation=stages["validation"].duration_ms,
            confirmation_request=stages["confirmation_request"].duration_ms,
            total=_elapsed_ms(total_start),
        )
        return PipelineResponse(
            request_id=request_id,
            success=True,
            status=response_status,
            input_mode=input_mode,
            expected_field=expected_field,
            inference_mode=self.lifecycle.inference_mode,
            memory_mode=self.memory_config.mode,
            audio_info=audio_info,
            transcription=transcription,
            kannada_text=active_kannada,
            translation=translation,
            extracted_value=extracted_value,
            extracted_values=extracted_values,
            extraction=extraction,
            validation=validation,
            confirmation_request=confirmation_request,
            failed_stage=None,
            error=None,
            stages=stages,
            processing_times_ms=times,
            model_lifecycle=self.lifecycle.snapshot(),
        )
