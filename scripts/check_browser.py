"""Playwright smoke test for a running local server. Optional --model checks verified evidence."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--model", action="store_true")
parser.add_argument("--port", type=int, default=8765)
parser.add_argument(
    "--comparison",
    action="store_true",
    help="Require a checked model or rule comparison",
)
args = parser.parse_args()
Path("outputs").mkdir(exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1340, "height": 880})
    errors = []
    page.on("pageerror", lambda e: errors.append(e))
    page.goto(f"http://127.0.0.1:{args.port}")
    page.wait_for_selector("#headline", timeout=45000)
    assert page.input_value("#mode") == "auto"
    assert page.locator("#shortlist").is_hidden()
    assert page.locator("#ask").is_hidden()
    assert page.locator("input[name=sell]:visible").count() == 0
    assert "out" not in page.evaluate("readSquad()")
    assert "WHOLE SQUAD" in page.inner_text("#label")
    assert page.locator("#timeline .weekrow").count() == 4
    assert page.locator("#timeline .weekrow").first.is_visible()
    assert not page.locator("#future").evaluate("el=>el.open")
    page.locator("#limit").fill("2")
    with page.expect_response("**/advise", timeout=45000) as response:
        page.locator("#submit").click()
    data = response.value.json()
    assert data["out"] is None and data["limit"] == 2
    plan = data["comparison"]["plan"]
    assert len(plan["ins"]) == len(plan["outs"]) <= 2
    page.wait_for_selector("#headline")
    assert page.locator("#moves").is_visible() == bool(plan["ins"])
    assert len(plan["weeks"]) == page.locator("#timeline .weekrow").count() == 4
    assert plan["ins"] == plan["weeks"][0]["ins"]
    for idx, week in enumerate(plan["weeks"]):
        card = page.locator("#timeline .weekrow").nth(idx)
        assert f"GW {week['gw']}" in card.inner_text()
        assert len(week["ins"]) == len(week["outs"]) <= 2
        if week["ins"]:
            assert "Sell" in card.inner_text() and "Buy" in card.inner_text()
        else:
            assert "Hold" in card.inner_text()
        page.select_option("#pitchgw", str(idx))
        assert (
            page.locator("#benchplayers")
            .inner_text()
            .endswith(page.evaluate("ids=>names(ids)", week["bench"]))
        )
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1340, "height": 880})
    assert page.locator("#pitch strong").count() == 11
    page.locator("#follow summary").click()
    page.locator("#followtext").fill("Bank?")
    page.locator("#followtext").press("Enter")
    assert f"£{plan['bank_after'] / 10:.1f}m" in page.inner_text("#answers p")
    page.locator("#future summary").first.click()
    page.select_option("#chip", "triple")
    page.select_option("#chipweek", index=1)
    with page.expect_response("**/advise", timeout=45000) as update:
        page.click("#simulate")
    scenario = update.value.json()["comparison"]
    assert scenario["plan"]["weeks"][1]["chip"] == "triple"
    page.get_by_text("Weekly plan updated.", exact=True).wait_for()
    assert "Triple Captain" in page.locator("#timeline .weekrow").nth(1).inner_text()
    assert f"{scenario['gain']:.2f}" in page.inner_text("#stats")
    page.select_option("#mode", "manual")
    page.locator("#limit").fill("1")
    page.locator("#submit").click()
    page.wait_for_selector("#headline", timeout=45000)
    assert page.locator("#shortlist").is_visible()
    print(page.inner_text("#headline"), page.inner_text("#evidence"))
    assert page.locator("#bench tr").count() == 3
    if args.model:
        assert page.locator("#evidence").is_visible()
        assert page.inner_text("#evidence").startswith("Verified model evidence")
    if args.comparison:
        assert page.locator("#evidence").is_visible()
        assert page.inner_text("#evidence").startswith(
            ("Rule-based comparison", "Verified model evidence")
        )
    assert page.locator("#pitch strong").count() == 11
    assert page.locator("#pitch span").count() == 1
    page.locator("#follow summary").click()
    for question in ("Why not the runner-up?", "Bank?", "Should I hold?", "Minutes?"):
        page.locator("#followtext").fill(question)
        page.locator("#followtext").press("Enter")
    assert page.locator("#answers p").count() == 4
    runner = page.locator("#rows button").nth(1).inner_text()
    assert all(runner in line for line in page.locator("#answers p").all_inner_texts())
    for question in ("Hit?", "Cover?", "Chips?", "Captain?", "Short vs long?"):
        page.locator("#followtext").fill(question)
        page.locator("#followtext").press("Enter")
    replies = page.locator("#answers p").all_inner_texts()
    assert len(replies) == 6 and all(runner in r and "NaN" not in r for r in replies)
    page.locator("#follow summary").click()
    page.locator("#before").click()
    assert page.locator("#before").get_attribute("aria-pressed") == "true"
    assert page.locator("#pitch .new").count() == 0
    page.locator("#after").click()
    page.locator("#pitchgw").select_option("1")
    page.locator("#pitch").screenshot(path="outputs/pitch.png")
    page.screenshot(path="outputs/screen.png")
    page.locator("#rows button").nth(1).click()
    assert page.locator("#chart meter").count() == 8
    page.locator("#minutes summary").click()
    assert page.locator("#minutes table").count() == 2
    assert "60+" in page.inner_text("#minutes")
    print(page.inner_text("#chart"))
    page.locator("#limit").fill("2")
    page.locator("#submit").click()
    page.wait_for_selector("#headline")
    print(page.inner_text("#strategy"))
    selected = page.locator("#squad .squadrow:has(input:checked) select").input_value()
    page.locator("#ask").fill(f"Replace #{selected} for 3 weeks")
    page.locator("#submit").click()
    page.get_by_text("REQUIRED SALE · 3 GW WINDOW").wait_for(timeout=12000)
    assert page.locator("#lineups details").count() == 3
    assert page.locator("#past p").count() == 6
    page.locator("#future summary").first.click()
    page.locator("#chip").select_option("triple")
    page.locator("#chipweek").select_option(index=1)
    page.locator("#stress").check()
    page.locator("#joint").check()
    page.locator("#simulate").click()
    page.locator("#timeline > b").wait_for(timeout=30000)
    assert page.locator("#timeline details").count() == 3
    assert "Triple Captain" in page.inner_text("#timeline")
    assert "Joint search" in page.inner_text("#timeline")
    with page.expect_download() as info:
        page.locator("#export").click()
    path = info.value.path()
    page.locator("#file").set_input_files(path)
    page.get_by_text("IMPORTED").wait_for()
    page.wait_for_selector("#headline")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth") <= page.evaluate(
        "window.innerWidth"
    )
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path="outputs/mobile.png")
    page.locator("#squad select").first.select_option(
        page.locator("#squad select").nth(1).input_value()
    )
    page.locator("#submit").click()
    page.get_by_text("Unknown or duplicate player", exact=True).wait_for(timeout=5000)
    print(page.inner_text("#status"))
    if page.evaluate("data.demo"):
        assert "OFFLINE DEMO" in page.inner_text("#stamp")
        assert page.locator(".import").is_hidden()
        response = page.request.post(
            f"http://127.0.0.1:{args.port}/team",
            data={"entry": 99},
            headers={"Origin": f"http://127.0.0.1:{args.port}"},
        )
        assert response.status == 400 and "demo" in response.json()["error"]
    else:
        page.locator(".import summary").click()
        page.route(
            "**/team",
            lambda route: route.fulfill(
                json={
                    **json.loads(path.read_text()),
                    "source_gw": 15,
                    "free_transfers": None,
                }
            ),
        )
        page.locator("#entry").fill("99")
        page.locator("#lookup button").click()
        page.locator("#review").wait_for()
        assert page.locator("#free").input_value() == ""
        assert page.locator("#results").is_hidden()
        assert not page.locator("#controls").evaluate("form => form.checkValidity()")
    assert not errors, errors
    b.close()
