"""Exercise the real widget and adapter with in-memory Docassemble events."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

STATIC = Path(__file__).resolve().parents[1] / "docassemble/AskLIT/data/static"


def test_preview_filters_and_navigation_race():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.set_content("<html lang='en'><body></body></html>")
        page.evaluate("""() => {
            window.calls = [];
            window.$ = () => ({on(name, callback) {window.loadPage = callback;}});
            window.da_action_call = (name, args, callback) => {
                calls.push(callback);
                return {fail() {}};
            };
            window.daQuestionData = {
                id: "first", questionText: "<b>Who?</b><script>private script</script>",
                subquestionText: "Optional details", fields: [
                    {label: "Role", default: "private default", datatype:"radio",
                     choices: [{label: "Guardian", value: "private key"}]},
                    {label: "private attachment", datatype:"file"}
                ]
            };
            window.config = {
                baseUrl: "https://example.invalid", botId:"test", scope:"abc",
                answers: {}, consent: "notice"
            };
        }""")
        for script in ("asklit-widget.js", "adapter.js"):
            page.add_script_tag(path=STATIC / script)
        page.evaluate("loadPage()")
        assert page.evaluate("calls.length") == 0
        page.locator("#launch").click()
        page.evaluate("calls[0](config)")
        preview = page.locator(".asklit-widget pre")
        expect(preview).to_contain_text("Guardian")
        expect(preview).not_to_contain_text("private")
        expect(page.locator(".asklit-widget input")).to_be_checked()
        page.evaluate("""() => {
            window.daQuestionData = {id:"old", questionText:"old question"};
            loadPage();
            window.daQuestionData = {id:"latest", questionText:"private name",
                subquestionText:"private detail", fields:[{label:"private label"}]};
            loadPage();
        }""")
        send = page.locator(".asklit-widget form button")
        expect(send).to_be_disabled()
        page.evaluate("calls[2]({...config, safeQuestion:'Safe wording'})")
        expect(send).to_be_enabled()
        page.evaluate("calls[1](config)")
        expect(preview).to_contain_text("Safe wording")
        expect(preview).not_to_contain_text("private")
        expect(preview).not_to_contain_text("old question")
        browser.close()
