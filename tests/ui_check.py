"""Drive the running app in headless Chrome: render, scrub, switch tabs, report errors and timings.

    .venv/bin/python -m toktox_gui v3a_baseline_super.nc --browser --port 8051 &
    .venv/bin/python tests/ui_check.py [port]
Screenshots go to tests/_shots/.
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

PORT = sys.argv[1] if len(sys.argv) > 1 else "8051"
SHOTS = Path(__file__).parent / "_shots"
SHOTS.mkdir(exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1680, "height": 1000})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))

    t0 = time.time()
    page.goto(f"http://127.0.0.1:{PORT}")
    page.wait_for_function("document.querySelectorAll('#page-pulse .js-plotly-plot').length === 3 && "
                           "document.getElementById('status').innerText.startsWith('t =')", timeout=60000)
    page.wait_for_timeout(1500)
    print(f"first render: {time.time() - t0:.1f} s")
    page.screenshot(path=SHOTS / "pulse_t0.png")

    page.evaluate("""() => { window._draws = 0;
        document.querySelector('#eq-graph .js-plotly-plot').on('plotly_afterplot', () => window._draws++); }""")
    ms = []
    for k in range(30):
        before = page.evaluate("window._draws")
        t1 = time.perf_counter()
        page.keyboard.press("ArrowRight")
        page.wait_for_function(f"window._draws > {before}", timeout=5000)
        ms.append(1e3 * (time.perf_counter() - t1))
    ms.sort()
    print(f"step -> equilibrium redraw: median {ms[len(ms) // 2]:.0f} ms, max {ms[-1]:.0f} ms")

    # Click two-thirds of the way along the top trace row to jump into flattop.
    box = page.locator("#traces .nsewdrag").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.66, box["y"] + box["height"] * 0.5)
    page.wait_for_timeout(1200)
    status = page.inner_text("#status")
    print("after click:", status[:70])
    t_shown, t_eq = status.split(" s")[0].split("= ")[1], status.split(" at ")[1].split(" s")[0]
    print("click snapped to an equilibrium:", t_shown == t_eq)

    # Play for a while: on a file with full-resolution TORAX profiles it stops between equilibria
    page.click("#play")
    page.wait_for_timeout(2500)
    page.click("#play")
    page.wait_for_timeout(500)
    print("after play:", page.inner_text("#status")[:70])

    # Plot editor: add a plot, remove it again
    editor = page.locator("#page-pulse details.tt-editor").first
    editor.locator("summary").click()
    n_rows = editor.locator(".tt-editor-row").count()
    editor.locator("text=+ plot").click()
    page.wait_for_timeout(800)
    added = editor.locator(".tt-editor-row").count()
    page.screenshot(path=SHOTS / "plot_editor.png")
    editor.locator(".tt-editor-row").last.locator("button[title='remove this plot']").click()
    page.wait_for_timeout(800)
    print(f"editor rows: {n_rows} -> {added} -> {editor.locator('.tt-editor-row').count()}")
    editor.locator("summary").click()
    page.click("text=LCFS history")
    page.click("text=j_φ")
    page.wait_for_timeout(2500)
    page.screenshot(path=SHOTS / "pulse_flattop.png")

    for tab in ("Evolution", "Coils", "File"):
        page.click(f".tt-tab:has-text('{tab}')")
        page.wait_for_timeout(2500)
        page.screenshot(path=SHOTS / f"{tab.lower()}.png")
    page.click(".tt-tab:has-text('Pulse')")
    page.wait_for_timeout(1000)
    print("console errors:", errors or "none")
    browser.close()
