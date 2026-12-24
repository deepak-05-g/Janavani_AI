"""Local offline WAV audio playback for the CLI prototype."""

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .errors import AudioPlaybackError


class PlaybackResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    played: bool
    backend: str
    audio_path: str
    detail: str | None = None


def _try_sounddevice(path: Path) -> PlaybackResult | None:
    try:
        import sounddevice
        import soundfile
    except (ImportError, OSError):
        return None
    try:
        sounddevice.query_devices(kind="output")
        data, samplerate = soundfile.read(str(path), dtype="float32")
        sounddevice.play(data, samplerate, blocking=True)
        return PlaybackResult(played=True, backend="sounddevice", audio_path=str(path))
    except Exception as exc:
        return PlaybackResult(
            played=False,
            backend="sounddevice_unavailable",
            audio_path=str(path),
            detail=f"Audio output device unavailable ({type(exc).__name__}).",
        )


def _try_platform_player(path: Path) -> PlaybackResult | None:
    if os.name == "nt":
        try:
            import winsound

            winsound.PlaySound(str(path), winsound.SND_FILENAME)
            return PlaybackResult(played=True, backend="winsound", audio_path=str(path))
        except Exception as exc:
            return PlaybackResult(
                played=False,
                backend="winsound_failed",
                audio_path=str(path),
                detail=f"Windows playback unavailable ({type(exc).__name__}).",
            )

    for binary in ("paplay", "pw-play", "aplay", "afplay"):
        exe = shutil.which(binary)
        if exe:
            proc = subprocess.run([exe, str(path)], capture_output=True, text=True, check=False)
            if proc.returncode == 0:
                return PlaybackResult(played=True, backend=binary, audio_path=str(path))
            return PlaybackResult(
                played=False,
                backend=binary,
                audio_path=str(path),
                detail=proc.stderr.strip() or f"{binary} exited with {proc.returncode}.",
            )

    # WSL fallback: delegate WAV playback to Windows SoundPlayer if wslpath & powershell.exe exist.
    if "microsoft" in platform.release().lower() or os.environ.get("WSL_DISTRO_NAME"):
        ps = shutil.which("powershell.exe")
        wslpath = shutil.which("wslpath")
        if ps and wslpath:
            conv = subprocess.run([wslpath, "-w", str(path)], capture_output=True, text=True, check=False)
            if conv.returncode == 0 and conv.stdout.strip():
                win_path = conv.stdout.strip().replace("'", "''")
                cmd = f"(New-Object System.Media.SoundPlayer '{win_path}').PlaySync()"
                proc = subprocess.run([ps, "-NoProfile", "-Command", cmd], capture_output=True, text=True, check=False)
                if proc.returncode == 0:
                    return PlaybackResult(played=True, backend="powershell_soundplayer", audio_path=str(path))
    return None


def play_wav(
    wav_path: str | Path,
    *,
    enabled: bool = True,
    backend: Literal["auto", "sounddevice", "system"] = "auto",
) -> PlaybackResult:
    """Play a local WAV file if enabled and an audio output backend is available."""
    path = Path(wav_path)
    if not enabled:
        return PlaybackResult(
            played=False,
            backend="disabled",
            audio_path=str(path),
            detail="Audio playback disabled.",
        )
    if not path.is_file():
        raise AudioPlaybackError(f"WAV file does not exist for playback: {path}")

    if backend in ("auto", "sounddevice"):
        sd_res = _try_sounddevice(path)
        if sd_res and sd_res.played:
            return sd_res
        if backend == "sounddevice":
            return sd_res or PlaybackResult(
                played=False,
                backend="sounddevice_unavailable",
                audio_path=str(path),
                detail="sounddevice/soundfile not available.",
            )

    if backend in ("auto", "system"):
        sys_res = _try_platform_player(path)
        if sys_res is not None:
            return sys_res

    return PlaybackResult(
        played=False,
        backend="headless_unavailable",
        audio_path=str(path),
        detail="No local audio playback device available; WAV saved on disk.",
    )
