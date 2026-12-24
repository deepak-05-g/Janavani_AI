import json
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("pydantic")
pytest.importorskip("indic_transliteration")

from ai_engine.asr import SpeechRecognizer
from ai_engine.asr.errors import SpeechRecognitionError
from ai_engine.asr import recognizer as asr_recognizer_mod
from ai_engine.pipeline import (
    STAGE_ORDER,
    InteractiveFormAssistant,
    JanavaniPipeline,
    MemoryConfig,
    create_simulated_pipeline,
    run_demo_workflow,
)
from ai_engine.pipeline import __main__ as pipeline_cli
from ai_engine.pipeline.assistant import (
    _parse_confirmation_choice,
    _parse_spoken_confirmation,
)
from ai_engine.pipeline.demo import write_synthetic_wav
from ai_engine.pipeline.tts import SpeechArtifact
from ai_engine.translation import Translator
from ai_engine.translation import translator as translator_mod


@pytest.fixture(autouse=True)
def reset_translation_singleton(monkeypatch):
    monkeypatch.setattr(translator_mod, "_runtime", None)


def _make_fake_translation_runtime(model_dir, device="cpu", mapping=None, torch_dtype="float32"):
    answers = mapping or {
        "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ": "I have two acres of land.",
        "ಎರಡೂವರೆ ಎಕರೆ": "Two and a half acres.",
        "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ": "I grow paddy.",
        "ನನ್ನ ಹೆಸರು ರಮೇಶ್": "My name is Ramesh.",
    }

    def fake_translate(answer: str, *, num_beams: int = 5) -> str:
        return answers.get(answer, f"Translated: {answer}")

    return SimpleNamespace(
        model_dir=model_dir.resolve(),
        device=device,
        torch=SimpleNamespace(cuda=SimpleNamespace(empty_cache=lambda: None)),
        torch_dtype=torch_dtype,
        translate=Mock(side_effect=fake_translate),
    )


def test_end_to_end_audio_pipeline_with_real_asr_and_translator_wrappers(tmp_path, monkeypatch):
    soundfile = pytest.importorskip("soundfile")
    np = pytest.importorskip("numpy")
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchaudio")

    # Stereo 44.1 kHz synthetic WAV tests real audio preprocessing -> resampling -> mono conversion.
    rate = 44_100
    t = np.arange(round(rate * 0.3)) / rate
    tone = 0.25 * np.sin(2 * 3.14159 * 400 * t)
    wav_path = tmp_path / "stereo_answer.wav"
    soundfile.write(wav_path, np.column_stack((tone, tone)), rate, subtype="PCM_16")

    asr_model = Mock(return_value="ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ")
    asr_loader = Mock(return_value=asr_model)
    monkeypatch.setattr(asr_recognizer_mod, "load_local_model", asr_loader)

    fake_runtime = _make_fake_translation_runtime(tmp_path)
    tr_loader = Mock(return_value=fake_runtime)
    monkeypatch.setattr(translator_mod, "_load_runtime", tr_loader)

    with JanavaniPipeline(translation_model_dir=tmp_path) as pipeline:
        response = pipeline.process("land_area", audio_path=wav_path)
        payload = json.loads(response.model_dump_json())

    assert payload["success"] is True
    assert payload["status"] == "needs_confirmation"
    assert payload["input_mode"] == "audio"
    assert payload["inference_mode"] == "real"
    assert payload["failed_stage"] is None
    assert payload["error"] is None
    assert payload["audio_info"]["sample_rate_hz"] == 16_000
    assert payload["audio_info"]["channels"] == 1
    assert payload["transcription"] == "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ"
    assert payload["kannada_text"] == "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ"
    assert payload["translation"] == "I have two acres of land."
    assert payload["extracted_value"] == 2.0
    assert payload["extracted_values"] == {"land_area": 2.0, "land_unit": "acres"}
    assert payload["validation"]["status"] == "valid"
    assert payload["validation"]["is_valid"] is True
    assert payload["validation"]["comparison"] == "agree"
    assert payload["confirmation_request"]["action"] == "confirm"
    assert payload["confirmation_request"]["proposed_values"] == {"land_area": 2.0, "land_unit": "acres"}
    assert list(payload["stages"].keys()) == list(STAGE_ORDER)
    assert all(payload["stages"][s]["status"] == "completed" for s in STAGE_ORDER)
    assert payload["processing_times_ms"]["total"] >= 0.0
    assert torch.is_tensor(asr_model.call_args.args[0])
    asr_loader.assert_called_once()
    tr_loader.assert_called_once_with(tmp_path.resolve(), "cpu")


def test_text_input_skips_audio_stages_and_supports_skip_translation(tmp_path):
    pipeline = create_simulated_pipeline()
    text_response = pipeline.process("requested_loan_amount", kannada_text="ನನಗೆ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ ಸಾಲ ಬೇಕು")
    assert text_response.success is True
    assert text_response.input_mode == "text"
    assert text_response.transcription is None
    assert text_response.kannada_text == "ನನಗೆ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ ಸಾಲ ಬೇಕು"
    assert text_response.translation == "I need a loan of fifty thousand rupees."
    assert text_response.extracted_value == 50000
    assert text_response.stages["audio_preprocessing"].status == "skipped"
    assert text_response.stages["kannada_transcription"].status == "skipped"
    assert text_response.stages["english_translation"].status == "completed"
    assert text_response.validation.comparison == "agree"

    no_tr = pipeline.process("age", kannada_text="ಮೂವತ್ತೆರಡು", skip_translation=True)
    assert no_tr.success is True
    assert no_tr.translation is None
    assert no_tr.stages["english_translation"].status == "skipped"
    assert no_tr.extracted_value == 32
    assert no_tr.validation.comparison == "not_compared"


def test_stage_failure_tracking_across_all_pipeline_stages(tmp_path, monkeypatch):
    pytest.importorskip("soundfile")

    # 1. input_validation failures
    sim = create_simulated_pipeline()
    bad_both = sim.process("age", audio_path=tmp_path / "a.wav", kannada_text="ಮೂವತ್ತು")
    assert bad_both.success is False and bad_both.failed_stage == "input_validation"
    bad_field = sim.process("nonexistent_field", kannada_text="ಮೂವತ್ತು")
    assert bad_field.success is False and bad_field.failed_stage == "input_validation"
    bad_empty = sim.process("age", kannada_text="   ")
    assert bad_empty.success is False and bad_empty.failed_stage == "input_validation"

    # 2. audio_preprocessing failure (missing / unsupported audio) does not load ASR
    missing_audio = sim.process("applicant_name", audio_path=tmp_path / "absent.wav")
    assert missing_audio.success is False
    assert missing_audio.status == "failed"
    assert missing_audio.failed_stage == "audio_preprocessing"
    assert missing_audio.stages["input_validation"].status == "completed"
    assert missing_audio.stages["audio_preprocessing"].status == "failed"
    assert missing_audio.stages["kannada_transcription"].status == "pending"
    assert missing_audio.model_lifecycle.asr_load_count == 0

    # 3. kannada_transcription failure (real SpeechRecognizer missing local cache)
    valid_wav = write_synthetic_wav(tmp_path / "valid.wav")
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "empty_asr_cache"))
    real_pipeline = JanavaniPipeline(translation_model_dir=tmp_path / "missing_tr")
    asr_fail = real_pipeline.process("land_area", audio_path=valid_wav)
    assert asr_fail.success is False
    assert asr_fail.failed_stage == "kannada_transcription"
    assert asr_fail.audio_info is not None
    assert asr_fail.stages["audio_preprocessing"].status == "completed"
    assert asr_fail.stages["kannada_transcription"].status == "failed"

    # 4. english_translation failure preserves prior ASR transcription
    asr_ok_tr_missing = JanavaniPipeline(
        translation_model_dir=tmp_path / "missing_tr",
        recognizer=sim.lifecycle._get_or_create_recognizer(),
    )
    tr_fail = asr_ok_tr_missing.process("land_area", audio_path=valid_wav)
    assert tr_fail.success is False
    assert tr_fail.failed_stage == "english_translation"
    assert tr_fail.transcription == "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ"
    assert tr_fail.stages["kannada_transcription"].status == "completed"
    assert tr_fail.stages["english_translation"].status == "failed"

    # 5. field_extraction failure preserves transcription & translation
    broken_extract = create_simulated_pipeline()
    monkeypatch.setattr(broken_extract.form_engine, "extract", Mock(side_effect=RuntimeError("extract boom")))
    ext_fail = broken_extract.process("land_area", kannada_text="ಎರಡೂವರೆ ಎಕರೆ")
    assert ext_fail.success is False
    assert ext_fail.failed_stage == "field_extraction"
    assert ext_fail.translation == "Two and a half acres."

    # 6. validation failure
    broken_val = create_simulated_pipeline()
    monkeypatch.setattr(
        broken_val,
        "_validate_extracted_values",
        Mock(side_effect=RuntimeError("validation boom")),
    )
    val_fail = broken_val.process("land_area", kannada_text="ಎರಡೂವರೆ ಎಕರೆ")
    assert val_fail.success is False
    assert val_fail.failed_stage == "validation"
    assert val_fail.validation.status == "error"


def test_domain_validation_rejection_disagreement_and_conflict():
    pipeline = create_simulated_pipeline(translations={
        "ನನ್ನ ಹೆಸರು ನೀಲಾ": "My name is Blue.",
    })

    # Schema bound failure (age 17 < 18)
    underage = pipeline.process("age", kannada_text="ಹದಿನೇಳು ವರ್ಷ")
    assert underage.success is True
    assert underage.status == "needs_correction"
    assert underage.validation.status == "invalid"
    assert underage.validation.is_valid is False
    assert underage.validation.candidate_values == {"age": 17}
    assert underage.extracted_values == {}
    assert underage.confirmation_request.action == "correct"

    # Kannada / English disagreement
    disagree = pipeline.process("applicant_name", kannada_text="ನನ್ನ ಹೆಸರು ನೀಲಾ")
    assert disagree.success is True
    assert disagree.status == "needs_correction"
    assert disagree.validation.status == "disagree"
    assert disagree.validation.disagreements == ["applicant_name"]

    # Conflict with previously confirmed field value
    conflict = pipeline.process(
        "land_area",
        kannada_text="ಎರಡೂವರೆ ಎಕರೆ",
        confirmed_values={"land_unit": "hectares"},
    )
    assert conflict.success is True
    assert conflict.status == "needs_correction"
    assert conflict.validation.status == "conflict"
    assert conflict.extracted_values == {}


def test_model_lifecycle_prevents_repeated_loading_in_standard_mode(tmp_path, monkeypatch):
    pytest.importorskip("soundfile")
    wav_path = write_synthetic_wav(tmp_path / "sample.wav")

    asr_loader = Mock(return_value=Mock(return_value="ನನ್ನ ಹೆಸರು ರಮೇಶ್"))
    monkeypatch.setattr(asr_recognizer_mod, "load_local_model", asr_loader)

    fake_runtime = _make_fake_translation_runtime(tmp_path)
    tr_loader = Mock(return_value=fake_runtime)
    monkeypatch.setattr(translator_mod, "_load_runtime", tr_loader)

    with JanavaniPipeline(memory_mode="standard", translation_model_dir=tmp_path, unload_on_close=True) as pipe:
        r1 = pipe.process("applicant_name", audio_path=wav_path)
        r2 = pipe.process("applicant_name", audio_path=wav_path)
        r3 = pipe.process("applicant_name", kannada_text="ನನ್ನ ಹೆಸರು ರಮೇಶ್")

        assert r1.model_lifecycle.asr_load_count == 1
        assert r1.model_lifecycle.translator_load_count == 1
        assert r2.model_lifecycle.asr_cache_hits == 1
        assert r2.model_lifecycle.translator_cache_hits == 1
        assert r3.model_lifecycle.translator_cache_hits == 2
        assert r3.model_lifecycle.asr_loaded is True
        assert r3.model_lifecycle.translator_loaded is True
        asr_loader.assert_called_once()
        tr_loader.assert_called_once()

    assert pipe.lifecycle.snapshot().asr_loaded is False
    assert pipe.lifecycle.snapshot().translator_loaded is False


def test_memory_saving_modes_control_unloading_and_decoding_options(tmp_path, monkeypatch):
    pytest.importorskip("soundfile")
    wav_path = write_synthetic_wav(tmp_path / "sample.wav")

    events: list[str] = []

    class TrackingRecognizer(SpeechRecognizer):
        def load(self) -> bool:
            events.append("asr_load")
            self._model = Mock(return_value="ನನ್ನ ಹೆಸರು ರಮೇಶ್")
            return True

        def unload(self) -> bool:
            events.append("asr_unload")
            return super().unload()

    class TrackingTranslator:
        def __init__(self, *, num_beams: int = 5, torch_dtype: str = "float32"):
            self._loaded = False
            self.num_beams = num_beams
            self.torch_dtype = torch_dtype

        @property
        def is_loaded(self) -> bool:
            return self._loaded

        def load(self) -> str:
            events.append("tr_load")
            self._loaded = True
            return "cpu"

        def unload(self) -> bool:
            if not self._loaded:
                return False
            events.append("tr_unload")
            self._loaded = False
            return True

        def translate(self, text: str) -> str:
            if not self._loaded:
                self.load()
            return "My name is Ramesh."

    # Balanced mode unloads ASR before translation loads, while keeping translator loaded across turns.
    balanced_tr = TrackingTranslator(num_beams=3)
    balanced_pipe = JanavaniPipeline(
        memory_mode="balanced",
        recognizer=TrackingRecognizer(),
        translator=balanced_tr,
    )
    resp_bal_1 = balanced_pipe.process("applicant_name", audio_path=wav_path)
    resp_bal_2 = balanced_pipe.process("applicant_name", kannada_text="ನನ್ನ ಹೆಸರು ರಮೇಶ್")
    assert events == ["asr_load", "asr_unload", "tr_load"]
    assert resp_bal_1.model_lifecycle.asr_loaded is False
    assert resp_bal_1.model_lifecycle.asr_unload_count == 1
    assert resp_bal_2.model_lifecycle.translator_loaded is True
    assert resp_bal_2.model_lifecycle.translator_cache_hits == 1

    # Low-memory mode unloads BOTH ASR and translator after their stages and uses num_beams=1.
    events.clear()
    low_cfg = MemoryConfig.from_mode("low_memory")
    assert low_cfg.translation_num_beams == 1
    low_tr = TrackingTranslator(num_beams=low_cfg.translation_num_beams)
    low_pipe = JanavaniPipeline(
        memory_config=low_cfg,
        recognizer=TrackingRecognizer(),
        translator=low_tr,
    )
    resp_low = low_pipe.process("applicant_name", audio_path=wav_path)
    assert events == ["asr_load", "asr_unload", "tr_load", "tr_unload"]
    assert resp_low.model_lifecycle.asr_loaded is False
    assert resp_low.model_lifecycle.translator_loaded is False
    assert resp_low.model_lifecycle.asr_unload_count == 1
    assert resp_low.model_lifecycle.translator_unload_count == 1

    # Verify Translator receives custom num_beams and torch_dtype from MemoryConfig.
    tr_loader = Mock(return_value=_make_fake_translation_runtime(tmp_path, torch_dtype="bfloat16"))
    monkeypatch.setattr(translator_mod, "_load_runtime", tr_loader)
    custom_cfg = MemoryConfig.from_mode(
        "low_memory",
        translation_num_beams=2,
        translation_dtype="bfloat16",
    )
    custom_pipe = JanavaniPipeline(memory_config=custom_cfg, translation_model_dir=tmp_path)
    custom_pipe.process("applicant_name", kannada_text="ನನ್ನ ಹೆಸರು ರಮೇಶ್")
    tr_loader.assert_called_once_with(tmp_path.resolve(), "cpu", torch_dtype="bfloat16")
    assert tr_loader.return_value.translate.call_args.kwargs["num_beams"] == 2


@pytest.mark.parametrize("with_combined_unit", [True, False])
def test_interactive_assistant_completes_agricultural_loan_and_exports_json(tmp_path, with_combined_unit):
    pytest.importorskip("soundfile")
    audio_name_wav = write_synthetic_wav(tmp_path / "name.wav")
    missing_wav = tmp_path / "missing.wav"
    export_path = tmp_path / "out" / "fictional_application.json"

    pipeline = create_simulated_pipeline(
        audio_transcripts={str(audio_name_wav): "ನನ್ನ ಹೆಸರು ರಮೇಶ್"},
        translations={"ನನ್ನ ಹೆಸರು ದೀಪಾ": "My name is Dipa."},
    )

    # Exercises: audio missing error recovery -> audio ASR -> reject -> correct (manual English / Kannada) ->
    # schema invalid age (17) -> valid age -> status command -> sequential fields -> JSON export.
    answers = [
        f"audio:{missing_wav}",       # fails at audio_preprocessing, stays on applicant_name
        f"audio:{audio_name_wav}",    # extracts Ramesh
        "r",                          # reject proposal
        "ನನ್ನ ಹೆಸರು ದೀಪಾ",          # extracts Dipa
        "c",                          # user chooses to correct spelling
        "en:Deepa",                   # manual English correction
        "y",                          # confirm applicant_name = Deepa
        "ಹದಿನೇಳು ವರ್ಷ",              # age 17 fails schema min=18 -> needs_correction
        "ನನ್ನ ವಯಸ್ಸು ಮೂವತ್ತೆರಡು ವರ್ಷ",  # valid 32
        "y",                          # confirm age
        "status",                     # prints draft status, stays on village
        "ನನ್ನ ಗ್ರಾಮ ಶಿವಪುರ",         # village
        "y",
        "ನನ್ನ ಜಿಲ್ಲೆ ಮೈಸೂರು",         # district
        "y",
        "ಸರ್ವೆ ಸಂಖ್ಯೆ ೦೦೭/೦೨A",       # survey_number
        "y",
    ]
    if with_combined_unit:
        answers.extend(["ಎರಡೂವರೆ ಎಕರೆ", "y"])  # confirms land_area + land_unit together
    else:
        answers.extend(["ಎರಡೂವರೆ", "y", "ಎಕರೆ", "y"])  # asks land_unit sequentially
    answers.extend([
        "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ",     # crop_type
        "y",
        "ನನಗೆ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ ಸಾಲ ಬೇಕು",  # requested_loan_amount
        "y",
        "ಬೀಜ ಮತ್ತು ಗೊಬ್ಬರ ಖರೀದಿಸಲು ಸಾಲ ಬೇಕು",  # loan_purpose
        "y",
        "y",                          # confirm JSON export
    ])

    inputs = iter(answers)
    logs: list[str] = []
    assistant = InteractiveFormAssistant(
        pipeline,
        input_fn=lambda prompt: next(inputs),
        output_fn=logs.append,
    )
    exported = assistant.run(output_path=export_path)

    assert exported is not None
    assert export_path.is_file()
    saved = json.loads(export_path.read_text(encoding="utf-8"))
    assert saved["fictional_demo"] is True
    assert saved["template_id"] == "agricultural_loan"
    assert saved["template_version"] == 1
    assert saved["inference_mode"] == "simulated_demo"
    assert saved["fields"] == {
        "applicant_name": "Deepa",
        "age": 32,
        "village": "Shivapura",
        "district": "Mysuru",
        "survey_number": "007/02A",
        "land_area": 2.5,
        "land_unit": "acres",
        "crop_type": "Paddy",
        "requested_loan_amount": 50000,
        "loan_purpose": "Buy seeds and fertilizer",
    }
    assert any("Failed at stage 'audio_preprocessing'" in line for line in logs)
    assert any("Confirmed fields so far" in line for line in logs)


def test_interactive_assistant_quit_does_not_export(tmp_path):
    export_path = tmp_path / "aborted.json"
    pipeline = create_simulated_pipeline()
    answers = iter(["ನನ್ನ ಹೆಸರು ರಮೇಶ್", "q"])
    assistant = InteractiveFormAssistant(
        pipeline,
        input_fn=lambda _: next(answers),
        output_fn=lambda _: None,
    )
    assert assistant.run(output_path=export_path) is None
    assert not export_path.exists()


@pytest.mark.parametrize(
    ("transcript", "expected"),
    [
        ("ಹೌದು", "confirm"),
        ("ಹೌದು ಸರಿಯಾಗಿದೆ", "confirm"),
        ("ಇಲ್ಲ", "reject"),
        ("ಸರಿಯಿಲ್ಲ", "reject"),
        ("ಬದಲಾಯಿಸಿ", "correct"),
        ("ಹೌದು ಬಹುಶಃ", "unknown"),
    ],
)
def test_spoken_confirmation_accepts_only_unambiguous_phrases(transcript, expected):
    assert _parse_spoken_confirmation(transcript) == expected


@pytest.mark.parametrize(
    ("transcript", "manual_action", "confirmed"),
    [
        ("ಹೌದು", None, True),
        ("ಇಲ್ಲ", None, False),
        ("ಬಹುಶಃ ಹೌದು", "y", True),
    ],
)
def test_voice_confirmation_and_manual_fallback(
    transcript, manual_action, confirmed, tmp_path
):
    answers = ["ನನ್ನ ಹೆಸರು ರಮೇಶ್", "audio:confirmation.wav"]
    if manual_action is not None:
        answers.append(manual_action)
    answers.append("quit")
    inputs = iter(answers)
    logs = []
    recognizer = Mock()
    recognizer.transcribe.return_value = transcript
    assistant = InteractiveFormAssistant(
        create_simulated_pipeline(),
        input_fn=lambda _: next(inputs),
        output_fn=logs.append,
        confirmation_recognizer=recognizer,
    )

    assert assistant.run(output_path=tmp_path / "not-exported.json") is None
    assert any("Session aborted by user" in line for line in logs)
    assert any("Confirmed applicant_name" in line for line in logs) is confirmed
    if transcript == "ಬಹುಶಃ ಹೌದು":
        assert any("Speech was not an unambiguous" in line for line in logs)


def test_missing_voice_confirmation_model_requires_manual_action(tmp_path):
    answers = iter(["ನನ್ನ ಹೆಸರು ರಮೇಶ್", "audio:confirmation.wav", "y", "quit"])
    logs = []
    recognizer = Mock()
    recognizer.transcribe.side_effect = SpeechRecognitionError("local ASR model unavailable")
    assistant = InteractiveFormAssistant(
        create_simulated_pipeline(),
        input_fn=lambda _: next(answers),
        output_fn=logs.append,
        confirmation_recognizer=recognizer,
    )

    assert assistant.run(output_path=tmp_path / "not-exported.json") is None
    assert any("VOICE CONFIRMATION UNAVAILABLE" in line for line in logs)
    assert any("Confirmed applicant_name" in line for line in logs)


def test_assistant_speaks_reusable_questions_and_normalized_readback(tmp_path):
    class FakeTTS:
        def __init__(self):
            self.questions = []
            self.messages = []

        def synthesize_question(self, question_id, text):
            self.questions.append((question_id, text))
            return SpeechArtifact(Path("question.wav"), "indic-tts", 4.0, False)

        def synthesize(self, text):
            self.messages.append(text)
            path = tmp_path / f"readback-{len(self.messages)}.wav"
            path.write_bytes(b"temporary voice response")
            return SpeechArtifact(path, "indic-tts", 9.0, False, ephemeral=True)

    answers = iter(["repeat", "ನನ್ನ ಹೆಸರು ರಮೇಶ್", "p", "y", "quit"])
    logs = []
    tts = FakeTTS()
    assistant = InteractiveFormAssistant(
        create_simulated_pipeline(),
        input_fn=lambda _: next(answers),
        output_fn=logs.append,
        tts_service=tts,
        audio_playback=True,
        audio_player=Mock(),
    )

    assert assistant.run(output_path=tmp_path / "not-exported.json") is None
    assert tts.questions.count(("applicant_name", "ಅರ್ಜಿದಾರರ ಪೂರ್ಣ ಹೆಸರು ಏನು?")) == 2
    assert tts.messages == [
        "ಅರ್ಜಿದಾರರ ಹೆಸರು Ramesh. ಇದು ಸರಿಯೇ?",
        "ಅರ್ಜಿದಾರರ ಹೆಸರು Ramesh. ಇದು ಸರಿಯೇ?",
    ]
    assert assistant.tts_latency_ms == 30.0
    assert not list(tmp_path.glob("readback-*.wav"))
    assert any("Read-back (kn)" in line for line in logs)


def test_terminal_cli_commands_and_demo_workflow(tmp_path, capsys):
    # CLI single-field simulated run via JSON output
    code = pipeline_cli.main([
        "run",
        "--field", "land_area",
        "--text", "ಎರಡೂವರೆ ಎಕರೆ",
        "--memory-mode", "balanced",
        "--simulate",
        "--json",
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["inference_mode"] == "simulated_demo"
    assert payload["extracted_values"] == {"land_area": 2.5, "land_unit": "acres"}

    # Real mode fails visibly when local checkpoints are missing
    real_code = pipeline_cli.main([
        "run",
        "--field", "land_area",
        "--text", "ಎರಡೂವರೆ ಎಕರೆ",
        "--translation-model-dir", str(tmp_path / "missing_checkpoint"),
        "--json",
    ])
    assert real_code == 1
    failed_payload = json.loads(capsys.readouterr().out)
    assert failed_payload["failed_stage"] == "english_translation"

    # Demo workflow with explicit simulate flag
    demo_export = tmp_path / "demo_loan.json"
    demo_result = run_demo_workflow(simulate=True, memory_mode="standard", export_path=demo_export)
    assert demo_result["executed"] is True
    assert demo_result["inference_mode"] == "simulated_demo"
    assert demo_result["audio_turn"]["extracted_values"] == {"land_area": 2.0, "land_unit": "acres"}
    assert demo_result["error_stage_tracking_turn"]["failed_stage"] == "audio_preprocessing"
    assert demo_export.is_file()

    # Subprocess smoke test of the terminal command itself
    proc = subprocess.run(
        [
            sys.executable, "-m", "ai_engine.pipeline",
            "run", "--field", "crop_type", "--text", "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ", "--simulate", "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    sub_payload = json.loads(proc.stdout)
    assert sub_payload["extracted_value"] == "Paddy"
