# Offline mobile AI feasibility

## Executive conclusion

The current evidence does **not** establish that the complete Kannada pipeline can run offline on a 2 GB Android phone. A pinned Kannada VITS TTS checkpoint was exported and exercised with desktop ONNX Runtime, and a small Android Java/ONNX Runtime sample was added. The sample has not been built or run on Android. Translation and ASR checkpoints are not provisioned locally, so their conversion, memory, and latency are still unmeasured.

The recommended first Android runtime is ONNX Runtime Android, CPU-only, for a staged TTS experiment. It has a published Java/Kotlin AAR with ARM64 native libraries, and there is now a repeatable ONNX export. This is a runtime/model compatibility candidate, not an Android compatibility claim. Keep the existing desktop AI pipeline unchanged while testing phone exports independently.

**Android integration readiness: none.** The desktop MMS-TTS ONNX artifact is the only inference candidate verified end-to-end, and only on desktop CPU. The Android source sample is not build- or device-verified.

## Models, licenses, and local availability

| Pipeline stage | Candidate and verified source facts | Local evidence and mobile status |
| --- | --- | --- |
| Speech recognition | The current desktop module targets AI4Bharat IndicConformer multilingual (600M) and reports roughly 2.56 GB of repository assets. Its Kannada-only alternative is a 120M-parameter CTC/RNNT model with a published 523,192,320-byte `.nemo` file. The model card requires AI4Bharat NeMo and 16 kHz mono audio. [Current multilingual module](../ai_engine/asr/README.md) · [Kannada model card](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large) · [File listing](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large/tree/main) | Neither checkpoint is available in the local cache. No ASR inference, export, Android runtime, or device measurements were made. The `.nemo` file is a smaller desktop candidate, not a verified Android artifact. |
| Kannada-to-English translation | AI4Bharat's distilled Indic-to-English IndicTrans2 is described as 200M parameters and the project model card says checkpoint artifacts are MIT-licensed. Kannada uses `kan_Knda`; English uses `eng_Latn`. The gated checkpoint is missing locally. The upstream project publishes Fairseq and CTranslate2 variants. [Model card](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M) · [Upstream model and CT2 instructions](https://github.com/AI4Bharat/IndicTrans2) | The existing benchmark exits visibly because the pinned local weights and required files are absent. No local file size, translation latency, peak memory, or INT8 result is available. The upstream `indic-en-dist.tar.gz` archive is 2,597,411,635 bytes (~2.42 GiB); it was not downloaded for this study. |
| Kannada text-to-speech | `facebook/mms-tts-kan` is a 36.3M-parameter VITS model, 16 kHz, licensed CC-BY-NC 4.0. Commercial redistribution/use is not permitted by that license. [Model card and license](https://huggingface.co/facebook/mms-tts-kan) | The project has the exact pinned revision `30e3c5d533e8c559c10bf0d25637fea51b95bd7c` locally. The Safetensors checkpoint is 145,255,928 bytes (138.5 MiB). A dynamic-axis ONNX export is 114,470,344 bytes (109.1 MiB) and passed desktop ONNX checker plus CPU inference for 9-, 69-, and 107-token input. No Android execution or Kannada-speaker quality review was performed. |
| Optional alternate TTS | AI4Bharat Indic-TTS lists Kannada FastPitch/HiFi-GAN checkpoints and MIT source code, but the checkpoint archive does not declare its own license on the release page. Its dependencies conflict with the current Python 3.11 environment. [Repository](https://github.com/AI4Bharat/Indic-TTS) · [Checkpoint release](https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release) | Not used in this Android PoC. Retain the separate environment and checkpoint-license blockers documented in [PROGRESS.md](PROGRESS.md). |

Model-size figures in this table distinguish locally measured files from publisher-listed files. Parameter counts and remote artifact sizes are not device-memory measurements.

## Inference runtime evaluation

| Runtime | Published mobile support | Fit for this project |
| --- | --- | --- |
| **ONNX Runtime Android** | Official Android Java/Kotlin package (`onnxruntime-android`) provides a full operator package with CPU as the default. Android can also use XNNPACK or NNAPI, subject to model/operator and device support. The 1.22.0 Maven AAR inspected for this study contains native libraries for `arm64-v8a`, `armeabi-v7a`, `x86`, and `x86_64`, including `libonnxruntime.so` and `libonnxruntime4j_jni.so`. [Mobile deployment guide](https://onnxruntime.ai/docs/tutorials/mobile/) · [Android install instructions](https://onnxruntime.ai/docs/install/#install-on-android) | **Recommended first.** The current TTS candidate is already ONNX and the Java API avoids app-authored JNI for ordinary inference. Start with CPU; test XNNPACK/NNAPI later on the target handset. Inspection of the AAR proves packaged ABI presence only, not that this model loads or runs on Android. |
| **CTranslate2** | Published Python wheels cover Linux x86-64/AArch64, macOS, and Windows x86-64. INT8 CPU compute is supported on AArch64. Android is not a published Python-wheel target in its installation matrix. [Installation](https://opennmt.net/CTranslate2/installation.html) · [Quantization support](https://opennmt.net/CTranslate2/quantization.html) | Strong desktop option for the official IndicTrans2 CT2 checkpoints. AArch64 Linux support does not establish Android support. An Android port would require building/packaging the native C++ runtime for Android/NDK and a JNI integration; neither was built or tested here. |
| **ExecuTorch** | Official PyTorch runtime targets Android and documents XNNPACK, Vulkan, and Qualcomm backends. Models must pass `torch.export` and be lowered to ExecuTorch's `.pte` format. [Getting started](https://docs.pytorch.org/executorch/stable/getting-started.html) | A reasonable future candidate if ONNX cannot meet device performance. No VITS or IndicTrans2 export/lowering was attempted; custom model operators, dynamic sequence sizes, autoregressive decoder support, and 2 GB memory use remain unverified. |
| **LiteRT** | Google documents Android `CompiledModel` and `Interpreter` APIs, with CPU and accelerator paths. Models must be in a compatible LiteRT/TFLite format. [Android guide](https://developers.google.com/edge/litert/android) | No supported conversion path for these exact VITS, IndicConformer, or IndicTrans2 artifacts was verified. Not selected for this PoC. |

The standard ONNX Runtime Android AAR contains its own JNI bridge, so the Java sample does not need a project-owned JNI library. Custom C++ runtimes such as a future CT2 Android build would need Android NDK/ABI work and an app-facing JNI/API layer. These are separate integration tasks.

## Architecture, tokenization, and conversion findings

### IndicTrans2

- The selected 200M checkpoint uses custom IndicTrans Transformers classes and a custom model type, rather than one of CTranslate2's listed Hugging Face model converters. The upstream repository explicitly supplies two CT2-ported model directories in the published Fairseq archive for efficient inference; this is the preferred desktop INT8 starting point.
- The upstream `configuration_indictrans.py` defines an `IndicTransOnnxConfig` based on `OnnxSeq2SeqConfigWithPast`. This is evidence that a custom ONNX export path was considered, **not** evidence that the full checkpoint exports successfully or runs on Android. The gated checkpoint is missing and export has not been attempted.
- An ONNX model alone would not complete translation. The Android side must preserve IndicTransToolkit normalization/entity handling, language tags, SentencePiece/dictionary data, encoder output, autoregressive decoder loop and cache/past-key-value handling, and detokenization. Validate intermediate tensors and decoded outputs against the desktop reference before integration.
- Official CT2 architecture documentation lists only selected Fairseq architectures, including `transformer` and `multilingual_transformer`; it does not list IndicTrans2's custom Transformers model. AI4Bharat's provided CT2 checkpoint is therefore safer than assuming the generic Transformers converter can convert this model.

When an approved Fairseq checkpoint and the matching Fairseq data directory are available, the documented converter interface is:

```bash
# Separate directories permit an FP32/INT8 comparison from the same source checkpoint.
ct2-fairseq-converter \
  --model_path "/local/indic-en-dist/fairseq_model/<checkpoint>.pt" \
  --data_dir /local/indic-en-dist/fairseq_model \
  --output_dir /local/indic-en-dist/ct2-fp32 \
  --quantization float32

ct2-fairseq-converter \
  --model_path "/local/indic-en-dist/fairseq_model/<checkpoint>.pt" \
  --data_dir /local/indic-en-dist/fairseq_model \
  --output_dir /local/indic-en-dist/ct2-int8 \
  --quantization int8_float32
```

These are upstream converter templates, **not commands validated against the IndicTrans2 custom Fairseq architecture in this workspace**. The official archive already includes CT2 ports. Keep the vocabulary files and compare both outputs with the existing pre/post-processing; if conversion rejects the architecture, do not patch around it without reviewing the architecture mapping.

### ASR

IndicConformer inference is not just an ONNX session. The current multilingual path depends on reviewed custom model code, a TorchScript audio preprocessor, 16 kHz mono preparation, language selection, tokenization, and CTC/RNNT decoding. The 120M Kannada `.nemo` alternative depends on AI4Bharat's NeMo fork. Neither end-to-end wrapper is in Android code. A converted encoder without audio features and decoder parity is not a usable recognizer.

### TTS PoC and repeatable commands

The Python exporter wraps the pinned local `VitsModel` with two inputs (`input_ids`, `attention_mask`) and one waveform output. It tests dynamic token lengths through ONNX Runtime CPU and writes a matching `vocab.json` beside the graph. The Android sample tokenizes the Kannada sample by code point and interleaves the VITS pad ID; a direct parity check against the Hugging Face tokenizer passed for the 69-token sample.

Run in the existing Ubuntu WSL ASR environment after provisioning the pinned snapshot:

```bash
python -m ai_engine.tts.export_onnx \
  --output "$HOME/.cache/janavani-ai/mobile-poc/mms-vits-poc.onnx"

python -m ai_engine.tts.benchmark_onnx \
  --model "$HOME/.cache/janavani-ai/mobile-poc/mms-vits-poc.onnx" \
  --repeats 5
```

The export is offline and local-only; it does not download model code or weights. The legacy TorchScript ONNX exporter emits tracing warnings for VITS control flow and shape checks. Three input lengths passed, but those cases do not prove general graph correctness or audio quality.

The sample source and setup notes are in [mobile-ai-poc](../apps/android/mobile-ai-poc/). It pins ONNX Runtime Android 1.22.0, filters to ARM64, copies local assets into app-private storage, runs CPU inference off the UI thread, converts float samples to 16-bit PCM, and plays them with `AudioTrack`. The model graph and vocabulary are supplied externally and must not be committed. The sample is intentionally not wired into the production app or form workflow.

## Desktop measurements

### Environment and method

- Ubuntu 26.04 under WSL 2; Intel Core i5-13500HX (20 logical CPUs); 7.6 GiB RAM visible to WSL.
- Python 3.11.18, PyTorch 2.9.1+cpu, Transformers 4.57.6, ONNX 1.20.1, ONNX Runtime 1.20.1.
- CPU only. Tests used local `facebook/mms-tts-kan` revision `30e3c5d533e8c559c10bf0d25637fea51b95bd7c`. The representative text is the fictional sample `ನಿಮ್ಮ ಜಮೀನು ಎರಡೂವರೆ ಎಕರೆ ಇದು ಸರಿಯೇ`.
- RSS is the Python process peak resident set size, not Android PSS and not a prediction for a phone. ONNX latency results below use five calls per input; report median and individual values. Text/output lengths differ slightly between runs because the VITS duration predictor is stochastic.

### Results

| Path | Artifact | Load / export | Warm CPU synthesis | Peak process RSS | Result |
| --- | ---: | ---: | --- | ---: | --- |
| PyTorch desktop, `VitsModel` | `model.safetensors`: 145,255,928 B (138.5 MiB); 36.3M parameters | Model load 5,167.26 ms | Five recorded calls: 1,020.529, 710.921, 679.788, 725.616, 674.739 ms (median 710.921 ms) | 599.72 MiB | Real desktop inference; one read-back text; not an audio-quality review. |
| ONNX export process | `mms-vits-export-final-check.onnx`: 114,470,344 B (109.1 MiB); opset 17 | Export 4,845.697 ms | Three verification calls: 181.637 ms (9 tokens), 725.518 ms (69), 1,080.420 ms (107) | 2,152.50 MiB | Serialized graph is ~21.2% smaller than the source checkpoint; this is conversion/graph pruning, not quantization. Peak includes PyTorch model, export, ONNX graph, and ORT validation in one process; **not inference-only memory**. |
| ONNX-only desktop benchmark | Same 114,470,344 B graph | ORT session load 775.137 ms | 9 tokens: `[91.313, 90.911, 100.081, 88.522, 89.848]` ms (median 90.911); 69: `[573.357, 606.631, 618.447, 600.079, 570.830]` ms (median 600.079); 107: `[786.442, 747.861, 867.942, 849.894, 736.270]` ms (median 786.442) | 633.53 MiB | Fresh process with local tokenizer and ONNX Runtime CPU provider; no Android inference. |
| Separate dynamic INT8 experiment | Prior graph 114,332,842 B → 112,196,155 B | Quantization run | Not measured comparably | Not comparable; peak included quantization and multiple sessions | ~1.9% size reduction; speech quality and inference parity were not evaluated. This is not the graph measured in the rows above. |

The export and inference peak RSS values differ because one process holds the PyTorch source model and exporter state while the other only loads the ONNX graph. Keep those measurements separate. ONNX INT8 did not materially reduce this VITS graph because most bytes are in operators/weights not changed by the tested dynamic MatMul/Gemm quantization.

### Unavailable measurements

The local IndicTrans2 and IndicConformer weights required by the desktop pipeline are missing. The IndicTrans2 benchmark therefore stops at its missing-file check. CTranslate2 and Optimum are not installed in the ML environment. No translation or ASR model-size, peak-memory, latency, quality, CT2 FP32, or CT2 INT8 result is claimed.

## Two-gigabyte Android assessment

The 2 GB handset is a **high-risk target and remains unproven**:

- The published Kannada ASR `.nemo` file (523,192,320 B, about 499 MiB) plus the measured MMS ONNX graph (about 109 MiB) total roughly 608 MiB on disk before translation, vocabulary, the APK/runtime, or temporary model copies. This is only a file-size comparison; the `.nemo` artifact is not a mobile-ready model.
- The current multilingual ASR model's published asset set is much larger. The 200M IndicTrans2 checkpoint is also absent, so its real quantized size and peak working memory cannot be included.
- A 2 GB Android device also needs memory for the OS, application/Java runtime, audio buffers, ONNX Runtime native allocations, tokenizer data, and model activations. Desktop RSS cannot establish Android PSS or safe coexistence.
- Sequential loading/unloading is necessary. The current pipeline already has desktop lifecycle controls, but Java session close/GC does not guarantee timely OS memory reclamation. Measure process PSS after each model transition and test low-memory/background eviction behavior on a physical device.
- App assets plus extracting a model to private storage can duplicate on-disk model bytes. The sample does this for simplicity; production should evaluate memory-mapped/external-file session loading and installation size on device.
- The project's Phase 4 acceptance targets remain 600 MiB installed model assets, 700 MiB peak PSS, and 8 seconds p95 for end-of-speech to audible read-back on a physical 2 GB phone. No target is measured or passed by this desktop POC.

## Recommended implementation and fallback

1. Keep desktop Python ASR, translation, and form logic as the behavioral reference. First obtain reviewed, pinned local ASR and translation checkpoints; run the existing three-stage desktop measurements and compare CT2 FP32/INT8 on the same 50 fictional inputs.
2. Treat ONNX Runtime Android CPU as the first mobile runtime. Build and run the isolated TTS sample on an ARM64 Android handset in airplane mode, verify waveform output and speech with a Kannada reviewer, then measure load time, warm latency, PSS, APK/install size, and battery use. Compare against the exact desktop tokenizer/model output, not merely a successful session.
3. If TTS passes, export ASR and translation only with complete preprocessing, decoding, and language handling. Validate numerical or token parity against desktop; measure each module separately and sequentially on a 2 GB handset. Evaluate XNNPACK, NNAPI, or an alternate runtime only from real device measurements.
4. Prefer the smaller Kannada-specific ASR model only if its license, reviewed dependencies, export path, and recognition accuracy are acceptable. Do not choose a smaller but unverified model solely from parameter count.
5. If any real model is too large or incompatible, retain offline typed entry, prerecorded Kannada questions, and explicit manual confirmation as the safe feature fallback. Do not switch to cloud inference. This preserves manual form completion but is **not** full offline AI inference.

### Android components currently ready for integration

**None.** The source-only Android sample and desktop-exported TTS graph are investigation artifacts. There is no Android SDK/Gradle/ADB/emulator or attached handset in the checked development environment, and neither Gradle build nor Android inference has been run. The TTS candidate may proceed to a device test but must not be represented as Android-ready or as a complete offline pipeline.

## Official references

- [IndicTrans2 model and license table, Fairseq/CT2 archive, and inference guide](https://github.com/AI4Bharat/IndicTrans2)
- [IndicTrans2 Hugging Face interface and custom ONNX configuration](https://github.com/AI4Bharat/IndicTrans2/tree/main/huggingface_interface)
- [CTranslate2 Fairseq conversion](https://opennmt.net/CTranslate2/guides/fairseq.html) · [Transformers architecture support](https://opennmt.net/CTranslate2/guides/transformers.html) · [quantization](https://opennmt.net/CTranslate2/quantization.html)
- [ONNX Runtime mobile development](https://onnxruntime.ai/docs/tutorials/mobile/) · [Android installation](https://onnxruntime.ai/docs/install/#install-on-android) · [NNAPI requirements](https://onnxruntime.ai/docs/execution-providers/NNAPI-ExecutionProvider.html)
- [ExecuTorch Android-capable runtime](https://docs.pytorch.org/executorch/stable/getting-started.html) · [Google LiteRT Android](https://developers.google.com/edge/litert/android)
- [Kannada IndicConformer model card](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large) · [MMS Kannada TTS model card](https://huggingface.co/facebook/mms-tts-kan)
