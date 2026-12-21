"""Compare baseline, unopened widget and open chat on a local test server."""

import json
import os
import sys
from statistics import median

from playwright.sync_api import sync_playwright


def measure(browser, mode):
    page = browser.new_page()
    page.set_default_timeout(15000)
    page.route(
        "**/*",
        lambda route: (
            route.continue_()
            if route.request.url.startswith("http://localhost/")
            else route.abort()
        ),
    )
    page.route(
        "**/intlTelInput.min.js",
        lambda route: route.fulfill(path=os.environ["PHONE_JS"]),
    )
    file = "base" if mode == "base" else "bench"
    if os.environ.get("LARGE_SESSION") == "1":
        file = "large-" + file
    page.goto(f"http://localhost/interview?i=docassemble.AskLIT:{file}.yml&reset=1")
    page.wait_for_selector("#daMainQuestion")
    if mode != "base":
        page.wait_for_selector("#launch")
    if mode == "open":
        page.evaluate("""()=>{
            window.clickedAt=performance.now();
            document.querySelector('.asklit-widget').shadowRoot.querySelector('#launch').click();
        }""")
        page.wait_for_function(
            "!document.querySelector('.asklit-widget').shadowRoot.querySelector('section').hidden"
        )
        yield "open_ms", page.evaluate("performance.now()-clickedAt")
        page.locator(".asklit-widget input").check()
    yield (
        "dom_ms",
        page.evaluate(
            "performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd"
        ),
    )
    page.evaluate("""()=>{
        $(document).on('daPageLoad',()=>{window.screenTime=performance.now()});
        const pre=document.querySelector('.asklit-widget')?.shadowRoot.querySelector('pre');
        if(pre)new MutationObserver(()=>window.fresh=performance.now()).observe(pre,{childList:true});
    }""")
    for step in ("next", "back", "edit"):
        name = "Jim" if step == "next" else "Pat"
        if step != "back":
            fields = page.locator("#daform input[type=text]")
            fields.nth(0).fill(name)
            fields.nth(2).fill("Example")
        page.evaluate(
            """step=>{
            performance.clearResourceTimings();
            window.screenTime=window.fresh=null;
            window.t0=performance.now();
            if(step==='back') $('#dabackbutton').submit();
            else document.querySelector('#da-continue-button').click();
        }""",
            step,
        )
        page.wait_for_function("window.screenTime")
        if mode == "open":
            page.wait_for_function("window.fresh")
            preview = page.locator(".asklit-widget pre").text_content()
            assert "unshared_" not in preview
            if step != "back":
                assert f"First name — {name}" in preview
            yield "refresh_ms", page.evaluate("fresh-screenTime")
        yield "navigation_ms", page.evaluate("screenTime-t0")
        sizes = page.evaluate("""performance.getEntriesByType('resource')
            .filter(e=>e.name.includes('/interview?')).map(e=>e.decodedBodySize)""")
        assert len(sizes) == (2 if mode == "open" else 1), sizes
        yield step + "_bytes", sizes[0]
        if mode == "open":
            yield "action_bytes", sizes[1]
    page.close()


if __name__ == "__main__":
    modes = ["base", "idle", "open"]
    samples = {mode: {} for mode in modes}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        for i in range(1 + int(sys.argv[1] if len(sys.argv) > 1 else 6)):
            for mode in modes if i % 2 == 0 else reversed(modes):
                for metric, value in measure(browser, mode):
                    if i:  # Discard one warm-up in each mode.
                        samples[mode].setdefault(metric, []).append(value)
        browser.close()
    for mode, metrics in samples.items():
        print(
            mode,
            json.dumps(
                {key: round(median(values), 1) for key, values in metrics.items()}
            ),
        )
