"""Optional local microphone-to-WAV CLI with no ML dependencies."""

import argparse
import sys
import wave
from pathlib import Path

from .audio import MAX_SECONDS
from .errors import SpeechRecognitionError


def record_wav(path: Path, seconds: float, device: int | None = None) -> None:
    if path.suffix.lower() != ".wav":
        raise SpeechRecognitionError("Choose an output path ending in .wav.")
    if path.exists():
        raise SpeechRecognitionError(f"Output file already exists: {path}")
    if not path.parent.is_dir():
        raise SpeechRecognitionError(f"Output directory does not exist: {path.parent}")
    if not 0.1 <= seconds <= MAX_SECONDS:
        raise SpeechRecognitionError(f"Recording duration must be between 0.1 and {MAX_SECONDS} seconds.")
    try:
        import sounddevice
    except (ImportError, OSError) as exc:
        raise SpeechRecognitionError(
            "Microphone support requires sounddevice and PortAudio. See ai_engine/asr/README.md."
        ) from exc

    try:
        rate = round(sounddevice.query_devices(device, "input")["default_samplerate"])
        frames = round(seconds * rate)
        with sounddevice.RawInputStream(
            device=device, samplerate=rate, channels=1, dtype="int16"
        ) as stream:
            print(f"Recording for {seconds:g} seconds. Speak now.", file=sys.stderr, flush=True)
            audio, overflowed = stream.read(frames)
    except (sounddevice.PortAudioError, ValueError, OSError) as exc:
        raise SpeechRecognitionError("Could not record. Check microphone access and the input device.") from exc
    if overflowed:
        raise SpeechRecognitionError("The microphone stream lost samples. Try recording again.")

    try:
        with path.open("xb") as output, wave.open(output, "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            wav.writeframes(bytes(audio))
    except FileExistsError as exc:
        raise SpeechRecognitionError(f"Output file already exists: {path}") from exc
    except (OSError, wave.Error) as exc:
        raise SpeechRecognitionError(f"Could not save the WAV file: {path}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record one fictional Kannada answer to a local WAV file.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--device", type=int, help="PortAudio input device index.")
    args = parser.parse_args(argv)
    try:
        record_wav(args.output, args.seconds, args.device)
    except SpeechRecognitionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Saved {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
