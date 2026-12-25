"""Exercise the same loopback HTTP interface used by a local browser or SSH tunnel."""

from threading import Thread

import pytest
import requests

from src.ingest.demo import demo_snapshot
from src.web.run import create_server


@pytest.fixture(scope="module")
def dashboard():
    with create_server(demo_snapshot(), 0) as server, requests.Session() as client:
        client.trust_env = False
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            yield client, server.origin
        finally:
            server.shutdown()
            thread.join()


def test_dashboard_serves_demo_and_advice(dashboard):
    client, origin = dashboard
    assert origin.startswith("http://127.0.0.1:")
    response = client.get(origin + "/data", timeout=5)
    assert response.headers["Cache-Control"] == "no-store"
    data = response.json()
    assert data["demo"] and data["snapshot"] == demo_snapshot()["raw_sha256"]
    assert client.get(origin + "/analytics/data", timeout=5).json()["demo"]
    response = client.post(
        origin + "/advise",
        headers={"Origin": origin},
        json=dict(squad=data["sample"], snapshot=data["snapshot"], horizon=1, limit=1),
        timeout=20,
    )
    assert response.status_code == 200
    assert response.json()["snapshot"] == data["snapshot"]


@pytest.mark.parametrize("path", ["/advise", "/team", "/timeline"])
def test_dashboard_rejects_wrong_origin_and_stale_tabs(dashboard, path):
    client, origin = dashboard
    url = origin + path
    for headers in ({}, {"Origin": "https://example.org"}):
        assert client.post(url, headers=headers, json={}, timeout=5).status_code == 403
    headers = {"Origin": origin}
    assert client.post(url, headers=headers, data="{}", timeout=5).status_code == 403
    response = client.post(url, headers=headers, json={"snapshot": "old"}, timeout=5)
    assert response.status_code == 409
    assert "reload" in response.json()["error"]


def test_dashboard_recommends_available_chips_and_rejects_fixed_week(dashboard):
    client, origin = dashboard
    data = client.get(origin + "/data", timeout=5).json()
    squad = data["sample"] | {"used_this_half": ["freehit", "bench", "wildcard"]}
    body = dict(squad=squad, horizon=1, limit=1, chip="auto", chip_value=0)

    def submit(**changes):
        return client.post(
            origin + "/advise",
            headers={"Origin": origin},
            json=body | changes,
            timeout=20,
        )

    comparison = submit().json()["comparison"]
    assert comparison["plan"]["weeks"][0]["chip"] == "triple"
    assert comparison["chip_strategy"]["gain"] > 0
    assert submit(chip_gw=16).status_code == 400
    assert submit(out=squad["out"]).status_code == 400
    assert submit(planner="rolling").status_code == 400
