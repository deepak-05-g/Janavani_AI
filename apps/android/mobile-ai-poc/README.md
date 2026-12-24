# Android ONNX TTS sample

This is an isolated source PoC, not part of the production form app. It exercises one local Kannada MMS VITS graph through ONNX Runtime's Java API and Android `AudioTrack`. It does not record speech, run ASR/translation, save form data, or access the network.

## Prepare local assets

In the Ubuntu WSL Python environment, export and benchmark the pinned local model as described in [MOBILE_AI_FEASIBILITY.md](../../../docs/MOBILE_AI_FEASIBILITY.md):

```bash
python -m ai_engine.tts.export_onnx \
  --output "$HOME/.cache/janavani-ai/mobile-poc/mms-vits-poc.onnx"
python -m ai_engine.tts.benchmark_onnx \
  --model "$HOME/.cache/janavani-ai/mobile-poc/mms-vits-poc.onnx" \
  --repeats 5
```

The exporter writes `vocab.json` in the same folder. Both files inherit the MMS model's CC-BY-NC 4.0 restriction. Do not redistribute the model or the app containing it for commercial use without resolving the license.

Copy the graph and vocabulary into a local Windows assets directory outside the repository. Set `JANAVANI_MOBILE_TTS_ASSETS` to that directory before Gradle sync/build; the directory must contain exactly named `mms-vits.onnx` and `vocab.json` files. For example:

```powershell
$assets = Join-Path $env:LOCALAPPDATA "JanavaniAI\mobile-ai-poc\assets"
New-Item -ItemType Directory -Force $assets | Out-Null
$wslHome = (wsl.exe -d Ubuntu -- bash -lc 'printf %s "$HOME"').Trim()
$wslAssets = "\\wsl.localhost\Ubuntu$($wslHome.Replace('/', '\'))\.cache\janavani-ai\mobile-poc"
Copy-Item (Join-Path $wslAssets "mms-vits-poc.onnx") (Join-Path $assets "mms-vits.onnx")
Copy-Item (Join-Path $wslAssets "vocab.json") (Join-Path $assets "vocab.json")
$env:JANAVANI_MOBILE_TTS_ASSETS = $assets
```

Open `mobile-ai-poc` in Android Studio with an Android SDK installed, ensuring Android Studio inherits `JANAVANI_MOBILE_TTS_ASSETS`. The sample pins Android Gradle Plugin 8.9.2, compile SDK 35, minimum SDK 26, and `com.microsoft.onnxruntime:onnxruntime-android:1.22.0`. It filters to `arm64-v8a`. Use Android Studio's compatible embedded JDK; the checked command-line Java is 24 and was not tested with this plugin. No Gradle wrapper is included.

## Current validation status

- Python ONNX export and desktop CPU inference are reproducible; see the benchmark results in the feasibility report.
- The sample's 69-token Kannada string was confirmed to match the pinned Hugging Face tokenizer's character IDs.
- This Android project has **not** been built or run. No Android SDK, Gradle, ADB, emulator, or handset was available during the feasibility work. Do not claim Android support or offline phone inference until tested on an ARM64 device with network disabled.
