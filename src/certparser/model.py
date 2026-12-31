"""Run the extraction model.

Two interchangeable backends:

- "gguf": llama.cpp through llama-cpp-python. Runs anywhere (CPU, Metal, CUDA).
- "mlx": Apple silicon only, fastest on a Mac.

Both take the reader's text and return the model's JSON as a dict.
"""
from __future__ import annotations

import json
from pathlib import Path

from .prompt import messages

MAX_NEW_TOKENS = 1200


class Extractor:
    def __init__(self, model_path: str | Path, backend: str | None = None):
        model_path = Path(model_path)
        self.backend = backend or ("gguf" if model_path.suffix == ".gguf" else "mlx")
        if self.backend == "gguf":
            from llama_cpp import Llama

            self._llm = Llama(model_path=str(model_path), n_ctx=4096, n_gpu_layers=-1, verbose=False)
        elif self.backend == "mlx":
            from mlx_lm import load

            self._model, self._tok = load(str(model_path))
        else:
            raise ValueError(f"unknown backend {self.backend!r}")

    def generate(self, text: str) -> str:
        msgs = messages(text)
        if self.backend == "gguf":
            # No JSON grammar: the fine-tuned model emits valid JSON on its own, and
            # grammar-constrained sampling costs about 40% more time.
            out = self._llm.create_chat_completion(msgs, temperature=0, max_tokens=MAX_NEW_TOKENS)
            return out["choices"][0]["message"]["content"]
        from mlx_lm import generate

        prompt = self._tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
        return generate(self._model, self._tok, prompt=prompt, max_tokens=MAX_NEW_TOKENS, verbose=False)

    def extract(self, text: str) -> dict:
        raw = self.generate(text)
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            # Output cut off by the token limit: keep the complete leading fields.
            obj = _salvage(raw)
        return obj if isinstance(obj, dict) else {}


def _salvage(raw: str) -> dict:
    for end in range(len(raw), 0, -1):
        if raw[end - 1] in '"]}':
            try:
                return json.loads(raw[:end].rstrip(", ") + "}")
            except json.JSONDecodeError:
                continue
    return {}
