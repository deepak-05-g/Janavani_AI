import os
import socket

import pytest

from ai_engine.translation import Translator
from ai_engine.translation.benchmark import DEFAULT_DATASET, load_dataset


@pytest.mark.skipif(
    os.getenv("JANAVANI_RUN_REAL_MODEL") != "1",
    reason="Set JANAVANI_RUN_REAL_MODEL=1 after downloading and reviewing the real checkpoint.",
)
def test_real_model_translates_five_fictional_answers_offline(monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")

    def unexpected_connection(*args, **kwargs):
        raise AssertionError("The offline integration test attempted a network connection.")

    monkeypatch.setattr(socket.socket, "connect", unexpected_connection)
    monkeypatch.setattr(socket.socket, "connect_ex", unexpected_connection)
    instance = Translator(device="cpu")
    for row in load_dataset(DEFAULT_DATASET)[:5]:
        output = instance.translate(row["kannada"])
        assert output.strip() and output != row["kannada"], row["id"]
        assert any("a" <= char <= "z" for char in output.lower()), row["id"]
