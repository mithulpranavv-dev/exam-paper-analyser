import datetime
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
EXAM = (datetime.date.today() + datetime.timedelta(days=12)).isoformat()


def shot(page, tab, name, full=False):
    page.get_by_role("button", name=tab).first.click()
    page.wait_for_timeout(700)
    page.screenshot(path=f"results/{name}.png", full_page=full)
    wide = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    print(name, "horizontal overflow px:", wide)


with sync_playwright() as p:
    browser = p.chromium.launch()
    for device, size, scale in (("desktop", {"width": 1280, "height": 900}, 1), ("phone", {"width": 390, "height": 844}, 2)):
        page = browser.new_page(viewport=size, device_scale_factor=scale, color_scheme="dark")
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL)
        page.wait_for_selector("text=Which subject is your exam?")
        page.screenshot(path=f"results/{device}-start.png")
        page.get_by_role("button", name="Just looking? Try sample data").click()
        page.wait_for_selector("input[type=date]")
        page.select_option("#subject", "sample-synthetic-os")
        page.wait_for_selector("input[type=date]")
        page.fill("input[type=date]", EXAM)
        shot(page, "Today", f"{device}-today")
        shot(page, "Heatmap", f"{device}-heatmap")
        shot(page, "Topics", f"{device}-topics")
        shot(page, "Check reads", f"{device}-check-reads")
        shot(page, "Backtest", f"{device}-backtest")
        page.get_by_role("button", name="Practice").first.click()
        page.get_by_role("button", name="Start self check").click()
        page.wait_for_selector(".quizcard")
        page.screenshot(path=f"results/{device}-quiz.png")
        shot(page, "Add papers", f"{device}-add")
        shot(page, "Feedback", f"{device}-feedback")
        page.click("#theme")
        shot(page, "Today", f"{device}-light-today")
        shot(page, "Heatmap", f"{device}-light-heatmap")
        print(device, "console errors:", errors)
    browser.close()
