import os
import socket
from pathlib import Path

import pytest

from ai_engine.asr import SpeechRecognizer
from ai_engine.asr.model_store import cache_directory
from ai_engine.translation import Translator


@pytest.fixture(scope="module")
def disconnect_hub():
    def unexpected_connection(*args, **kwargs):
        raise AssertionError("Offline recognition attempted to open a network connection.")

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HF_HUB_OFFLINE", "1")
        patch.setenv("HF_HUB_CACHE", str(cache_directory()))
        patch.setattr(socket.socket, "connect", unexpected_connection)
        patch.setattr(socket.socket, "connect_ex", unexpected_connection)
        yield


@pytest.fixture(scope="module")
def real_kannada_transcript(disconnect_hub):
    fixture = os.getenv("JANAVANI_ASR_TEST_WAV")
    if not fixture:
        pytest.skip("Set JANAVANI_ASR_TEST_WAV to a locally recorded fictional Kannada WAV.")
    return SpeechRecognizer().transcribe(Path(fixture))


def test_real_indicconformer_decodes_kannada_offline(real_kannada_transcript):
    assert any("\u0c80" <= char <= "\u0cff" and char.isalpha() for char in real_kannada_transcript)


@pytest.mark.skipif(
    os.getenv("JANAVANI_RUN_VOICE_TRANSLATION") != "1",
    reason="Set JANAVANI_RUN_VOICE_TRANSLATION=1 after provisioning reviewed ASR and translation models.",
)
def test_real_indicconformer_to_indictrans2_offline(real_kannada_transcript):
    english = Translator().translate(real_kannada_transcript)
    assert any("a" <= char <= "z" for char in english.lower())
