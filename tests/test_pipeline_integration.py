import os
import socket
from pathlib import Path

import pytest

pytest.importorskip("pydantic", reason="Install ai_engine/forms/requirements.txt for pipeline tests.")
pytest.importorskip("indic_transliteration")
pytest.importorskip("soundfile")

from ai_engine.asr.model_store import cache_directory
from ai_engine.pipeline import JanavaniPipeline


@pytest.mark.skipif(
    os.getenv("JANAVANI_RUN_REAL_PIPELINE") != "1",
    reason="Set JANAVANI_RUN_REAL_PIPELINE=1 after provisioning reviewed ASR and translation checkpoints.",
)
def test_real_end_to_end_pipeline_offline(monkeypatch):
    wav_fixture = os.getenv("JANAVANI_ASR_TEST_WAV")
    if not wav_fixture:
        pytest.skip("Set JANAVANI_ASR_TEST_WAV to a local consented fictional Kannada WAV.")

    def unexpected_connection(*args, **kwargs):
        raise AssertionError("Offline end-to-end pipeline attempted a network connection.")

    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("HF_HUB_CACHE", str(cache_directory()))
    monkeypatch.setattr(socket.socket, "connect", unexpected_connection)
    monkeypatch.setattr(socket.socket, "connect_ex", unexpected_connection)

    expected_field = os.getenv("JANAVANI_PIPELINE_TEST_FIELD", "land_area")
    with JanavaniPipeline(memory_mode="balanced") as pipeline:
        response = pipeline.process(expected_field, audio_path=Path(wav_fixture))

    assert response.success is True, response.error
    assert response.inference_mode == "real"
    assert response.transcription
    assert response.translation
    assert response.confirmation_request is not None
