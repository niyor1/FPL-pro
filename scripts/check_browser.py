"""Playwright smoke test for a running local server. Optional --model checks verified evidence."""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--model", action="store_true")
args = parser.parse_args()
Path("outputs").mkdir(exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1340, "height": 880})
    errors = []
    page.on("pageerror", lambda e: errors.append(e))
    page.goto("http://127.0.0.1:8765")
    page.wait_for_selector("#headline", timeout=10000)
    print(page.inner_text("#headline"), page.inner_text("#evidence"))
    assert page.locator("#bench tr").count() == 3
    if args.model:
        assert page.locator("#evidence").is_visible()
    page.screenshot(path="outputs/screen.png")
    page.locator("#rows button").nth(1).click()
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
    assert page.locator("#past p").count() == 3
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
    assert not errors, errors
    b.close()
