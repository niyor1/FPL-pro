"""Local-only read-only dashboard. The browser receives public data and a sample squad."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from random import Random
from socketserver import ThreadingTCPServer
from threading import Lock

from src.advisor import advise
from src.core import ROOT, encode, index, read, require
from src.generation.scenarios import sample
from src.ingest.run import latest, load
from src.questions import resolve_question

WEB = Path(__file__).parent
STATIC = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind="application/json"):
        data = (encode(body) if kind == "application/json" else body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in STATIC:
            file, mime = STATIC[self.path]
            return self.send(200, (WEB / file).read_text(), mime)
        if self.path == "/data":
            return self.send(200, self.server.data)
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/advise":
            return self.send(404, {"error": "Not found"})
        if (
            self.headers.get("Origin") != self.server.origin
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send(403, {"error": "Use the local dashboard"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            require(0 < size <= 16384, "Invalid request size")
            request = json.loads(self.rfile.read(size))
            require(
                type(request["limit"]) is int and 1 <= request["limit"] <= 5,
                "Select 1–5 transfers",
            )
            out = request["out"]
            horizon = request["horizon"]
            if request.get("question"):
                out, horizon = resolve_question(
                    self.server.snapshot, request["squad"], request["question"], horizon
                )
            require(
                type(horizon) is int and 1 <= horizon <= 8,
                "Select a horizon of 1–8 gameweeks",
            )
            with self.server.compute_lock:
                result = advise(
                    self.server.snapshot,
                    request["squad"],
                    out,
                    horizon,
                    request["limit"],
                    self.server.model,
                )
            self.send(200, result)
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            self.send(400, {"error": str(exc)})


def serve(snapshot, port, model=None):
    # Avoid reverse DNS at bind time on offline Macs.
    class LocalServer(ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = LocalServer(("127.0.0.1", port), Handler)
    server.compute_lock = Lock()
    server.model = model
    server.snapshot = snapshot
    squad, out = sample(index(snapshot["players"]), Random(44), 3)
    server.data = {
        k: snapshot[k]
        for k in ("season", "gw", "deadline", "captured", "teams", "players")
    }
    report = ROOT / "docs/metrics.json"
    if report.is_file():
        results = read(report)
        server.data["quality"] = {
            key: [r["passed"], r["n"]]
            for key, r in results["evaluations"].items()
            if "passed" in r
        }
    server.data["sample"] = squad | {"out": out, "season": snapshot["season"]}
    server.origin = f"http://127.0.0.1:{server.server_address[1]}"
    print(server.origin, flush=True)
    with server:
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--model", choices=["ollama", "mlx"])
    parser.add_argument("--adapter", type=Path)
    args = parser.parse_args()
    require(not args.adapter or args.model == "mlx", "Adapters require MLX")
    from src.eval.run import engine

    # MLX creates thread-local Metal streams. Load and invoke on the same worker.
    with ThreadPoolExecutor(max_workers=1) as worker:
        model = (
            worker.submit(engine, args.model, args.adapter).result()
            if args.model
            else None
        )

        def explain(text):
            return worker.submit(model, text).result()

        try:
            serve(
                load(args.snapshot or latest()), args.port, explain if model else None
            )
        finally:
            if model:
                worker.submit(model.close).result()
