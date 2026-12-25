"""Local-only read-only dashboard. The browser receives public data and a sample squad."""

import argparse
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from random import Random
from socketserver import ThreadingTCPServer
from threading import Lock

from requests import RequestException

from src.advisor import advise
from src.core import ROOT, encode, index, read, require
from src.generation.scenarios import sample
from src.ingest.demo import demo_snapshot
from src.ingest.run import latest, load
from src.ingest.team import public_team
from src.optimiser.plan import DECAY, FT_VALUE, PLANNER
from src.optimiser.timeline import CHIP_VALUE, timeline
from src.questions import resolve_question
from src.web import analytics

WEB = Path(__file__).parent
STATIC = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/analytics": ("analytics.html", "text/html"),
    "/analytics.css": ("analytics.css", "text/css"),
    "/analytics.js": ("analytics.js", "text/javascript"),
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
        if self.path.startswith("/analytics/"):
            try:
                return self.send(200, analytics.route(self.path, self.server.snapshot))
            except (
                OSError,
                KeyError,
                TypeError,
                sqlite3.Error,
                json.JSONDecodeError,
            ):
                return self.send(404, {"error": "Saved analytics are unavailable."})
            except ValueError as exc:
                return self.send(400, {"error": str(exc)})
        if self.path == "/data":
            return self.send(200, self.server.data)
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        if self.path not in ("/advise", "/team", "/timeline"):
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
            require(isinstance(request, dict), "Expected a JSON object")
            # Older API clients can omit the fingerprint. Browser tabs always send it.
            if (
                "snapshot" in request
                and request["snapshot"] != self.server.data["snapshot"]
            ):
                return self.send(
                    409,
                    {
                        "error": "Snapshot changed. Save your squad, reload and check prices."
                    },
                )
            if self.path == "/team":
                require(
                    not self.server.data["demo"],
                    "Public import is disabled in demo mode",
                )
                try:
                    return self.send(
                        200, public_team(self.server.snapshot, request["entry"])
                    )
                except RequestException:
                    return self.send(
                        400,
                        {
                            "error": "Cannot fetch public picks. Check the team ID and connection."
                        },
                    )
            require(
                type(request["limit"]) is int and 1 <= request["limit"] <= 5,
                "Select 1–5 transfers",
            )
            settings = dict(
                chip=request.get("chip"),
                chip_gw=request.get("chip_gw"),
                chip_value=request.get("chip_value", CHIP_VALUE),
                stress=request.get("stress", False),
                joint=request.get("joint", False),
            )
            # Ticking "joint" now means: also run the rolling planner and keep the better.
            settings["planner"] = (
                "best" if settings["joint"] else request.get("planner", PLANNER)
            )
            strategy = dict(
                ft_value=request.get("ft_value", FT_VALUE),
                decay=request.get("decay", DECAY),
            )
            if self.path == "/timeline":
                with self.server.compute_lock:
                    result = timeline(
                        self.server.snapshot,
                        request["squad"],
                        request["horizon"],
                        request["limit"],
                        **settings,
                        **strategy,
                    )
                return self.send(200, result)
            out = request.get("out")
            horizon = request["horizon"]
            if request.get("question"):
                out, horizon = resolve_question(
                    self.server.snapshot, request["squad"], request["question"], horizon
                )
            require(
                out is None or settings["chip"] != "auto",
                "Choose whole-squad planning for automatic chip recommendations",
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
                    schedule=settings if out is None else None,
                    **strategy,
                )
            self.send(200, result)
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            self.send(400, {"error": str(exc)})


def create_server(snapshot, port, model=None):
    # Avoid reverse DNS at bind time on offline Macs.
    class LocalServer(ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    squad, out = sample(index(snapshot["players"]), Random(44), 3)
    data = {
        k: snapshot[k]
        for k in (
            "season",
            "gw",
            "deadline",
            "captured",
            "teams",
            "players",
            "fixtures",
        )
    }
    data["demo"] = snapshot.get("source") == "demo"
    data["snapshot"] = snapshot["raw_sha256"]
    data["chip_value"] = CHIP_VALUE
    report = ROOT / "docs/metrics.json"
    if report.is_file():
        results = read(report)
        data["quality"] = {
            key: [r["passed"], r["n"]]
            for key, r in results["evaluations"].items()
            if "passed" in r
        }
    data["sample"] = squad | {"out": out, "season": snapshot["season"]}
    server = LocalServer(("127.0.0.1", port), Handler)
    server.compute_lock = Lock()
    server.model = model
    server.snapshot = snapshot
    server.data = data
    server.origin = f"http://127.0.0.1:{server.server_address[1]}"
    return server


def serve(snapshot, port, model=None):
    with create_server(snapshot, port, model) as server:
        print(server.origin, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--snapshot", type=Path)
    source.add_argument(
        "--demo", action="store_true", help="Use fictional players and fixtures offline"
    )
    parser.add_argument("--model", choices=["ollama", "mlx", "teacher"])
    parser.add_argument("--adapter", type=Path)
    args = parser.parse_args()
    if args.adapter and args.model != "mlx":
        parser.error("Adapters require MLX")
    try:
        snapshot = demo_snapshot() if args.demo else load(args.snapshot or latest())
    except (OSError, ValueError) as exc:
        parser.error(f"{exc}. For the offline demo run python -m src.web.run --demo")

    from src.inference.factory import engine

    # MLX creates thread-local Metal streams. Load and invoke on the same worker.
    with ThreadPoolExecutor(max_workers=1) as worker:
        model = (
            worker.submit(engine, args.model, args.adapter).result()
            if args.model
            else None
        )

        def explain(text):
            return worker.submit(model, text).result()

        explain.tradeoff = getattr(model, "tradeoff", False)
        explain.name = getattr(model, "name", None)

        try:
            serve(snapshot, args.port, explain if model else None)
        finally:
            if model:
                worker.submit(model.close).result()
