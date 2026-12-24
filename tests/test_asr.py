import json
import math
import sys
import wave
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ai_engine.asr import InvalidAudioError, SpeechRecognitionError, SpeechRecognizer
from ai_engine.asr import __main__ as cli
from ai_engine.asr import model_store, recognizer
from ai_engine.asr.audio import MAX_SECONDS, SAMPLE_RATE, load_wav
from ai_engine.asr.record import record_wav
from ai_engine.translation import ModelUnavailableError

soundfile = pytest.importorskip("soundfile", reason="Install ai_engine/asr/requirements.txt for audio tests.")
np = pytest.importorskip("numpy")
torch = pytest.importorskip("torch")
pytest.importorskip("torchaudio")


def write_test_wav(path, *, rate=16_000, seconds=0.25, amplitude=0.2, stereo=False):
    """Write a synthetic tone for audio plumbing tests."""
    time = np.arange(round(rate * seconds)) / rate
    samples = amplitude * np.sin(2 * math.pi * 400 * time)
    if stereo:
        samples = np.column_stack((samples, np.zeros_like(samples)))
    soundfile.write(path, samples, rate, subtype="PCM_16")
    return path


@pytest.mark.parametrize("sample_rate", [8_000, 16_000, 44_100, 48_000])
def test_loads_stereo_wav_as_mono_16khz(tmp_path, sample_rate):
    path = write_test_wav(tmp_path / "stereo.wav", rate=sample_rate, stereo=True)
    waveform = load_wav(path)
    assert waveform.shape == (1, SAMPLE_RATE // 4)
    assert waveform.dtype == torch.float32 and waveform.is_contiguous()
    assert waveform.abs().max().item() == pytest.approx(0.1, abs=0.005)


def test_loads_48khz_float_wav(tmp_path):
    path = tmp_path / "float.WAV"
    soundfile.write(path, np.array([0.1, -0.1, 0.2, -0.2] * 240), 48_000, subtype="FLOAT")
    assert load_wav(path).shape == (1, 320)


@pytest.mark.parametrize("kind", ["clipped", "noise"])
def test_rejects_bad_recording(tmp_path, kind):
    samples = np.random.default_rng(7).normal(0, 0.1, SAMPLE_RATE)
    if kind == "clipped":
        samples = np.sign(samples)
    path = tmp_path / "bad.wav"
    soundfile.write(path, samples, SAMPLE_RATE)
    with pytest.raises(InvalidAudioError, match=kind):
        load_wav(path)


def test_missing_file_and_unsupported_extension(tmp_path):
    with pytest.raises(InvalidAudioError, match="does not exist"):
        load_wav(tmp_path / "missing.wav")
    path = tmp_path / "unsupported.mp3"
    path.touch()
    with pytest.raises(InvalidAudioError, match="Unsupported audio format"):
        load_wav(path)


def test_rejects_renamed_flac_and_corrupt_wav(tmp_path):
    path = tmp_path / "renamed.wav"
    soundfile.write(path, np.zeros(256), SAMPLE_RATE, format="FLAC")
    with pytest.raises(InvalidAudioError, match="Unsupported audio encoding"):
        load_wav(path)
    path.write_bytes(b"invalid WAV")
    with pytest.raises(InvalidAudioError, match="Could not read the WAV"):
        load_wav(path)


@pytest.mark.parametrize("amplitude", [0, 0.0001])
def test_rejects_silent_audio(tmp_path, amplitude):
    path = write_test_wav(tmp_path / "silence.wav", amplitude=amplitude)
    with pytest.raises(InvalidAudioError, match="silent or too quiet"):
        load_wav(path)


def test_rejects_long_recording_before_model_load(tmp_path, monkeypatch):
    path = write_test_wav(tmp_path / "long.wav", seconds=MAX_SECONDS + 0.01)
    model = Mock()
    monkeypatch.setattr(recognizer, "load_local_model", model)
    with pytest.raises(InvalidAudioError, match="exceeds 30 seconds"):
        SpeechRecognizer().transcribe(path)
    model.assert_not_called()


def test_rejects_empty_and_multichannel_wav(tmp_path):
    path = tmp_path / "audio.wav"
    soundfile.write(path, np.zeros(0), SAMPLE_RATE)
    with pytest.raises(InvalidAudioError, match="no audio samples"):
        load_wav(path)
    soundfile.write(path, np.zeros((32, 3)), SAMPLE_RATE)
    with pytest.raises(InvalidAudioError, match="mono or stereo"):
        load_wav(path)


@pytest.fixture
def fake_cache(tmp_path):
    """Use placeholder model files to exercise checks without running model code."""
    repo = tmp_path / ("models--" + model_store.MODEL_ID.replace("/", "--"))
    snapshot = repo / "snapshots" / model_store.MODEL_REVISION
    for filename in (*model_store.REVIEWED_FILES, *model_store.CTC_ASSETS):
        file = snapshot / filename
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"test placeholder")
    config = snapshot / "config.json"
    config.write_text(json.dumps({"auto_map": {"AutoModel": "model_onnx.IndicConformer"}}))
    return tmp_path, snapshot, repo


def test_missing_model_snapshot_reports_setup(tmp_path):
    with pytest.raises(SpeechRecognitionError, match="Missing IndicConformer snapshot"):
        model_store.verify_review(tmp_path)


def test_only_allows_reviewed_code_config_and_torchscript(fake_cache):
    cache, snapshot, _ = fake_cache
    with pytest.raises(SpeechRecognitionError, match="code review record"):
        model_store.verify_review(cache)
    record = model_store.record_review(cache)
    assert json.loads(record.read_text())["revision"] == model_store.MODEL_REVISION
    model_store.verify_review(cache)

    (snapshot / "assets/preprocessor.ts").write_bytes(b"changed test placeholder")
    with pytest.raises(SpeechRecognitionError, match="TorchScript differs"):
        model_store.verify_review(cache)


def test_checks_remote_class_references(fake_cache):
    cache, snapshot, _ = fake_cache
    (snapshot / "config.json").write_text(json.dumps({
        "auto_map": {"AutoModel": "other/repo--model_onnx.IndicConformer"},
    }))
    with pytest.raises(SpeechRecognitionError, match="outside the reviewed snapshot"):
        model_store.record_review(cache)


def test_rejects_main_ref_pointing_to_another_revision(fake_cache):
    cache, _, repo = fake_cache
    model_store.record_review(cache)
    (repo / "refs/main").write_text("a" * 40)
    with pytest.raises(SpeechRecognitionError, match="another revision"):
        model_store.verify_review(cache)


def test_model_loader_uses_pin_and_local_cache(monkeypatch, fake_cache):
    cache, _, _ = fake_cache
    monkeypatch.setenv("HF_HUB_CACHE", str(cache))
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    model_store.record_review(cache)
    fake_auto_model = Mock()
    module = SimpleNamespace(constants=SimpleNamespace(HF_HUB_OFFLINE=True, HF_HUB_CACHE=str(cache)))
    monkeypatch.setitem(sys.modules, "huggingface_hub", module)
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(AutoModel=fake_auto_model))
    assert recognizer.load_local_model() is fake_auto_model.from_pretrained.return_value
    fake_auto_model.from_pretrained.assert_called_once_with(
        model_store.MODEL_ID,
        revision=model_store.MODEL_REVISION,
        code_revision=model_store.MODEL_REVISION,
        cache_dir=str(cache.resolve()),
        local_files_only=True,
        token=False,
        trust_remote_code=True,
    )


@pytest.mark.parametrize("model_value", [" ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ\n", ["ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ"]])
def test_recognizer_calls_kannada_ctc_and_preserves_unicode(tmp_path, monkeypatch, model_value):
    path = write_test_wav(tmp_path / "synthetic.wav", rate=44_100)
    model = Mock(return_value=model_value)
    loader = Mock(return_value=model)
    monkeypatch.setattr(recognizer, "load_local_model", loader)
    instance = SpeechRecognizer()
    assert instance.transcribe(path) == "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ"
    assert instance.transcribe(path) == "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ"
    loader.assert_called_once()
    for call in model.call_args_list:
        waveform, language, decoder = call.args
        assert waveform.shape == (1, SAMPLE_RATE // 4)
        assert (language, decoder) == ("kn", "ctc")


@pytest.mark.parametrize(("value", "message"), [(" ", "empty transcript"), ({}, "transcript format")])
def test_recognizer_handles_unusable_model_result(tmp_path, monkeypatch, value, message):
    path = write_test_wav(tmp_path / "synthetic.wav")
    monkeypatch.setattr(recognizer, "load_local_model", Mock(return_value=Mock(return_value=value)))
    with pytest.raises(SpeechRecognitionError, match=message):
        SpeechRecognizer().transcribe(path)


def test_cli_passes_original_kannada_to_existing_translator(capsys, monkeypatch):
    asr = Mock()
    asr.transcribe.return_value = "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ"
    translator = Mock()
    translator.translate.return_value = "stub English output"
    monkeypatch.setattr(cli, "SpeechRecognizer", Mock(return_value=asr))
    monkeypatch.setattr(cli, "Translator", Mock(return_value=translator))
    assert cli.main(["transcribe", "fixture.wav", "--translation-model-dir", "test-checkpoint"]) == 0
    translator.translate.assert_called_once_with("ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ")
    output = capsys.readouterr()
    assert "Original Kannada transcription: ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ" in output.out
    assert "English translation: stub English output" in output.out
    assert "Transcription latency:" in output.out and "Translation latency:" in output.out
    assert not output.err


def test_cli_preserves_transcript_when_translation_is_unavailable(capsys, monkeypatch):
    asr = Mock()
    asr.transcribe.return_value = "ಎರಡು ಎಕರೆ"
    translator = Mock(side_effect=ModelUnavailableError("missing translation checkpoint"))
    monkeypatch.setattr(cli, "SpeechRecognizer", Mock(return_value=asr))
    monkeypatch.setattr(cli, "Translator", translator)
    assert cli.main(["transcribe", "fixture.wav", "--asr-only"]) == 0
    translator.assert_not_called()
    capsys.readouterr()
    assert cli.main(["transcribe", "fixture.wav"]) == 1
    output = capsys.readouterr()
    assert "ಎರಡು ಎಕರೆ" in output.out
    assert "English translation: unavailable" in output.out
    assert "Translation latency (failed attempt):" in output.out
    assert "missing translation checkpoint" in output.err


def test_microphone_recording_saves_local_pcm_wav(tmp_path, monkeypatch):
    path = tmp_path / "microphone.wav"
    fake_stream = Mock()
    fake_stream.read.return_value = (b"\x01\x01" * 4_800, False)
    fake_portaudio = Mock()
    fake_portaudio.query_devices.return_value = {"default_samplerate": 48_000}
    fake_portaudio.RawInputStream.return_value = nullcontext(fake_stream)
    fake_portaudio.PortAudioError = RuntimeError
    monkeypatch.setitem(sys.modules, "sounddevice", fake_portaudio)
    record_wav(path, 0.1)
    fake_stream.read.assert_called_once_with(4_800)
    with wave.open(str(path)) as saved:
        assert (saved.getnchannels(), saved.getsampwidth(), saved.getframerate()) == (1, 2, 48_000)
        assert saved.getnframes() == 4_800
    with pytest.raises(SpeechRecognitionError, match="already exists"):
        record_wav(path, 0.1)
    fake_stream.read.assert_called_once()
