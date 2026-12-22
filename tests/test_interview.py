"""Run against the installed demo. Only point ASKLIT_TEST_ORIGIN at a test server."""

import os

import pytest
from playwright.sync_api import expect, sync_playwright


@pytest.mark.parametrize("width", [1280, 390])
def test_interview(width):
    base = os.environ.get("DOCASSEMBLE_TEST_ORIGIN")
    if not base:
        pytest.skip("Set DOCASSEMBLE_TEST_ORIGIN to run the browser test")
    api = os.environ.get("ASKLIT_TEST_ORIGIN")
    demo = os.environ.get("ASKLIT_TEST_DEMO", "demo.yml")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width": width, "height": 840})
        calls = []

        def handle(route):
            req = route.request
            calls.append(req)
            if api:
                assert req.url.startswith(api + "/api/public/")
                route.continue_()
                return
            data = {"id": "a" * 32, "token": "b" * 43}
            if req.url.endswith("/messages"):
                data = {"answer": "Grounded answer"}
            if req.url.endswith("/history"):
                data = {
                    "bot_id": "REPLACE_WITH_PUBLIC_BOT_ID",
                    "messages": [{"role": "assistant", "content": "Grounded answer"}],
                }
            route.fulfill(json=data, headers={"Access-Control-Allow-Origin": "*"})

        page.route("**/api/public/**", handle)
        page.goto(f"{base}/interview?i=docassemble.AskLIT:{demo}&reset=1")
        widget = page.locator(".asklit-widget")
        widget.locator("#launch").click()
        footer = widget.locator("footer")
        expect(footer).to_be_visible()
        expect(footer).to_have_text(
            "AskLITs use AI and can make mistakes. This is not legal advice."
        )
        share = widget.locator("input")
        expect(share).to_be_checked()
        expect(widget.locator("#notice")).to_be_visible()
        assert not calls
        share.uncheck()
        expect(share).to_be_enabled()
        page.reload()
        widget.locator("#launch").click()
        expect(share).not_to_be_checked()
        expect(widget.locator("#notice")).to_be_hidden()
        assert not calls
        box = widget.locator("textarea")
        box.fill("Hello")
        box.press("Enter")
        expect(widget.locator("#log")).to_contain_text("Grounded answer")
        assert "context" not in calls[-1].post_data_json
        share.check()
        expect(share).to_be_enabled()
        widget.locator("#close").click()
        page.locator("#daform input[type=text]").first.fill("Jim")
        page.locator("#daform button[type=submit]").first.click()
        expect(widget.locator("pre")).to_contain_text("Jim")
        widget.locator("#launch").click()
        expect(share).to_be_checked()
        box.fill("What does that mean?")
        box.press("Enter")
        expect(widget.locator(".assistant")).to_have_count(2)
        expect(footer).to_be_visible()
        expect(widget.locator("#log")).not_to_contain_text("This is not legal advice.")
        body = calls[-1].post_data_json
        assert "footer" not in body and "footer" not in body["context"]
        assert body["context"]["answers"] == {"Guardian": "Jim"}
        assert body["context"]["question_id"] == "trustee"
        assert "guardian_name" not in str(body)
        assert len([r for r in calls if r.url.endswith("/conversations")]) == 1
        page.reload()
        widget.locator("#launch").click()
        expect(widget.locator("#log")).to_contain_text("Grounded answer")
        expect(share).to_be_checked()
        page.once("dialog", lambda dialog: dialog.accept())
        widget.locator("#clear").click()
        expect(widget.locator("#status")).to_have_text("Conversation cleared.")
        expect(share).to_be_checked()
        share.uncheck()
        expect(share).to_be_enabled()
        page.once("dialog", lambda dialog: dialog.accept())
        widget.locator("#clear").click()
        expect(widget.locator("#status")).to_have_text("Conversation cleared.")
        page.reload()
        widget.locator("#launch").click()
        expect(share).not_to_be_checked()
        browser.close()


def test_stale_tab_cannot_replace_saved_conversation():
    base = os.environ.get("DOCASSEMBLE_TEST_ORIGIN")
    if not base:
        pytest.skip("Set DOCASSEMBLE_TEST_ORIGIN to run the browser test")
    demo = os.environ.get("ASKLIT_TEST_DEMO", "demo.yml")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.goto(f"{base}/interview?i=docassemble.AskLIT:{demo}&reset=1")
        expect(page.locator(".asklit-widget")).to_have_count(1)
        page.evaluate("""() => {
            window.callAction = (name, args) => new Promise((resolve, reject) =>
              da_action_call(name, args, resolve, false, true).fail(reject));
            window.readChat = () => callAction('asklit_screen', {screen:'guardian', scope:null, language:'en', need_labels:true});
            window.saveChat = (chat, previous_id=null) =>
              callAction('asklit_save', {chat, previous_id, scope:window.scope});
        }""")
        assert page.evaluate("""async () => {
            window.scope = (await readChat()).scope;
            window.firstChat = {id:'a'.repeat(32),token:'b'.repeat(43),share:false};
            return (await saveChat(firstChat)).ok;
        }""")
        assert page.evaluate("async () => (await saveChat({share:true})).conflict")
        assert page.evaluate("async () => (await readChat()).session.share") is False
        assert page.evaluate("async () => (await saveChat(null,firstChat.id)).ok")
        assert page.evaluate(
            "async () => (await saveChat(firstChat,firstChat.id)).conflict"
        )
        assert page.evaluate("async () => (await readChat()).session") == {"share": False}
        browser.close()
