import requests


def ask(model, prompt, think=False, seed=0, num_predict=600):
    r = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": model,
            "stream": False,
            "think": think,
            "keep_alive": "30m",
            "messages": [{"role": "user", "content": prompt}],
            "options": {
                "temperature": 0,
                "seed": seed,
                "num_ctx": 8192,
                "num_predict": num_predict,
            },
        },
        timeout=900,
    )
    return r.json()
