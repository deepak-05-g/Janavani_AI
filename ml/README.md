# Model evaluation and export

Desktop reference implementations live under [ai_engine/](../ai_engine/), while [evaluate.py](evaluate.py) runs repeatable checks for Kannada field extraction, all three form round trips, audio noise/silence/clipping guardrails, and provisioned offline MMS-TTS latency/RSS.

Run inside the Ubuntu WSL environment:

```bash
export HF_HUB_OFFLINE=1
~/.cache/janavani-ai/asr-venv/bin/python ml/evaluate.py --include-mms
```

Gated AI4Bharat checkpoints (`ai4bharat/indic-conformer-600m-multilingual` and `ai4bharat/indictrans2-indic-en-dist-200M`) must be reviewed and downloaded manually before measuring real WER, translation accuracy, or CTranslate2 INT8 parity. See [../ai_engine/asr/README.md](../ai_engine/asr/README.md) and [../ai_engine/translation/README.md](../ai_engine/translation/README.md).
