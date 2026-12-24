import json
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ai_engine.translation import InvalidInputError, ModelUnavailableError, TranslationError, Translator
from ai_engine.translation import __main__ as cli
from ai_engine.translation import model_store, translator
from ai_engine.translation.benchmark import DEFAULT_DATASET, load_dataset, run_benchmark


@pytest.fixture(autouse=True)
def isolated_model(monkeypatch):
    monkeypatch.setattr(translator, "_runtime", None)


@pytest.fixture
def fake_model_dir(tmp_path):
    """Build placeholder files for loader tests without executing model code."""
    for filename in model_store.MODEL_CODE:
        (tmp_path / filename).write_text("# Test placeholder\n", encoding="utf-8")
    for filename in model_store.MODEL_CONFIG:
        (tmp_path / filename).write_text("{}", encoding="utf-8")
    for filename in model_store.MODEL_DATA:
        (tmp_path / filename).touch()
    return tmp_path


@pytest.mark.parametrize(
    ("text", "message"),
    [(None, "string"), (42, "string"), (" \n", "non-empty"), ("Hello", "Kannada"),
     ("\x00ಎಕರೆ", "control"), ("ಎ" * 2_001, "characters")],
)
def test_invalid_inputs_do_not_load_model(monkeypatch, text, message):
    loader = Mock(side_effect=AssertionError("Invalid input should stop before loading"))
    monkeypatch.setattr(translator, "_load_runtime", loader)
    with pytest.raises(InvalidInputError, match=message):
        Translator().translate(text)
    loader.assert_not_called()


def test_missing_files_and_unreviewed_code_fail_before_import(tmp_path, fake_model_dir):
    with pytest.raises(ModelUnavailableError, match="Local model files are missing"):
        Translator(tmp_path / "absent").translate("ಎಕರೆ")
    with pytest.raises(ModelUnavailableError, match="review record is required"):
        Translator(fake_model_dir).load()


def test_records_exact_review_and_rejects_changes(fake_model_dir):
    with pytest.raises(ModelUnavailableError, match="reviewed revision"):
        model_store.record_review(fake_model_dir, "main")
    receipt = model_store.record_review(fake_model_dir, model_store.MODEL_REVISION)
    assert json.loads(receipt.read_text())["revision"] == model_store.MODEL_REVISION
    model_store.verify_local_model(fake_model_dir)
    (fake_model_dir / model_store.MODEL_CODE[0]).write_text("# Changed\n", encoding="utf-8")
    with pytest.raises(ModelUnavailableError, match="differs"):
        model_store.verify_local_model(fake_model_dir)


def test_rejects_external_code_references(fake_model_dir):
    (fake_model_dir / "config.json").write_text(json.dumps(
        {"auto_map": {"AutoConfig": "other/repository--configuration_indictrans.IndicTransConfig"}}
    ))
    with pytest.raises(ModelUnavailableError, match="outside"):
        model_store.record_review(fake_model_dir, model_store.MODEL_REVISION)


def test_rejects_unreviewed_python_files(fake_model_dir):
    (fake_model_dir / "extra.py").touch()
    with pytest.raises(ModelUnavailableError, match="unexpected Python files"):
        model_store.record_review(fake_model_dir, model_store.MODEL_REVISION)


@pytest.mark.parametrize(
    ("requested", "available", "expected"),
    [("cpu", True, "cpu"), ("auto", False, "cpu"), ("auto", True, "cuda"), ("cuda", True, "cuda")],
)
def test_selects_device(requested, available, expected):
    torch = SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: available))
    assert translator._select_device(torch, requested) == expected


def test_requested_cuda_without_device_is_a_clear_error():
    torch = SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: False))
    with pytest.raises(ModelUnavailableError, match="CUDA is unavailable"):
        translator._select_device(torch, "cuda")


def test_concurrent_translators_share_one_load(monkeypatch, tmp_path):
    runtime = SimpleNamespace(model_dir=tmp_path.resolve(), device="cpu", torch=object())
    loader = Mock(return_value=runtime)
    monkeypatch.setattr(translator, "_load_runtime", loader)

    def load(_):
        return Translator(tmp_path).load()

    with ThreadPoolExecutor(max_workers=4) as workers:
        assert list(workers.map(load, range(8))) == ["cpu"] * 8
    loader.assert_called_once_with(tmp_path.resolve(), "cpu")
    with pytest.raises(ModelUnavailableError, match="Start a new process"):
        Translator(tmp_path / "another-model").load()


def test_offline_pipeline_loads_only_verified_local_files(monkeypatch, fake_model_dir):
    model_store.record_review(fake_model_dir, model_store.MODEL_REVISION)
    processor = Mock()
    processor.preprocess_batch.return_value = ["stub-preprocessed"]
    processor.postprocess_batch.return_value = [" stub-output "]
    processor_factory = Mock(return_value=processor)
    torch = SimpleNamespace(float32=object(), inference_mode=nullcontext)
    tokenizer = Mock()
    encoded = Mock()
    input_ids = SimpleNamespace(shape=(1, 8))
    encoded.__getitem__ = Mock(return_value=input_ids)
    encoded.to.return_value = {"input_ids": input_ids}
    tokenizer.return_value = encoded
    tokenizer.batch_decode.return_value = ["stub-decoded"]
    model = Mock()
    model.config = SimpleNamespace(max_source_positions=256, max_target_positions=256)
    model.to.return_value.eval.return_value = model
    possible_tokenizer = SimpleNamespace(from_pretrained=Mock(return_value=tokenizer))
    possible_model = SimpleNamespace(from_pretrained=Mock(return_value=model))
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "IndicTransToolkit", SimpleNamespace(IndicProcessor=processor_factory))
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoTokenizer=possible_tokenizer, AutoModelForSeq2SeqLM=possible_model
    ))

    instance = Translator(fake_model_dir)
    assert instance.translate("  ಎರಡು   ಎಕರೆ  ") == "stub-output"
    possible_tokenizer.from_pretrained.assert_called_once_with(
        str(fake_model_dir.resolve()), local_files_only=True, trust_remote_code=True
    )
    possible_model.from_pretrained.assert_called_once_with(
        str(fake_model_dir.resolve()), local_files_only=True, trust_remote_code=True,
        use_safetensors=True, dtype=torch.float32, attn_implementation="eager",
    )
    model.to.assert_called_once_with("cpu")
    processor_factory.assert_called_once_with(inference=True)
    processor.preprocess_batch.assert_called_once_with(["ಎರಡು ಎಕರೆ"], src_lang="kan_Knda", tgt_lang="eng_Latn")
    assert tokenizer.call_args.kwargs["truncation"] is False
    assert tokenizer.call_args.kwargs["return_attention_mask"] is True
    assert model.generate.call_args.kwargs["num_beams"] == 5
    assert model.generate.call_args.kwargs["max_length"] == 256
    processor.postprocess_batch.assert_called_once_with(["stub-decoded"], lang="eng_Latn")

    input_ids.shape = (1, 257)
    with pytest.raises(InvalidInputError, match="256 tokens"):
        instance.translate("ಎಕರೆ")
    assert model.generate.call_count == 1
    model.config.max_source_positions = 210
    input_ids.shape = (1, 211)
    with pytest.raises(InvalidInputError, match="210 tokens"):
        instance.translate("ಎಕರೆ")
    input_ids.shape = (1, 8)
    processor.postprocess_batch.return_value = [" "]
    with pytest.raises(TranslationError, match="empty translation"):
        instance.translate("ಎಕರೆ")


def test_cli_handles_missing_cache_without_stdout(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    exit_code = cli.main(["translate", "--offline", "--model-dir", str(tmp_path), "ಎಕರೆ"])
    output = capsys.readouterr()
    assert exit_code == 1 and output.out == ""
    assert "Local model files are missing" in output.err


def test_cli_keeps_translation_and_metrics_on_separate_streams(monkeypatch, capsys):
    monkeypatch.setattr(cli, "Translator", Mock(return_value=SimpleNamespace(
        translate=lambda text: "stub-output"
    )))
    monkeypatch.setattr(cli, "peak_rss_mib", lambda: 12.25)
    assert cli.main(["translate", "--metrics", "ಎಕರೆ"]) == 0
    output = capsys.readouterr()
    assert output.out.strip() == "stub-output"
    assert json.loads(output.err)["process_peak_rss_mib"] == 12.25


def test_dataset_contains_50_fictional_answers_and_user_examples():
    records = load_dataset(DEFAULT_DATASET)
    assert len(records) == 50
    assert sum(row["form"] == "agricultural_loan" for row in records) >= 10
    assert {row["form"] for row in records} == {"agricultural_loan", "bank", "insurance"}
    assert len({row["field"] for row in records}) >= 5
    assert all(translator.validate_text(row["kannada"]) for row in records)
    assert {row["kannada"] for row in records} >= {
        "ನನ್ನ ಹೆಸರು ರಮೇಶ್", "ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ", "ಎರಡೂವರೆ ಎಕರೆ",
        "ನಾನು ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ", "ನನಗೆ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ ಸಾಲ ಬೇಕು",
    }


def test_benchmark_keeps_failures_and_expected_answers_separate(monkeypatch):
    monkeypatch.setattr("ai_engine.translation.benchmark.peak_rss_mib", lambda: 12.25)
    mock_translator = Mock()
    mock_translator.load.return_value = "cpu"
    mock_translator.translate.side_effect = [TranslationError("stub failure")] * 2 + ["stub-output"] * 49
    report = run_benchmark(mock_translator, DEFAULT_DATASET)
    assert (report["successful"], report["failed"]) == (49, 1)
    assert report["first_inference_error"] == "stub failure"
    assert report["results"][0]["error"] == "stub failure"
    assert report["results"][1]["model_output"] == "stub-output"
    assert report["results"][1]["reference_english"] != "stub-output"
    assert report["warm_latency_p50_ms"] <= report["warm_latency_p95_ms"]
