"""Explicitly labeled simulated doubles and end-to-end demonstration helpers.

Simulated ASR and translation doubles exist solely to demonstrate the pipeline
when gated AI4Bharat checkpoints are not locally provisioned. Normal pipeline
calls never fall back silently to simulated outputs.
"""

import json
import math
import struct
import tempfile
import wave
from pathlib import Path

from ai_engine.asr.errors import SpeechRecognitionError
from ai_engine.asr.model_store import cache_directory as asr_cache_directory
from ai_engine.asr.model_store import verify_review as verify_asr_review
from ai_engine.translation.errors import TranslationError
from ai_engine.translation.model_store import resolve_model_dir
from ai_engine.translation.model_store import verify_local_model as verify_translation_review
from ai_engine.translation.translator import validate_text

from .config import DeviceType, MemoryConfig, MemoryMode
from .models import InferenceMode
from .service import JanavaniPipeline

_DEFAULT_AUDIO_TRANSCRIPT = "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ"

_CURATED_DEMO_TRANSLATIONS: dict[str, str] = {
    "ನನ್ನ ಹೆಸರು ರಮೇಶ್": "My name is Ramesh.",
    "ರಮೇಶ್": "Ramesh",
    "ನನ್ನ ಹೆಸರು ಕಾವ್ಯಾ": "My name is Kavya.",
    "ಕಾವ್ಯಾ": "Kavya",
    "ಗೀತಾ": "Gita",
    "ಅರ್ಜಿದಾರರ ಹೆಸರು ಮಂಜುನಾಥ್": "Applicant name is Manjunath.",
    "ನನ್ನ ಹೆಸರು ದೀಪಾ": "My name is Dipa.",
    "ನನ್ನ ಹೆಸರು K. ಕಿರಣ್": "My name is K. Kiran.",
    "ನನ್ನ ವಯಸ್ಸು ಮೂವತ್ತೆರಡು ವರ್ಷ": "My age is 32 years.",
    "ಮೂವತ್ತೆರಡು ವರ್ಷ": "32 years.",
    "ಮೂವತ್ತೆರಡು": "32",
    "ಮೂವತ್ತು": "30",
    "ಮೂವತ್ತು ವರ್ಷ": "30 years.",
    "ಹದಿನೇಳು ವರ್ಷ": "17 years.",
    "ನನ್ನ ವಯಸ್ಸು ಹದಿನೇಳು ವರ್ಷ": "My age is 17 years.",
    "ನನ್ನ ಗ್ರಾಮ ಶಿವಪುರ": "My village is Shivapura.",
    "ಶಿವಪುರ": "Shivapura",
    "ದೇವಪುರ ಗ್ರಾಮ": "Devapura village",
    "ನನ್ನ ಊರು ಆನಂದಪುರ": "My village is Anandapura.",
    "ನನ್ನ ಜಿಲ್ಲೆ ಮೈಸೂರು": "My district is Mysuru.",
    "ಮೈಸೂರು": "Mysuru",
    "ಬೆಳಗಾವಿ ಜಿಲ್ಲೆ": "Belagavi district",
    "ಮಂಡ್ಯ": "Mandya",
    "ಸರ್ವೆ ಸಂಖ್ಯೆ ೦೦೭/೦೨A": "Survey number is 007/02A",
    "೦೦೭/೦೨A": "007/02A",
    "೦೦೭/೦೨": "007/02",
    "ಸೊನ್ನೆ ಸೊನ್ನೆ ಏಳು ಸ್ಲ್ಯಾಶ್ ಎರಡು": "zero zero seven slash two",
    "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ": "I have two acres of land.",
    "ಎರಡೂವರೆ ಎಕರೆ": "Two and a half acres.",
    "ಎರಡೂವರೆ": "Two and a half",
    "ಎಕರೆ": "Acres",
    "ಹೆಕ್ಟೇರ್": "Hectares",
    "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ": "I grow paddy.",
    "ಭತ್ತ": "Paddy",
    "ಈ ಬಾರಿ ನಾನು ರಾಗಿ ಬಿತ್ತುತ್ತೇನೆ": "I will sow finger millet this time.",
    "ನಾನು ಕಬ್ಬು ಬೆಳೆಯುತ್ತೇನೆ": "I grow sugarcane.",
    "ನನಗೆ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ ಸಾಲ ಬೇಕು": "I need a loan of fifty thousand rupees.",
    "ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ": "Fifty thousand rupees.",
    "ಒಂದು ಲಕ್ಷ": "One lakh",
    "ಒಂದು ಲಕ್ಷ ರೂಪಾಯಿ": "One lakh rupees.",
    "ಬೀಜ ಮತ್ತು ಗೊಬ್ಬರ ಖರೀದಿಸಲು ಸಾಲ ಬೇಕು": "I need a loan to buy seeds and fertilizer.",
    "ಬೀಜ ಖರೀದಿಸಲು": "To buy seeds",
    "ಬೀಜ ಖರೀದಿಸಲು ಸಾಲ ಬೇಕು": "I need a loan to buy seeds.",
    "ಹನಿ ನೀರಾವರಿ ವ್ಯವಸ್ಥೆ ಅಳವಡಿಸಲು ಹಣ ಬೇಕು": "I need money to install a drip irrigation system.",
    "ಕುರಿ ಸಾಕಣೆಗಾಗಿ": "I need a loan to raise sheep.",
}


def _load_curated_fixture_translations() -> dict[str, str]:
    translations = dict(_CURATED_DEMO_TRANSLATIONS)
    dataset = Path(__file__).resolve().parents[1] / "translation" / "data" / "fictional_form_answers.jsonl"
    if dataset.is_file():
        for line in dataset.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            translations.setdefault(row["kannada"], row["reference_english"])
    return translations


class SimulatedSpeechRecognizer:
    """Fixture-backed ASR double for clearly labeled demonstrations."""

    def __init__(self, transcript_map: dict[str, str] | None = None, default_transcript: str = _DEFAULT_AUDIO_TRANSCRIPT):
        self._loaded = False
        self._transcript_map = dict(transcript_map or {})
        self._default_transcript = default_transcript

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def load(self) -> bool:
        if self._loaded:
            return False
        self._loaded = True
        return True

    def unload(self) -> bool:
        if not self._loaded:
            return False
        self._loaded = False
        return True

    def transcribe(self, wav_path: str | Path) -> str:
        self.load()
        path = Path(wav_path)
        for key in (str(path), path.name, path.stem):
            if key in self._transcript_map:
                return self._transcript_map[key]
        return self._default_transcript


class SimulatedTranslator:
    """Fixture-backed translator double for clearly labeled demonstrations."""

    def __init__(self, translations: dict[str, str] | None = None):
        self._loaded = False
        self._translations = _load_curated_fixture_translations()
        if translations:
            self._translations.update(translations)

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def load(self) -> str:
        self._loaded = True
        return "simulated"

    def unload(self) -> bool:
        if not self._loaded:
            return False
        self._loaded = False
        return True

    def translate(self, text: str) -> str:
        cleaned = validate_text(text)
        self.load()
        if cleaned in self._translations:
            return self._translations[cleaned]
        raise TranslationError(
            "Simulated demo translator does not have a curated fixture translation for this Kannada text."
        )


def check_real_models_available(translation_model_dir: str | Path | None = None) -> dict:
    """Check whether local reviewed ASR and translation checkpoints are provisioned."""
    asr_ready = True
    asr_reason = None
    try:
        verify_asr_review(asr_cache_directory())
    except SpeechRecognitionError as exc:
        asr_ready = False
        asr_reason = str(exc)

    translation_ready = True
    translation_reason = None
    try:
        verify_translation_review(resolve_model_dir(translation_model_dir))
    except TranslationError as exc:
        translation_ready = False
        translation_reason = str(exc)

    return {
        "asr_ready": asr_ready,
        "asr_reason": asr_reason,
        "translation_ready": translation_ready,
        "translation_reason": translation_reason,
    }


def write_synthetic_wav(path: Path, *, sample_rate: int = 16_000, seconds: float = 0.5, amplitude: float = 0.2) -> Path:
    """Create a synthetic PCM WAV file purely for audio-preprocessing and demo tests."""
    num_frames = round(sample_rate * seconds)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_frames):
            sample = int(32767 * amplitude * math.sin(2 * math.pi * 440.0 * i / sample_rate))
            frames.extend(struct.pack("<h", sample))
        wav_file.writeframes(bytes(frames))
    return path


def create_simulated_pipeline(
    *,
    memory_mode: MemoryMode = "standard",
    memory_config: "MemoryConfig | None" = None,
    device: DeviceType = "cpu",
    template=None,
    audio_transcripts: dict[str, str] | None = None,
    translations: dict[str, str] | None = None,
) -> JanavaniPipeline:
    """Create a pipeline wired with clearly labeled simulated ASR and translation doubles."""
    return JanavaniPipeline(
        memory_mode=memory_mode,
        memory_config=memory_config,
        device=device,
        template=template,
        recognizer=SimulatedSpeechRecognizer(transcript_map=audio_transcripts),
        translator=SimulatedTranslator(translations=translations),
        inference_mode="simulated_demo",
    )


def run_demo_workflow(
    *,
    simulate: bool = False,
    memory_mode: MemoryMode = "standard",
    device: DeviceType = "cpu",
    audio_path: Path | None = None,
    translation_model_dir: str | Path | None = None,
    export_path: Path | None = None,
) -> dict:
    """Execute a complete end-to-end workflow demonstration and return structured evidence."""
    status = check_real_models_available(translation_model_dir)
    real_ready = status["asr_ready"] and status["translation_ready"]
    inference_mode: InferenceMode = "real" if (real_ready and not simulate) else "simulated_demo"

    if not real_ready and not simulate:
        return {
            "executed": False,
            "inference_mode": "real",
            "model_availability": status,
            "message": (
                "Local reviewed ASR and/or translation checkpoints are not provisioned. "
                "Provision them per ai_engine/asr/README.md and ai_engine/translation/README.md, "
                "or pass --simulate for an explicitly labeled simulated demonstration."
            ),
        }

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        demo_wav = audio_path
        if demo_wav is None:
            demo_wav = write_synthetic_wav(tmp / "demo_land_area.wav")

        if inference_mode == "simulated_demo":
            pipeline = create_simulated_pipeline(
                memory_mode=memory_mode,
                device=device,
                audio_transcripts={
                    str(demo_wav): "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ",
                    demo_wav.name: "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ",
                },
            )
        else:
            pipeline = JanavaniPipeline(
                memory_mode=memory_mode,
                device=device,
                translation_model_dir=translation_model_dir,
                inference_mode="real",
            )

        with pipeline:
            audio_response = pipeline.process("land_area", audio_path=demo_wav)
            text_reuse_response = pipeline.process("crop_type", kannada_text="ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ")
            validation_fail_response = pipeline.process("age", kannada_text="ಹದಿನೇಳು ವರ್ಷ")
            stage_error_response = pipeline.process("applicant_name", audio_path=tmp / "missing.wav")

            from .assistant import InteractiveFormAssistant

            scripted_inputs = iter([
                "ನನ್ನ ಹೆಸರು ರಮೇಶ್", "y",
                "ನನ್ನ ವಯಸ್ಸು ಮೂವತ್ತೆರಡು ವರ್ಷ", "y",
                "ನನ್ನ ಗ್ರಾಮ ಶಿವಪುರ", "y",
                "ನನ್ನ ಜಿಲ್ಲೆ ಮೈಸೂರು", "y",
                "ಸರ್ವೆ ಸಂಖ್ಯೆ ೦೦೭/೦೨A", "y",
                "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ", "r",
                "ಎರಡೂವರೆ ಎಕರೆ", "y",
                "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ", "y",
                "ನನಗೆ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ ಸಾಲ ಬೇಕು", "y",
                "ಬೀಜ ಮತ್ತು ಗೊಬ್ಬರ ಖರೀದಿಸಲು ಸಾಲ ಬೇಕು", "y",
                "y",
            ])
            transcript_lines: list[str] = []
            target_export = export_path or (tmp / "completed_fictional_loan.json")
            assistant = InteractiveFormAssistant(
                pipeline,
                input_fn=lambda prompt: next(scripted_inputs),
                output_fn=transcript_lines.append,
            )
            exported = assistant.run(output_path=target_export)

        return {
            "executed": True,
            "inference_mode": inference_mode,
            "model_availability": status,
            "memory_mode": memory_mode,
            "audio_preprocessing_real": True,
            "form_extraction_real": True,
            "audio_turn": audio_response.model_dump(mode="json"),
            "text_reuse_turn": text_reuse_response.model_dump(mode="json"),
            "validation_rejection_turn": validation_fail_response.model_dump(mode="json"),
            "error_stage_tracking_turn": stage_error_response.model_dump(mode="json"),
            "exported_application": exported.model_dump(mode="json") if exported else None,
            "export_path": str(target_export) if export_path else None,
        }
