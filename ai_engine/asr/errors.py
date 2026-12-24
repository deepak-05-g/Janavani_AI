class SpeechRecognitionError(Exception):
    """A speech or recording error suitable for the command line."""


class InvalidAudioError(SpeechRecognitionError):
    """An audio file cannot be used as a short form answer."""
