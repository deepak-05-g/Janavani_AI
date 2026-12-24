"""Local Kannada speech synthesis, playback, and confirmation wording."""

import hashlib
import os
import re
import subprocess
import tempfile
import unicodedata
import wave
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from threading import RLock
from time import perf_counter
from typing import Literal

from ai_engine.forms.models import FieldValues

DEFAULT_MODEL_DIR = Path("artifacts") / "models" / "indic-tts" / "kn"
DEFAULT_CACHE_DIR = Path("artifacts") / "tts-cache"
DEFAULT_QUESTION_AUDIO_DIR = Path("fixtures") / "kannada_audio" / "questions"

_NUMBER_WORDS = (
    "ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು",
    "ಹತ್ತು", "ಹನ್ನೊಂದು", "ಹನ್ನೆರಡು", "ಹದಿಮೂರು", "ಹದಿನಾಲ್ಕು", "ಹದಿನೈದು", "ಹದಿನಾರು",
    "ಹದಿನೇಳು", "ಹದಿನೆಂಟು", "ಹತ್ತೊಂಬತ್ತು",
)
_TENS = {
    2: ("ಇಪ್ಪತ್ತು", "ಇಪ್ಪತ್ತ"),
    3: ("ಮೂವತ್ತು", "ಮೂವತ್ತ"),
    4: ("ನಲವತ್ತು", "ನಲವತ್ತ"),
    5: ("ಐವತ್ತು", "ಐವತ್ತ"),
    6: ("ಅರವತ್ತು", "ಅರವತ್ತ"),
    7: ("ಎಪ್ಪತ್ತು", "ಎಪ್ಪತ್ತ"),
    8: ("ಎಂಬತ್ತು", "ಎಂಬತ್ತ"),
    9: ("ತೊಂಬತ್ತು", "ತೊಂಬತ್ತ"),
}
_TENS_SUFFIXES = {
    1: "ಒಂದು",
    2: "ೆರಡು",
    3: "ಮೂರು",
    4: "ನಾಲ್ಕು",
    5: "ೈದು",
    6: "ಾರು",
    7: "ೇಳು",
    8: "ೆಂಟು",
    9: "ೊಂಬತ್ತು",
}
_HALF_WORDS = {
    0: "ಅರ್ಧ",
    1: "ಒಂದೂವರೆ",
    2: "ಎರಡೂವರೆ",
    3: "ಮೂರೂವರೆ",
    4: "ನಾಲ್ಕೂವರೆ",
    5: "ಐದೂವರೆ",
    6: "ಆರೂವರೆ",
    7: "ಏಳೂವರೆ",
    8: "ಎಂಟೂವರೆ",
    9: "ಒಂಬತ್ತೂವರೆ",
}
_KAN_UNIT = {
    "acres": "ಎಕರೆ",
    "hectares": "ಹೆಕ್ಟೇರ್",
}
_KAN_VALUE = {
    "Paddy": "ಭತ್ತ",
    "Finger millet": "ರಾಗಿ",
    "Maize": "ಮೆಕ್ಕೆಜೋಳ",
    "Sugarcane": "ಕಬ್ಬು",
    "Groundnut": "ನೆಲಗಡಲೆ",
    "Cotton": "ಹತ್ತಿ",
    "Wheat": "ಗೋಧಿ",
    "Sorghum": "ಜೋಳ",
    "Pearl millet": "ಸಜ್ಜೆ",
    "Tomato": "ಟೊಮೇಟೊ",
    "Chickpea": "ಕಡಲೆ",
    "Pigeon pea": "ತೊಗರಿ",
    "Banana": "ಬಾಳೆಹಣ್ಣು",
    "Sunflower": "ಸೂರ್ಯಕಾಂತಿ",
    "Soybean": "ಸೋಯಾಬೀನ್",
    "Buy seeds": "ಬೀಜ ಖರೀದಿಸುವುದು",
    "Buy fertilizer": "ಗೊಬ್ಬರ ಖರೀದಿಸುವುದು",
    "Buy seeds and fertilizer": "ಬೀಜ ಮತ್ತು ಗೊಬ್ಬರ ಖರೀದಿಸುವುದು",
    "Install drip irrigation": "ಹನಿ ನೀರಾವರಿ ವ್ಯವಸ್ಥೆ ಅಳವಡಿಸುವುದು",
    "Buy farm equipment": "ಕೃಷಿ ಉಪಕರಣ ಖರೀದಿಸುವುದು",
    "Buy a tractor": "ಟ್ರ್ಯಾಕ್ಟರ್ ಖರೀದಿಸುವುದು",
    "Fence the field": "ಹೊಲಕ್ಕೆ ಬೇಲಿ ಹಾಕುವುದು",
    "Pay for farm labor": "ಕೃಷಿ ಕೂಲಿ ಪಾವತಿಸುವುದು",
    "Mysuru": "ಮೈಸೂರು",
    "Belagavi": "ಬೆಳಗಾವಿ",
    "Mandya": "ಮಂಡ್ಯ",
    "Dharwad": "ಧಾರವಾಡ",
    "Tumakuru": "ತುಮಕೂರು",
    "Bengaluru Urban": "ಬೆಂಗಳೂರು ನಗರ",
    "Bengaluru Rural": "ಬೆಂಗಳೂರು ಗ್ರಾಮಾಂತರ",
    "Hassan": "ಹಾಸನ",
    "Shivamogga": "ಶಿವಮೊಗ್ಗ",
}
_DIGIT_WORDS = {
    "0": "ಸೊನ್ನೆ",
    "1": "ಒಂದು",
    "2": "ಎರಡು",
    "3": "ಮೂರು",
    "4": "ನಾಲ್ಕು",
    "5": "ಐದು",
    "6": "ಆರು",
    "7": "ಏಳು",
    "8": "ಎಂಟು",
    "9": "ಒಂಬತ್ತು",
}


class TTSUnavailableError(RuntimeError):
    """Raised when a configured local speech backend cannot produce audio."""


class AudioPlaybackError(RuntimeError):
    """Raised when local WAV playback is unavailable or fails."""


@dataclass(frozen=True)
class SpeechArtifact:
    path: Path
    backend: Literal["indic-tts", "espeak-ng", "prerecorded", "mms"]
    latency_ms: float
    cached: bool
    ephemeral: bool = False


def _under_hundred(number: int) -> str:
    if number < 20:
        return _NUMBER_WORDS[number]
    tens, units = divmod(number, 10)
    if units == 0:
        return _TENS[tens][0]
    return _TENS[tens][1] + _TENS_SUFFIXES[units]


def _integer_kannada(number: int) -> str:
    if number < 100:
        return _under_hundred(number)
    if number < 1_000:
        hundreds, remainder = divmod(number, 100)
        prefix = "ನೂರು" if hundreds == 1 else f"{_under_hundred(hundreds)} ನೂರು"
        return f"{prefix} {_integer_kannada(remainder)}".strip() if remainder else prefix
    if number < 100_000:
        thousands, remainder = divmod(number, 1_000)
        prefix = f"{_integer_kannada(thousands)} ಸಾವಿರ"
        return f"{prefix} {_integer_kannada(remainder)}".strip() if remainder else prefix
    if number < 10_000_000:
        lakhs, remainder = divmod(number, 100_000)
        prefix = f"{_integer_kannada(lakhs)} ಲಕ್ಷ"
        return f"{prefix} {_integer_kannada(remainder)}".strip() if remainder else prefix
    crores, remainder = divmod(number, 10_000_000)
    prefix = f"{_integer_kannada(crores)} ಕೋಟಿ"
    return f"{prefix} {_integer_kannada(remainder)}".strip() if remainder else prefix


def number_to_kannada(value: int | float | str) -> str:
    """Render a finite, non-negative number in Kannada words for read-back."""
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("A numeric field is required for Kannada number rendering.") from exc
    if not number.is_finite() or number < 0:
        raise ValueError("Kannada number rendering requires a finite non-negative value.")
    normalized = number.normalize()
    if normalized == normalized.to_integral_value():
        return _integer_kannada(int(normalized))
    integer = int(normalized)
    fraction = normalized - integer
    if fraction == Decimal("0.5") and integer in _HALF_WORDS:
        return _HALF_WORDS[integer]
    decimal_digits = format(normalized, "f").partition(".")[2]
    return f"{_integer_kannada(integer)} ದಶಮಾಂಶ {' '.join(_NUMBER_WORDS[int(digit)] for digit in decimal_digits)}"


def format_kannada_confirmation(field_id: str, values: FieldValues) -> str:
    """Build read-back from schema-normalized values, not the original transcript."""
    if field_id == "land_area":
        area = number_to_kannada(values["land_area"])
        unit = _KAN_UNIT.get(str(values.get("land_unit")), str(values.get("land_unit", "")))
        unit_text = f" {unit}" if unit else ""
        return f"ನಿಮ್ಮ ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ {area}{unit_text}. ಇದು ಸರಿಯೇ?"
    if field_id == "age":
        return f"ನಿಮ್ಮ ವಯಸ್ಸು {number_to_kannada(values[field_id])} ವರ್ಷ. ಇದು ಸರಿಯೇ?"
    if field_id == "insured_amount":
        return f"ವಿಮಾ ಮೊತ್ತ {number_to_kannada(values[field_id])} ರೂಪಾಯಿ. ಇದು ಸರಿಯೇ?"
    if field_id in {"date_of_birth", "sowing_date"}:
        year, month, day = str(values[field_id]).split("-")
        return (f"ವರ್ಷ {number_to_kannada(int(year))} ತಿಂಗಳು {number_to_kannada(int(month))} "
                f"ದಿನ {number_to_kannada(int(day))}. ಇದು ಸರಿಯೇ?")
    if field_id == "address":
        address = "".join(f" {_DIGIT_WORDS[c]} " if c in _DIGIT_WORDS else c for c in str(values[field_id]))
        return f"ವಿಳಾಸ {address}. ಇದು ಸರಿಯೇ?"
    if field_id == "requested_loan_amount":
        return f"ಸಾಲದ ಮೊತ್ತ {number_to_kannada(values[field_id])} ರೂಪಾಯಿ. ಇದು ಸರಿಯೇ?"
    if field_id == "survey_number":
        survey = " ".join(
            _DIGIT_WORDS.get(char, "ಸ್ಲ್ಯಾಶ್" if char == "/" else "ಡ್ಯಾಶ್" if char == "-" else char)
            for char in str(values[field_id])
        )
        return f"ಸರ್ವೆ ಸಂಖ್ಯೆ {survey}. ಇದು ಸರಿಯೇ?"

    labels = {
        "applicant_name": "ಅರ್ಜಿದಾರರ ಹೆಸರು",
        "village": "ಗ್ರಾಮದ ಹೆಸರು",
        "district": "ಜಿಲ್ಲೆ",
        "land_unit": "ವಿಸ್ತೀರ್ಣದ ಅಳತೆ",
        "crop_type": "ಬೆಳೆ",
        "loan_purpose": "ಸಾಲದ ಉದ್ದೇಶ",
        "season": "ಬೆಳೆಯ ಋತು",
        "account_type": "ಖಾತೆಯ ವಿಧ",
    }
    value = str(values[field_id])
    choices = {"Savings": "ಉಳಿತಾಯ", "Current": "ಚಾಲ್ತಿ", "Kharif": "ಮುಂಗಾರು",
               "Rabi": "ಹಿಂಗಾರು", "Summer": "ಬೇಸಿಗೆ"}
    spoken = choices.get(value, _KAN_VALUE.get(value, value))
    return f"{labels.get(field_id, field_id)} {spoken}. ಇದು ಸರಿಯೇ?"


def _local_model_dir() -> Path:
    configured = os.environ.get("JANAVANI_TTS_MODEL_DIR")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_MODEL_DIR.resolve()


class KannadaTTSService:
    """Synthesize Kannada locally and cache generated or prerecorded WAV prompts."""

    def __init__(
        self,
        *,
        backend: Literal["indic-tts", "espeak-ng", "mms"] = "indic-tts",
        model_dir: str | Path | None = None,
        cache_dir: str | Path | None = None,
        prerecorded_question_dir: str | Path | None = None,
        speaker: Literal["male", "female"] = "female",
        synthesizer_factory=None,
        espeak_executable: str = "espeak-ng",
    ):
        if backend not in {"indic-tts", "espeak-ng", "mms"}:
            raise ValueError("Select indic-tts, espeak-ng or mms.")
        self.mms_cache = model_dir
        if speaker not in {"male", "female"}:
            raise ValueError("Indic-TTS speaker must be `male` or `female`.")
        self.backend = backend
        self.model_dir = Path(model_dir).expanduser().resolve() if model_dir else _local_model_dir()
        self.cache_dir = Path(cache_dir or DEFAULT_CACHE_DIR).expanduser().resolve()
        self.prerecorded_question_dir = Path(
            prerecorded_question_dir or DEFAULT_QUESTION_AUDIO_DIR
        ).expanduser().resolve()
        self.speaker = speaker
        self.synthesizer_factory = synthesizer_factory
        self.espeak_executable = espeak_executable
        self._synthesizer = None
        self._lock = RLock()

    def _model_files(self) -> tuple[Path, Path, Path, Path, Path]:
        fastpitch = self.model_dir / "fastpitch"
        hifigan = self.model_dir / "hifigan"
        files = (
            fastpitch / "best_model.pth",
            fastpitch / "config.json",
            fastpitch / "speakers.pth",
            hifigan / "best_model.pth",
            hifigan / "config.json",
        )
        missing = [str(path) for path in files if not path.is_file()]
        if missing:
            raise TTSUnavailableError(
                f"Kannada Indic-TTS checkpoints are missing under {self.model_dir}; "
                "see ai_engine/pipeline/README.md for local setup."
            )
        return files

    def _load_synthesizer(self):
        if self._synthesizer is not None:
            return self._synthesizer
        fastpitch_model, fastpitch_config, speakers, hifigan_model, hifigan_config = self._model_files()
        factory = self.synthesizer_factory
        if factory is None:
            try:
                from TTS.utils.synthesizer import Synthesizer
            except ImportError as exc:
                raise TTSUnavailableError(
                    "Install the reviewed local Indic-TTS inference dependencies in its isolated environment."
                ) from exc
            factory = Synthesizer
        try:
            self._synthesizer = factory(
                tts_checkpoint=str(fastpitch_model),
                tts_config_path=str(fastpitch_config),
                tts_speakers_file=str(speakers),
                tts_languages_file=None,
                vocoder_checkpoint=str(hifigan_model),
                vocoder_config=str(hifigan_config),
                encoder_checkpoint="",
                encoder_config="",
                use_cuda=False,
            )
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
            raise TTSUnavailableError(
                f"Could not initialize local Kannada Indic-TTS ({type(exc).__name__}); "
                "check the isolated environment and reviewed model files."
            ) from exc
        return self._synthesizer

    def _cache_identity(self) -> str:
        if self.backend == "mms":
            from ai_engine.tts.model_store import MMS_MODEL_REVISION
            return MMS_MODEL_REVISION
        if self.backend == "espeak-ng":
            return "espeak-ng-kn"
        try:
            files = self._model_files()
        except TTSUnavailableError:
            return f"indic-tts:{self.model_dir}"
        material = "|".join(
            f"{path.name}:{path.stat().st_size}:{path.stat().st_mtime_ns}" for path in files
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def _cache_path(self, text: str, cache_key: str | None) -> Path:
        key = cache_key or text
        payload = f"{self.backend}\0{self._cache_identity()}\0{key}\0{text}"
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.wav"

    def synthesize(self, text: str, *, cache_key: str | None = None) -> SpeechArtifact:
        """Create a local WAV; cache only when the caller provides a reusable cache key."""
        normalized = unicodedata.normalize("NFC", text).strip() if isinstance(text, str) else ""
        if not normalized or len(normalized) > 1_000 or not re.search(r"[\u0c80-\u0cff]", normalized):
            raise ValueError("Provide a non-empty Kannada text prompt of at most 1,000 characters.")
        start = perf_counter()
        target = self._cache_path(normalized, cache_key) if cache_key is not None else None
        with self._lock:
            if target is not None and target.is_file() and self._is_wav(target):
                return SpeechArtifact(
                    target, self.backend, round((perf_counter() - start) * 1000, 3), True
                )
            temporary_dir = None
            if target is not None:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                temporary_dir = self.cache_dir
            with tempfile.NamedTemporaryFile(
                dir=temporary_dir,
                prefix=f".{target.stem}." if target is not None else "janavani-tts-",
                suffix=".tmp.wav" if target is not None else ".wav",
                delete=False,
            ) as handle:
                temporary = Path(handle.name)
            keep_temporary = False
            try:
                if self.backend == "mms":
                    from ai_engine.tts.synthesizer import KannadaSynthesizer
                    from ai_engine.tts.errors import TextToSpeechError
                    if self._synthesizer is None:
                        self._synthesizer = KannadaSynthesizer(model_cache_dir=self.mms_cache)
                    try:
                        self._synthesizer.synthesize(normalized, output_path=temporary, use_cache=False)
                    except (TextToSpeechError, OSError, RuntimeError) as exc:
                        raise TTSUnavailableError("Check the local MMS Kannada snapshot.") from exc
                elif self.backend == "espeak-ng":
                    self._synthesize_espeak(normalized, temporary)
                else:
                    self._synthesize_indic_tts(normalized, temporary)
                if not temporary.is_file() or not self._is_wav(temporary):
                    raise TTSUnavailableError("The local Kannada TTS backend produced no usable WAV audio.")
                if target is None:
                    keep_temporary = True
                    return SpeechArtifact(
                        temporary,
                        self.backend,
                        round((perf_counter() - start) * 1000, 3),
                        False,
                        ephemeral=True,
                    )
                os.replace(temporary, target)
                return SpeechArtifact(
                    target, self.backend, round((perf_counter() - start) * 1000, 3), False
                )
            finally:
                if not keep_temporary:
                    temporary.unlink(missing_ok=True)

    @staticmethod
    def _is_wav(path: Path) -> bool:
        try:
            with wave.open(str(path), "rb") as source:
                return source.getnframes() > 0 and source.getframerate() > 0
        except (OSError, EOFError, wave.Error):
            return False

    def _synthesize_espeak(self, text: str, output: Path) -> None:
        try:
            result = subprocess.run(
                [self.espeak_executable, "-v", "kn", "-w", str(output), "--stdin"],
                input=text,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as exc:
            raise TTSUnavailableError(
                "The explicitly selected eSpeak NG backend is not installed or executable."
            ) from exc
        if result.returncode != 0:
            raise TTSUnavailableError(
                "eSpeak NG could not synthesize Kannada. Verify that this installed build lists the `kn` voice."
            )

    def _synthesize_indic_tts(self, text: str, output: Path) -> None:
        try:
            import numpy as np
            import soundfile as sf
        except ImportError as exc:
            raise TTSUnavailableError("Install NumPy and SoundFile in the isolated local TTS environment.") from exc
        with self._lock:
            synthesizer = self._load_synthesizer()
            try:
                waveform = np.asarray(synthesizer.tts(text, speaker_name=self.speaker), dtype=np.float32)
                sample_rate = int(synthesizer.output_sample_rate)
            except (OSError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
                raise TTSUnavailableError(
                    f"Local Kannada Indic-TTS synthesis failed ({type(exc).__name__})."
                ) from exc
        if waveform.size == 0 or not np.isfinite(waveform).all() or sample_rate <= 0:
            raise TTSUnavailableError("Local Kannada Indic-TTS returned invalid audio samples.")
        try:
            sf.write(output, waveform, sample_rate, subtype="PCM_16")
        except (OSError, RuntimeError, ValueError) as exc:
            raise TTSUnavailableError("Could not write the synthesized Kannada WAV.") from exc

    def synthesize_question(self, question_id: str, text: str) -> SpeechArtifact:
        """Synthesize and cache a question, or use its explicitly named prerecorded WAV."""
        try:
            return self.synthesize(text, cache_key=f"question:{question_id}")
        except TTSUnavailableError:
            if not re.fullmatch(r"[a-z][a-z0-9_]*", question_id):
                raise ValueError("Question IDs must be lowercase ASCII identifiers.")
            path = self.prerecorded_question_dir / f"{question_id}.wav"
            if not path.is_file() or not self._is_wav(path):
                raise
            return SpeechArtifact(path, "prerecorded", 0.0, True)


def play_wav(path: str | Path) -> None:
    """Play a WAV through the local default audio device; never uses a network service."""
    try:
        import sounddevice as sd
        import soundfile as sf
    except ImportError as exc:
        raise AudioPlaybackError(
            "Install the optional local playback dependencies (SoundDevice and SoundFile)."
        ) from exc
    try:
        audio, sample_rate = sf.read(str(path), dtype="float32", always_2d=False)
        if getattr(audio, "size", 0) == 0:
            raise AudioPlaybackError("The selected WAV contains no audio samples.")
        sd.play(audio, sample_rate)
        sd.wait()
    except AudioPlaybackError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise AudioPlaybackError(f"Could not play local WAV audio ({type(exc).__name__}).") from exc
