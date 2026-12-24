"""Local speech recognition for spoken Kannada answers."""

from .errors import InvalidAudioError, SpeechRecognitionError
from .recognizer import SpeechRecognizer

__all__ = ["InvalidAudioError", "SpeechRecognitionError", "SpeechRecognizer"]
