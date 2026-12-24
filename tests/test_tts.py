import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("numpy")
pytest.importorskip("soundfile")
pytest.importorskip("indic_transliteration")

import numpy as np
import soundfile as sf

from ai_engine.pipeline.tts import (
    AudioPlaybackError,
    KannadaTTSService,
    SpeechArtifact,
    TTSUnavailableError,
    format_kannada_confirmation,
    number_to_kannada,
    play_wav,
)


def create_fake_model_files(model_dir: Path) -> None:
    for relative in (
        "fastpitch/best_model.pth",
        "fastpitch/config.json",
        "fastpitch/speakers.pth",
        "hifigan/best_model.pth",
        "hifigan/config.json",
    ):
        path = model_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")


def write_silent_wav(path: Path) -> None:
    sf.write(path, np.zeros(100, dtype=np.float32), 22_050)


def test_number_readback_uses_kannada_words_and_value(tmp_path):
    assert number_to_kannada(32) == "ಮೂವತ್ತೆರಡು"
    assert number_to_kannada(50_000) == "ಐವತ್ತು ಸಾವಿರ"
    assert number_to_kannada(2.5) == "ಎರಡೂವರೆ"
    assert format_kannada_confirmation(
        "land_area", {"land_area": 2.5, "land_unit": "acres"}
    ) == "ನಿಮ್ಮ ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎರಡೂವರೆ ಎಕರೆ. ಇದು ಸರಿಯೇ?"
    assert "ಸೊನ್ನೆ ಸೊನ್ನೆ ಏಳು ಸ್ಲ್ಯಾಶ್ ಸೊನ್ನೆ ಎರಡು" in format_kannada_confirmation(
        "survey_number", {"survey_number": "007/02"}
    )


def test_indic_tts_synthesizes_local_wav_once_and_reuses_question_cache(tmp_path):
    model_dir = tmp_path / "kn"
    create_fake_model_files(model_dir)
    synthesizer = SimpleNamespace(
        output_sample_rate=22_050,
        tts=Mock(return_value=np.zeros(2_205, dtype=np.float32)),
    )
    factory = Mock(return_value=synthesizer)
    service = KannadaTTSService(
        model_dir=model_dir,
        cache_dir=tmp_path / "cache",
        synthesizer_factory=factory,
    )

    first = service.synthesize_question("land_area", "ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎಷ್ಟು?")
    second = service.synthesize_question("land_area", "ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎಷ್ಟು?")

    assert first.backend == "indic-tts" and not first.cached
    assert second.path == first.path and second.cached
    assert first.path.is_file() and first.path.stat().st_size > 44
    factory.assert_called_once()
    synthesizer.tts.assert_called_once_with("ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎಷ್ಟು?", speaker_name="female")


def test_dynamic_readback_wav_is_temporary_and_not_cached(tmp_path):
    model_dir = tmp_path / "kn"
    create_fake_model_files(model_dir)
    synthesizer = SimpleNamespace(
        output_sample_rate=22_050,
        tts=Mock(return_value=np.zeros(2_205, dtype=np.float32)),
    )
    service = KannadaTTSService(
        model_dir=model_dir,
        cache_dir=tmp_path / "cache",
        synthesizer_factory=Mock(return_value=synthesizer),
    )

    artifact = service.synthesize("ಅರ್ಜಿದಾರರ ಹೆಸರು Ramesh. ಇದು ಸರಿಯೇ?")

    assert artifact.ephemeral and artifact.path.is_file()
    assert tmp_path / "cache" not in artifact.path.parents
    assert not list((tmp_path / "cache").glob("*.wav"))
    artifact.path.unlink()


def test_prerecorded_question_is_used_when_indic_tts_is_not_provisioned(tmp_path):
    question_dir = tmp_path / "questions"
    question_dir.mkdir()
    prerecorded = question_dir / "age.wav"
    write_silent_wav(prerecorded)
    service = KannadaTTSService(
        model_dir=tmp_path / "missing-model",
        cache_dir=tmp_path / "cache",
        prerecorded_question_dir=question_dir,
    )

    artifact = service.synthesize_question("age", "ನಿಮ್ಮ ವಯಸ್ಸು ಎಷ್ಟು ವರ್ಷ?")

    assert artifact == SpeechArtifact(prerecorded, "prerecorded", 0.0, True)


def test_missing_model_has_actionable_local_error(tmp_path):
    service = KannadaTTSService(model_dir=tmp_path / "missing-model", cache_dir=tmp_path / "cache")
    with pytest.raises(TTSUnavailableError, match="checkpoints are missing"):
        service.synthesize("ಇದು ಸರಿಯೇ?")


def test_espeak_ng_is_explicit_local_backend_and_cached(tmp_path, monkeypatch):
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        write_silent_wav(Path(args[args.index("-w") + 1]))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(subprocess, "run", run)
    service = KannadaTTSService(backend="espeak-ng", cache_dir=tmp_path / "cache")

    generated = service.synthesize_question("land_area", "ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎಷ್ಟು?")
    cached = service.synthesize_question("land_area", "ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎಷ್ಟು?")

    assert generated.backend == "espeak-ng" and not generated.cached
    assert not generated.ephemeral
    assert cached.cached and cached.path == generated.path
    assert calls[0][0][0:3] == ["espeak-ng", "-v", "kn"]
    assert "--stdin" in calls[0][0]
    assert calls[0][1]["input"] == "ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎಷ್ಟು?"
    assert len(calls) == 1


def test_espeak_failure_is_reported_without_cloud_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        Mock(return_value=subprocess.CompletedProcess([], 1, "", "voice unavailable")),
    )
    service = KannadaTTSService(backend="espeak-ng", cache_dir=tmp_path / "cache")
    with pytest.raises(TTSUnavailableError, match="Verify that this installed build lists"):
        service.synthesize("ಇದು ಸರಿಯೇ?")


def test_playback_uses_local_device_and_reports_audio_errors(monkeypatch, tmp_path):
    audio = np.zeros(100, dtype=np.float32)
    read = Mock(return_value=(audio, 22_050))
    play = Mock()
    wait = Mock()
    monkeypatch.setitem(sys.modules, "soundfile", SimpleNamespace(read=read))
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(play=play, wait=wait))

    play_wav(tmp_path / "prompt.wav")

    read.assert_called_once_with(str(tmp_path / "prompt.wav"), dtype="float32", always_2d=False)
    play.assert_called_once_with(audio, 22_050)
    wait.assert_called_once()

    monkeypatch.setitem(sys.modules, "soundfile", SimpleNamespace(read=Mock(side_effect=OSError("bad WAV"))))
    with pytest.raises(AudioPlaybackError, match="Could not play local WAV"):
        play_wav(tmp_path / "broken.wav")
