from pathlib import Path

import requests

from src.core import CFG, read
from src.validation.claims import SCHEMA
from src.validation.explanation import output_schema
from src.validation.tradeoff import SCHEMA as TRADEOFF_SCHEMA


class Ollama:
    def __init__(self, name, schema=True, max_tokens=128):
        self.max_tokens = max_tokens
        self.name = name
        self.tradeoff = name == CFG["teacher"]
        self.schema = schema
        self.url = "http://127.0.0.1:11434/api/"
        response = requests.get(self.url + "tags", timeout=10)
        response.raise_for_status()
        models = {m["name"]: m["digest"] for m in response.json()["models"]}
        if name not in models:
            raise ValueError(f"Install {name} in Ollama first")
        self.identity = dict(model=name, digest=models[name], schema=schema)

    def __call__(self, text):
        args = dict(
            model=self.name,
            messages=[dict(role="user", content=text)],
            think=False,
            stream=False,
            keep_alive="2m",
            options=dict(
                temperature=0,
                seed=CFG["seed"],
                num_ctx=4096,
                num_predict=self.max_tokens,
            ),
        )
        if self.schema:
            if text.startswith("Explain this verified FPL choice."):
                args["format"] = TRADEOFF_SCHEMA
            elif text.startswith("Explain a verified"):
                args["format"] = output_schema(SCHEMA)
            else:
                args["format"] = SCHEMA
        res = requests.post(self.url + "chat", json=args, timeout=(10, 240))
        res.raise_for_status()
        data = res.json()
        return data["message"]["content"], {
            k: data.get(k)
            for k in ("eval_count", "eval_duration", "prompt_eval_count", "done_reason")
        }

    def close(self):
        requests.post(
            self.url + "generate", json=dict(model=self.name, keep_alive=0), timeout=30
        ).raise_for_status()


def checkpoint():
    from huggingface_hub import snapshot_download

    return snapshot_download(
        CFG["student"], revision=CFG["revision"], local_files_only=True
    )


class MLX:
    def __init__(self, adapter=None, *, max_tokens=128):
        import hashlib

        from mlx_lm import load

        source = Path(adapter) / "source.json" if adapter else None
        self.tradeoff = bool(
            source
            and source.is_file()
            and read(source).get("dataset", {}).get("mode") == "tradeoff"
        )
        self.max_tokens = 24 if self.tradeoff else max_tokens
        self.model, self.tokenizer = load(
            checkpoint(), adapter_path=str(adapter) if adapter else None
        )
        self.identity = dict(
            model=CFG["student"],
            revision=CFG["revision"],
            adapter=hashlib.sha256(
                (Path(adapter) / "adapters.safetensors").read_bytes()
            ).hexdigest()
            if adapter
            else None,
        )

    def __call__(self, text):
        from mlx_lm import generate

        p = self.tokenizer.apply_chat_template(
            [dict(role="user", content=text)],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        response = generate(
            self.model,
            self.tokenizer,
            prompt=p,
            max_tokens=self.max_tokens,
            verbose=False,
        )
        return response, dict(eval_count=len(self.tokenizer.encode(response)))

    def close(self):
        pass
