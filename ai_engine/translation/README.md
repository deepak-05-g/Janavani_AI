# Kannada-to-English translation

This module runs the distilled IndicTrans2 200M Indic-to-English model on the laptop. It uses Kannada `kan_Knda` for input and English `eng_Latn` for output. The command line and Python wrapper use a checkpoint stored on disk.

## Set up the Python environment

Run these commands from the repository root in Ubuntu WSL 2. Use [uv](https://docs.astral.sh/uv/getting-started/installation/) from your PATH or add the environment setup's local copy with `export PATH="$HOME/.cache/janavani-ai/bin:$PATH"`.

```bash
export UV_PYTHON_INSTALL_DIR="$HOME/.cache/janavani-ai/python"
export UV_CACHE_DIR="$HOME/.cache/janavani-ai/uv-cache"
uv python install 3.11
uv venv --python 3.11 "$HOME/.cache/janavani-ai/translation-venv"
source "$HOME/.cache/janavani-ai/translation-venv/bin/activate"
uv pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.9.1'
uv pip install -r ai_engine/translation/requirements.txt -r ai_engine/translation/requirements-test.txt
```

When setting up a new environment for NVIDIA GPU inference, install the matching CUDA build of PyTorch 2.9.1 in the first install command and use `--device cuda`. Check that `torch.cuda.is_available()` is true inside WSL. `--device auto` selects CUDA if available and CPU otherwise. CPU is the default. The module requests eager attention and FP32 on either device. [PyTorch 2.9.1 builds](https://pytorch.org/get-started/previous-versions/#v291)

## Download and review the exact model revision

1. Sign in on the [AI4Bharat model page](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M) and accept the access terms. Run `hf auth login` yourself inside the activated environment. Use a read-only token permitted to read this gated model and enter it in the interactive prompt. Keep tokens out of commands, source files, and shared output. [Hugging Face authentication](https://huggingface.co/docs/huggingface_hub/en/guides/cli#hf-auth-login)
2. Set a dedicated cache directory for this immutable revision and download the code and configuration for inspection.

   ```bash
   export JANAVANI_MODEL_DIR="$HOME/.cache/janavani-ai/models"
   model_id=ai4bharat/indictrans2-indic-en-dist-200M
   revision=d66a2122ad6d28184f3dc3797b652bd80ae3f65f
   model_dir="$JANAVANI_MODEL_DIR/${model_id##*/}/$revision"

   hf download "$model_id" --revision "$revision" --local-dir "$model_dir" \
     configuration_indictrans.py modeling_indictrans.py tokenization_indictrans.py \
     config.json tokenizer_config.json generation_config.json LICENSE
   ```

3. Open the three downloaded Python files as text and review all three configuration files. Trace the imports and the `auto_map` classes, including module-level code and the initialization, tokenization, and inference paths. Check any code that touches the network, filesystem, or processes. Compare the modeling and configuration code with the publisher's [public reference implementation](https://github.com/AI4Bharat/IndicTrans2/tree/main/huggingface_interface). Complete the review for the actual downloaded files before running the next command. An approved review record stores the revision and SHA-256 hashes so later edits invalidate it.

   ```bash
   python -m ai_engine.translation record-review --model-dir "$model_dir" \
     --revision "$revision" --confirm-reviewed
   ```

4. Download the tokenizer data and Safetensors weights to the same cache. Plan for about 1 GB of storage for the checkpoint. Translation commands reuse these files. [Hugging Face download guide](https://huggingface.co/docs/huggingface_hub/en/guides/download) · [Published checkpoint files](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M/tree/main)

   ```bash
   hf download "$model_id" --revision "$revision" --local-dir "$model_dir" \
     dict.SRC.json dict.TGT.json model.SRC model.TGT model.safetensors
   ```

If `JANAVANI_MODEL_DIR` is unset, the module looks under the repository's ignored `artifacts/models/` directory. Keep the variable set in the session that runs inference, or supply the exact checkpoint path with `--model-dir`. The loader checks the cached code and configuration against the review record before allowing Transformers to execute the custom model classes. Both tokenizer and model loaders use local files only. `--offline` also tells Hugging Face Hub to disable its HTTP requests for this CLI process.

## Translate and measure

```bash
python -m ai_engine.translation translate --offline --metrics 'ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ'
python -m ai_engine.translation benchmark --offline --device cpu
```

The single-answer command prints English to stdout and metrics or errors to stderr. It reports elapsed time including the initial model load. The benchmark runs one first inference, then processes the 50 fictional examples sequentially and reports model load time, first-inference time, warm p50 and p95 latency, and peak process resident memory (RSS). Start a fresh process for each comparison. RSS measures host memory, including the Python process and model, and excludes GPU memory. The benchmark records output and the reference answer separately and reports per-answer failures. A Kannada-English reviewer should judge semantic correctness, especially names, amounts, units, negation, and IDs.

```python
from ai_engine.translation import Translator

translator = Translator(device="cpu")
english = translator.translate("ಎರಡೂವರೆ ಎಕರೆ")
```

The wrapper validates each answer before loading the model. IndicTransToolkit normalizes the source text, tags it with the language pair, and temporarily saves certain entities for restoration. The model tokenizer turns the text into IDs and an attention mask. IndicTrans2 encodes the source and generates English tokens using beam search. The tokenizer decodes them and the toolkit detokenizes the result and restores the tracked entities. The model and tokenizer are loaded once per process. Each request gets its own toolkit processor so an interrupted request cannot leave placeholder state for the next one. The module asks for a shorter answer if the encoded input exceeds 256 tokens or the checkpoint's source limit.

## Tests and corpus

```bash
python -m pytest -q tests
JANAVANI_RUN_REAL_MODEL=1 python -m pytest -q tests/test_translation_integration.py
```

Unit tests use doubles for the model. The opt-in integration test needs the real reviewed cache and blocks Python socket connects while translating the five requested examples. An actual disconnected benchmark can be run after provisioning. The [UTF-8 JSON Lines corpus](data/fictional_form_answers.jsonl) contains 25 fictional agricultural loan answers, 12 banking answers, and 13 insurance answers. Its English text is reference material for evaluation.

Implementation references are the [official IndicTrans2 example and setup](https://github.com/AI4Bharat/IndicTrans2/tree/main/huggingface_interface), the [model card](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M), and the [IndicTransToolkit documentation](https://github.com/VarunGumma/IndicTransToolkit).
