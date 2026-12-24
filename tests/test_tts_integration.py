import os
import socket

import pytest

pytest.importorskip("pydantic")
pytest.importorskip("indic_transliteration")

from ai_engine.pipeline.tts import KannadaTTSService


@pytest.mark.skipif(
    os.getenv("JANAVANI_RUN_REAL_TTS") != "1",
    reason="Set JANAVANI_RUN_REAL_TTS=1 after reviewing and provisioning the local Kannada TTS model.",
)
def test_real_kannada_tts_runs_without_network(tmp_path, monkeypatch):
    def unexpected_connection(*args, **kwargs):
        raise AssertionError("Local TTS attempted a network connection.")

    monkeypatch.setattr(socket.socket, "connect", unexpected_connection)
    monkeypatch.setattr(socket.socket, "connect_ex", unexpected_connection)
    service = KannadaTTSService(
        model_dir=os.environ.get("JANAVANI_TTS_MODEL_DIR"),
        cache_dir=tmp_path / "cache",
    )

    artifact = service.synthesize("ನಿಮ್ಮ ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎರಡೂವರೆ ಎಕರೆ. ಇದು ಸರಿಯೇ?")

    assert artifact.backend == "indic-tts"
    assert artifact.path.is_file()
    assert artifact.latency_ms >= 0
