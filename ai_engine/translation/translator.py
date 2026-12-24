"""One process-local IndicTrans2 model for Kannada form answers."""

import gc
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any

from .errors import InvalidInputError, ModelUnavailableError, TranslationError
from .model_store import resolve_model_dir, verify_local_model

SOURCE_LANGUAGE = "kan_Knda"
TARGET_LANGUAGE = "eng_Latn"
MAX_INPUT_CHARS = 2_000
MAX_INPUT_TOKENS = 256
MAX_OUTPUT_TOKENS = 256
SUPPORTED_DTYPES = ("float32", "bfloat16", "float16", "auto")


def validate_text(text: str) -> str:
    if not isinstance(text, str):
        raise InvalidInputError("Input must be a string containing Kannada text.")
    if len(text) > MAX_INPUT_CHARS:
        raise InvalidInputError(f"Input exceeds {MAX_INPUT_CHARS} characters. Use one short answer.")
    if any(unicodedata.category(char) in {"Cc", "Cs"} and char not in "\t\n\r" for char in text):
        raise InvalidInputError("Input contains unsupported control characters.")
    cleaned = " ".join(text.split())
    if not cleaned:
        raise InvalidInputError("Enter a non-empty Kannada answer.")
    if not any(
        "\u0c80" <= char <= "\u0cff"
        and (unicodedata.category(char).startswith("L") or char.isdecimal())
        for char in cleaned
    ):
        raise InvalidInputError("Input must include Kannada letters or digits.")
    return cleaned


def _select_device(torch: Any, requested: str) -> str:
    if requested == "cpu":
        return "cpu"
    if torch.cuda.is_available():
        return "cuda"
    if requested == "auto":
        return "cpu"
    raise ModelUnavailableError("CUDA is unavailable. Use --device cpu or install a compatible CUDA build.")


def _resolve_torch_dtype(torch: Any, device: str, torch_dtype: str) -> Any:
    if torch_dtype == "float32":
        return torch.float32
    if torch_dtype == "auto":
        return torch.float16 if device == "cuda" else torch.float32
    if torch_dtype == "bfloat16":
        return torch.bfloat16
    if torch_dtype == "float16":
        if device == "cpu":
            raise ModelUnavailableError("float16 translation requires CUDA; use float32 or bfloat16 on CPU.")
        return torch.float16
    raise InvalidInputError(f"Unsupported torch_dtype {torch_dtype!r}. Choose one of {', '.join(SUPPORTED_DTYPES)}.")


@dataclass
class _Runtime:
    model_dir: Path
    device: str
    torch: Any
    processor_factory: Any
    tokenizer: Any
    model: Any
    torch_dtype: str = "float32"
    inference_lock: Any = field(default_factory=Lock)

    def translate(self, answer: str, *, num_beams: int = 5) -> str:
        # A fresh processor keeps its entity restoration queue scoped to this answer.
        # Serialize use of the shared tokenizer and model.
        with self.inference_lock, self.torch.inference_mode():
            processor = self.processor_factory(inference=True)
            prepared = processor.preprocess_batch(
                [answer], src_lang=SOURCE_LANGUAGE, tgt_lang=TARGET_LANGUAGE
            )
            encoded = self.tokenizer(
                prepared,
                truncation=False,
                padding="longest",
                return_tensors="pt",
                return_attention_mask=True,
            )
            input_limit = min(MAX_INPUT_TOKENS, self.model.config.max_source_positions)
            if encoded["input_ids"].shape[-1] > input_limit:
                raise InvalidInputError(
                    f"The encoded answer exceeds {input_limit} tokens. Use a shorter answer."
                )
            generated = self.model.generate(
                **encoded.to(self.device),
                use_cache=True,
                max_length=min(MAX_OUTPUT_TOKENS, self.model.config.max_target_positions),
                num_beams=num_beams,
                num_return_sequences=1,
                return_dict_in_generate=False,
            )
            decoded = self.tokenizer.batch_decode(
                generated.cpu(), skip_special_tokens=True, clean_up_tokenization_spaces=True
            )
            if len(decoded) != 1:
                raise TranslationError("IndicTrans2 returned an unexpected number of translations.")
            result = processor.postprocess_batch(decoded, lang=TARGET_LANGUAGE)[0].strip()
            if not result:
                raise TranslationError("IndicTrans2 returned an empty translation.")
            return result


_load_lock = Lock()
_runtime: _Runtime | None = None


def _load_runtime(model_dir: Path, requested_device: str, torch_dtype: str = "float32") -> _Runtime:
    verify_local_model(model_dir)
    try:
        import torch
        from IndicTransToolkit import IndicProcessor
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    except (ImportError, OSError, RuntimeError) as exc:
        raise ModelUnavailableError(
            "Translation dependencies could not be imported. Use the Python environment in the setup guide."
        ) from exc

    device = _select_device(torch, requested_device)
    dtype = _resolve_torch_dtype(torch, device, torch_dtype)
    # The trusted source is the reviewed, pinned local directory verified above.
    local_options = {"local_files_only": True, "trust_remote_code": True}
    try:
        tokenizer = AutoTokenizer.from_pretrained(str(model_dir), **local_options)
        model = AutoModelForSeq2SeqLM.from_pretrained(
            str(model_dir),
            **local_options,
            use_safetensors=True,
            dtype=dtype,
            attn_implementation="eager",
        )
        model = model.to(device).eval()
    except (ImportError, OSError, RuntimeError, SyntaxError, TypeError, ValueError) as exc:
        raise ModelUnavailableError(
            f"Could not load the reviewed IndicTrans2 checkpoint ({type(exc).__name__}). "
            "Verify the local files and pinned environment."
        ) from exc
    return _Runtime(model_dir, device, torch, IndicProcessor, tokenizer, model, torch_dtype=torch_dtype)


class Translator:
    """Translate a single Kannada answer with a local, lazily loaded model."""

    def __init__(
        self,
        model_dir: str | Path | None = None,
        device: str = "cpu",
        *,
        num_beams: int = 5,
        torch_dtype: str = "float32",
    ):
        if device not in ("cpu", "cuda", "auto"):
            raise InvalidInputError("Device must be cpu, cuda, or auto.")
        if not isinstance(num_beams, int) or isinstance(num_beams, bool) or num_beams < 1:
            raise InvalidInputError("num_beams must be a positive integer.")
        if torch_dtype not in SUPPORTED_DTYPES:
            raise InvalidInputError(f"torch_dtype must be one of {', '.join(SUPPORTED_DTYPES)}.")
        self.model_dir = resolve_model_dir(model_dir)
        self.device = device
        self.num_beams = num_beams
        self.torch_dtype = torch_dtype

    @property
    def is_loaded(self) -> bool:
        """Return whether the matching IndicTrans2 runtime is currently in memory."""
        with _load_lock:
            if _runtime is None:
                return False
            if _runtime.model_dir != self.model_dir:
                return False
            if getattr(_runtime, "torch_dtype", "float32") != self.torch_dtype:
                return False
            if self.device == "auto":
                return _runtime.device in ("cpu", "cuda")
            return _runtime.device == self.device

    def _get_runtime(self) -> _Runtime:
        global _runtime
        with _load_lock:
            if _runtime is None:
                if self.torch_dtype == "float32":
                    _runtime = _load_runtime(self.model_dir, self.device)
                else:
                    _runtime = _load_runtime(self.model_dir, self.device, torch_dtype=self.torch_dtype)
            elif (
                _runtime.model_dir != self.model_dir
                or _runtime.device != _select_device(_runtime.torch, self.device)
                or getattr(_runtime, "torch_dtype", "float32") != self.torch_dtype
            ):
                raise ModelUnavailableError(
                    "A different model directory, device, or precision is already loaded. "
                    "Start a new process or unload the active model to change it."
                )
            return _runtime

    def load(self) -> str:
        """Load the model if needed and return the selected device."""
        return self._get_runtime().device

    def unload(self) -> bool:
        """Release the process-local model and tokenizer from memory; return True if unloaded."""
        global _runtime
        with _load_lock:
            if _runtime is None:
                return False
            torch_mod = _runtime.torch
            was_cuda = _runtime.device == "cuda"
            _runtime = None
        gc.collect()
        if was_cuda and hasattr(torch_mod, "cuda") and hasattr(torch_mod.cuda, "empty_cache"):
            torch_mod.cuda.empty_cache()
        return True

    def translate(self, text: str) -> str:
        answer = validate_text(text)
        runtime = self._get_runtime()
        try:
            if self.num_beams == 5:
                return runtime.translate(answer)
            return runtime.translate(answer, num_beams=self.num_beams)
        except (IndexError, KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
            raise TranslationError(f"IndicTrans2 inference failed ({type(exc).__name__}).") from exc
