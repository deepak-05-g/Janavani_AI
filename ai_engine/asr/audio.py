"""Prepare one WAV answer for IndicConformer's mono, 16 kHz input."""

from pathlib import Path

from .errors import InvalidAudioError, SpeechRecognitionError

SAMPLE_RATE = 16_000
MAX_SECONDS = 30
MIN_RMS = 0.001
WAV_FORMATS = {"WAV", "WAVEX", "RF64"}
WAV_SUBTYPES = {"PCM_U8", "PCM_16", "PCM_24", "PCM_32", "FLOAT", "DOUBLE"}


def load_wav(filename: str | Path):
    """Return a float32 CPU tensor shaped (1, samples) at 16 kHz."""
    path = Path(filename)
    if not path.is_file():
        raise InvalidAudioError(f"Audio file does not exist: {path}")
    if path.suffix.lower() != ".wav":
        raise InvalidAudioError("Unsupported audio format. Supply a WAV file.")
    try:
        import soundfile
        import torch
        from torchaudio.functional import resample
    except (ImportError, OSError) as exc:
        raise SpeechRecognitionError("Install the speech requirements before reading WAV files.") from exc

    try:
        with soundfile.SoundFile(path) as wav:
            if wav.format not in WAV_FORMATS or wav.subtype not in WAV_SUBTYPES:
                raise InvalidAudioError("Unsupported audio encoding. Export as PCM or floating-point WAV.")
            if wav.channels not in (1, 2):
                raise InvalidAudioError("Record a mono or stereo WAV file.")
            rate = wav.samplerate
            if not 8_000 <= rate <= 192_000:
                raise InvalidAudioError("WAV sample rate must be between 8 and 192 kHz.")
            if wav.frames <= 0:
                raise InvalidAudioError("The WAV file contains no audio samples.")
            if wav.frames > MAX_SECONDS * rate:
                raise InvalidAudioError(f"Recording exceeds {MAX_SECONDS} seconds. Record one short answer.")
            samples = wav.read(wav.frames, dtype="float32", always_2d=True)
            if len(samples) != wav.frames:
                raise InvalidAudioError("The WAV file ended before the expected samples were read.")
    except (OSError, RuntimeError) as exc:
        raise InvalidAudioError("Could not read the WAV file. Check that it is a valid, readable recording.") from exc

    channels = torch.from_numpy(samples.T)
    if not torch.isfinite(channels).all():
        raise InvalidAudioError("The WAV file contains invalid sample values.")
    mono = channels.mean(dim=0, keepdim=True).clamp(-1.0, 1.0)
    if rate != SAMPLE_RATE:
        mono = resample(mono, rate, SAMPLE_RATE).clamp(-1.0, 1.0)
    if mono.std(unbiased=False).item() < MIN_RMS:
        raise InvalidAudioError("The recording is silent or too quiet. Speak closer to the microphone.")
    # Reject severe clipping and sustained broadband noise before decoding.
    # This is a recording-quality heuristic, not an ASR confidence score.
    if (mono.abs() >= 0.999).float().mean().item() > 0.1:
        raise InvalidAudioError("Recording is clipped. Move away from the microphone.")
    if mono.numel() >= SAMPLE_RATE // 4:
        frames = mono.flatten().unfold(0, 512, 256)
        power = torch.fft.rfft(frames * torch.hann_window(512)).abs().square().clamp_min(1e-12)
        flatness = power.log().mean(dim=1).exp() / power.mean(dim=1)
        if (flatness > 0.42).float().mean().item() > 0.9:
            raise InvalidAudioError("Too much background noise. Record again in a quieter place.")
    return mono.contiguous()
