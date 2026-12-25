"""Playwright smoke test for a running local server. Optional --model checks verified evidence."""

import argparse
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from playwright.sync_api import sync_playwright


def signed_gain(points):
    # Match JavaScript's toFixed(1), including exact halfway values.
    magnitude = Decimal.from_float(abs(points)).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    sign = "+" if points > 0 else "−" if points < 0 else ""
    return f"{sign}{magnitude}"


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
    assert response.value.request.post_data_json["snapshot"] == data["snapshot"]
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
    for label, key in (("This GW vs hold", "gain_now"), ("4-GW plan", "gain")):
        tile = page.locator("#stats > div").filter(has_text=label)
        assert tile.locator("b").inner_text() == signed_gain(scenario[key])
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
    buttons = page.locator("#rows button")
    leader, runner = [buttons.nth(n).inner_text() for n in (0, 1)]
    buttons.nth(1).click()
    for question, expected in (
        ("Bank?", runner),
        ("Captain?", runner),
        ("Compare " + buttons.first.get_attribute("title"), leader),
        ("Bank?", leader),
    ):
        page.fill("#followtext", question)
        page.press("#followtext", "Enter")
        assert expected in page.inner_text("#focusplayer")
        assert expected in page.inner_text("#chart b")
        assert page.inner_text("#rows tr.active button") == expected
        if not question.startswith("Compare"):
            assert expected in page.locator("#answers p").first.inner_text()
        if question == "Bank?":
            bank = page.locator("#rows tr.active td").nth(2).inner_text()
            assert bank in page.locator("#answers p").first.inner_text()
    for question in ("Why not the runner-up?", "Bank?", "Should I hold?", "Minutes?"):
        page.locator("#followtext").fill(question)
        page.locator("#followtext").press("Enter")
    assert all(
        runner in line for line in page.locator("#answers p").all_inner_texts()[:4]
    )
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
    assert buttons.first.inner_text() in page.text_content("#focusplayer")
    assert page.locator("#answers p").count() == 0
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
        squad = page.evaluate("data.sample")
        squad["chip_history"] = [{"gw": 14, "chip": "triple"}]
        page.locator("#file").set_input_files(
            {
                "name": "dated.json",
                "mimeType": "application/json",
                "buffer": json.dumps(squad).encode(),
            }
        )
        page.wait_for_selector("#headline")
        page.locator("#future summary").first.click()
        page.locator("#chipSettings summary").click()
        used = page.locator("#usedchips input[value=triple]")
        assert used.is_checked() and used.is_disabled()
        page.select_option("#chip", "triple")
        with page.expect_response("**/advise") as attempt:
            page.click("#simulate")
        assert attempt.value.status == 400
        assert "already used" in attempt.value.json()["error"]
        page.locator("#usedchips input[value=bench]").check()
        with page.expect_download() as saved:
            page.click("#export")
        exported = json.loads(saved.value.path().read_text())
        assert exported["chip_history"] == squad["chip_history"]
        assert exported["chips_as_of"] == 16
        assert set(exported["used_this_half"]) == {"bench", "triple"}
        # Project a saved file across the reset without requesting real data.
        states = page.evaluate(
            """squad => {
            const states = [];
            const gw = data.gw;
            for (data.gw of [19, 20, 21]) {
                if (data.gw === 20)
                    squad.chip_history.push({gw: 19, chip: "freehit"});
                loadChips(squad);
                states.push(readSquad());
            }
            data.gw = gw;
            return states;
        }""",
            exported,
        )
        assert set(states[0]["used_this_half"]) == {"bench", "triple"}
        assert states[1]["used_this_half"] == states[2]["used_this_half"] == []
        assert states[1]["last_chip"] == "freehit" and states[2]["last_chip"] is None
        page.evaluate("squad => loadChips(squad)", exported)
        page.locator("#recommend").check()
        page.fill("#weeks", "2")
        page.fill("#chipvalue", "0")
        with page.expect_response("**/advise", timeout=45000) as recommended:
            page.click("#submit")
        assert recommended.value.ok, recommended.value.text()
        advised = recommended.value.json()["comparison"]
        page.locator("#chipAdvice").wait_for()
        assert advised["chip_strategy"]["gain"] > 0
        assert "vs the no-chip plan" in page.inner_text("#chipAdvice")
        assert page.input_value("#chip") == "auto"
        assert page.locator("#chipweek").is_disabled()
        for week in advised["plan"]["weeks"]:
            assert week["chip"] not in ("triple", "bench")
            if week["chip"]:
                assert f"GW {week['gw']}" in page.inner_text("#chipAdvice")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.locator("#follow summary").click()
        page.locator("#followtext").fill("Chips?")
        page.locator("#followtext").press("Enter")
        assert "vs the no-chip plan" in page.inner_text("#answers p")
        page.locator("#recommend").uncheck()
        page.locator("#submit").click()
        page.wait_for_selector("#headline")
        assert page.locator("#chipAdvice").is_hidden()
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
    # The offline release serves the aggregate comparisons without training dependencies.
    page.locator(".analyticsLink").click()
    page.locator("#plot svg").wait_for()
    assert page.locator(".rank").count() == 11
    page.select_option("#season", "2025")
    page.locator(".rank").filter(has_text="Opponent + minutes").click()
    assert page.inner_text("#method") == "Opponent + minutes"
    page.select_option("#measure", "mae")
    page.locator("#plot").press("ArrowLeft")
    assert "GW37" in page.inner_text("#readout")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    if page.evaluate("data.demo"):
        page.locator('[data-page="players"]').click()
        page.locator("#message").wait_for()
        assert "offline demo" in page.inner_text("#message")
    else:
        if page.evaluate("data[2025].detail"):
            page.locator('[data-page="replay"]').click()
            page.locator("#actual tbody").wait_for()
            assert "Actual net" in page.inner_text("#replay-choice")
            page.select_option("#strategy", "E4")
            page.select_option("#seed", "10")
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if page.evaluate("data.forward?.decisions.length"):
            page.locator('[data-page="forward"]').click()
            page.locator("#forward-choice .choice").wait_for()
            assert "Starting XI" in page.inner_text("#forward-choice")
        page.locator('[data-page="players"]').click()
        page.wait_for_selector("#player-table tbody:visible, #message:visible")
        if page.locator("#player-table tbody").is_visible():
            page.select_option("#window", "four")
            page.select_option("#position", "3")
            page.fill("#budget", "8")
            assert "ML − formula" in page.inner_text("#player-table")
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
            page.fill("#query", "no-such-name-42")
            assert "No matching" in page.inner_text("#count")
    assert not errors, errors
    b.close()
