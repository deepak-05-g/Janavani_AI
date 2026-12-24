"""Exceptions for local Kannada text-to-speech synthesis and playback."""


class TextToSpeechError(Exception):
    """Base error for Kannada text-to-speech synthesis and audio output."""


class InvalidTtsInputError(TextToSpeechError):
    """Input text or synthesis configuration is invalid for Kannada TTS."""


class TtsModelUnavailableError(TextToSpeechError):
    """Required local TTS checkpoint or prerecorded audio is unavailable."""


class AudioPlaybackError(TextToSpeechError):
    """Playing back synthesized WAV audio failed."""
