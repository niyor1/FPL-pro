"""Run one local model per process on an identical stratified challenge sample."""

import argparse
import json
from collections import Counter
from random import Random
from time import monotonic

from src.core import CFG, OUT, digest, encode, require, save
from src.eval.challenge import COUNTS, cases, prompt
from src.tracking import experiment

MODELS = {
    "0.8": "Qwen3.5-0.8B-OptiQ-4bit",
    "2": "Qwen3.5-2B-OptiQ-4bit",
    "4": "Qwen3.5-4B-MLX-4bit",
    "7": "Qwen2.5-7B-Instruct-4bit",
    "14": "Qwen2.5-14B-Instruct-4bit",
    "27": CFG["teacher"],
}


def sample(rows, percent):
    require(percent in (10, 100), "Use 10 or 100 percent")
    rng = Random(CFG["seed"])
    subset = []
    for kind, n in COUNTS.items():
        group = [r for r in rows if r["category"] == kind]
        subset.extend(rng.sample(group, n * percent // 100))
    rng.shuffle(subset)
    return subset


def local(size):
    if size == "27":
        from src.inference.models import Ollama

        model = Ollama(MODELS[size], schema=False, max_tokens=16)
        model.identity["max_tokens"] = 16
        return model.identity, model, model.close
    from pathlib import Path

    import mlx.core as mx
    from huggingface_hub import snapshot_download
    from mlx_lm import generate, load

    path = snapshot_download("mlx-community/" + MODELS[size], local_files_only=True)
    model, tokenizer = load(path)

    def ask(text):
        tokens = tokenizer.apply_chat_template(
            [dict(role="user", content=text)],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        response = generate(
            model, tokenizer, prompt=tokens, max_tokens=16, verbose=False
        )
        return response, dict(
            eval_count=len(tokenizer.encode(response, add_special_tokens=False)),
            peak_mib=round(mx.get_peak_memory() / 1024**2, 1),
        )

    return dict(model=MODELS[size], revision=Path(path).name), ask, lambda: None


def run(size, percent):
    rows = sample(cases(), percent)
    identity, ask, close = local(size)
    key = digest([identity, [prompt(r) for r in rows]])
    path = OUT / f"scale-{size}-{key[:12]}.jsonl"
    try:
        with experiment(
            "scale", model=identity, percent=percent, inputs=digest(rows)
        ) as record:
            cached = (
                [json.loads(line) for line in path.read_text().splitlines()]
                if path.exists()
                else []
            )
            results = []
            with path.open("a") as stream:
                for i, r in enumerate(rows):
                    text = prompt(r)
                    if i < len(cached):
                        row = cached[i]
                        require(row["prompt"] == text, "Cached prompt mismatch")
                    else:
                        start = monotonic()
                        output, stats = ask(text)
                        row = dict(
                            prompt=text,
                            output=output,
                            stats=stats,
                            seconds=monotonic() - start,
                        )
                        stream.write(encode(row) + "\n")
                        stream.flush()
                    results.append(row)
            correct = Counter(
                r["category"]
                for r, out in zip(rows, results, strict=True)
                if out["output"].strip() == r["answer"]
            )
            seconds = sum(r["seconds"] for r in results)
            summary = dict(
                model=identity,
                count=len(rows),
                inputs=digest(rows),
                passed=sum(correct.values()),
                correct=correct,
                seconds=round(seconds, 3),
                responses_per_second=round(len(rows) / seconds, 3),
                peak_mlx_mib=max(r["stats"].get("peak_mib", 0) for r in results)
                or None,
            )
            record.update(metrics=summary, cached=len(cached))
            save(OUT / f"scale-{size}-{percent}.json", summary)
            print(size, summary, flush=True)
    finally:
        close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", choices=sorted(MODELS))
    parser.add_argument("--percent", type=int, choices=[10, 100], default=10)
    args = parser.parse_args()
    run(args.size, args.percent)
