"""Local offline Kannada text-to-speech synthesis, caching, and confirmation read-back."""

from .errors import (
    AudioPlaybackError,
    InvalidTtsInputError,
    TextToSpeechError,
    TtsModelUnavailableError,
)
from .messages import format_kannada_confirmation, format_kannada_question
from .model_store import (
    INDIC_TTS_LICENSE,
    MMS_MODEL_ID,
    MMS_MODEL_LICENSE,
    MMS_MODEL_REVISION,
    download_mms_model,
    verify_local_indic_tts_dir,
    verify_local_mms_model,
)
from .normalizer import (
    integer_to_kannada_words,
    latin_to_kannada_phonetic,
    normalize_kannada_tts_text,
    number_to_kannada_words,
    survey_to_kannada_words,
)
from .playback import PlaybackResult, play_wav
from .synthesizer import AudioSource, FallbackPolicy, KannadaSynthesizer, SynthesisResult, TtsBackend

__all__ = [
    "INDIC_TTS_LICENSE",
    "MMS_MODEL_ID",
    "MMS_MODEL_LICENSE",
    "MMS_MODEL_REVISION",
    "AudioPlaybackError",
    "AudioSource",
    "FallbackPolicy",
    "InvalidTtsInputError",
    "KannadaSynthesizer",
    "PlaybackResult",
    "SynthesisResult",
    "TextToSpeechError",
    "TtsBackend",
    "TtsModelUnavailableError",
    "download_mms_model",
    "format_kannada_confirmation",
    "format_kannada_question",
    "integer_to_kannada_words",
    "latin_to_kannada_phonetic",
    "normalize_kannada_tts_text",
    "number_to_kannada_words",
    "play_wav",
    "survey_to_kannada_words",
    "verify_local_indic_tts_dir",
    "verify_local_mms_model",
]
