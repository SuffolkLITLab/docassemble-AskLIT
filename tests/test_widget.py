"""Exercise lifecycle failures with synthetic API responses in a real browser."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

STATIC = Path(__file__).resolve().parents[1] / "docassemble/AskLIT/data/static"


@pytest.fixture
def page():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        tab = browser.new_page(viewport={"width": 390, "height": 380})
        errors = []
        tab.on("pageerror", lambda e: errors.append(str(e)))
        tab.set_content("<body></body>")
        tab.add_script_tag(path=STATIC / "asklit-widget.js")
        tab.evaluate("""()=>{
          window.saved = [];
          window.requests = [];
          window.start = (extra={}) => {
            window.chat = AskLIT.mount({
              botId:"bot", baseUrl:"https://example.invalid", consent:"notice",
              context:{question:"Old screen",answers:{Guardian:"Jim"}},
              saveSession: async value=> {saved.push(value); if(window.failSave) throw Error("failed")},
              ...extra
            });
            chat.open();
          };
          window.fetch = async (url, init)=>{
            requests.push([url,init.body && JSON.parse(init.body)]);
            if (url.endsWith('/history')) return Response.json({bot_id:"bot",messages:[]});
            if (url.endsWith('/conversations')) return Response.json({id:"chat",token:"token"});
            return new Promise(resolve=>window.finish = (status, data)=>resolve(Response.json(data,{status})));
          };
        }""")
        yield tab
        browser.close()
        assert not errors


def test_expired_opt_out_and_stale_screen(page):
    page.evaluate("start({session:{id:'old',token:'old',share:false}})")
    send = page.locator("form button")
    expect(send).to_be_enabled()
    page.locator("textarea").fill("Hello")
    send.click()
    page.evaluate(
        "chat.pause();finish(404,{detail:'Conversation not found or expired.'})"
    )
    expect(page.locator("#status")).to_contain_text("expired")
    expect(page.locator("input")).not_to_be_checked()
    expect(page.locator("textarea")).to_have_value("Hello")
    expect(send).to_be_disabled()
    assert page.evaluate("saved") == [{"share": False}]
    page.evaluate("chat.setContext({question:'New screen'})")
    send.click()
    page.wait_for_function("requests.length===4")
    assert "context" not in page.evaluate("requests.at(-1)[1]")
    page.evaluate("finish(200,{answer:'Reply',sources:null})")
    expect(page.locator(".assistant")).to_contain_text("Reply")
    assert page.locator("#log").bounding_box()["height"] >= 60


def test_preference_only_and_expired_save_failure(page):
    page.evaluate("start()")
    page.locator("input").uncheck()
    assert page.evaluate("saved") == [{"share": False}]
    page.evaluate("chat.destroy();start({session:saved[0]})")
    expect(page.locator("input")).not_to_be_checked()
    assert not page.evaluate("requests")
    page.locator("textarea").fill("First")
    page.locator("form button").click()
    page.wait_for_function("window.finish !== undefined")
    page.locator("textarea").fill("Next draft")
    page.evaluate(
        "window.failSave=true;finish(404,{detail:'Conversation not found or expired.'})"
    )
    expect(page.locator("#status")).to_contain_text("Could not save")
    expect(page.locator("textarea")).to_have_value("Next draft")
    expect(page.locator("input")).not_to_be_checked()


def test_destroyed_history_cannot_clear_new_chat(page):
    page.evaluate("""()=>{
      window.fetch=()=>new Promise(resolve=>window.expire=()=>resolve(Response.json(
        {detail:'Conversation not found or expired.'},{status:404})));
      start({session:{id:'old',token:'token',share:true}});
      chat.destroy();
      start();
      expire();
    }""")
    expect(page.locator("#panel")).to_be_visible()
    assert page.evaluate("saved") == []


def test_unknown_history_endpoint_preserves_session(page):
    page.evaluate("""()=>{
      window.fetch=async()=>Response.json({detail:'Not Found'},{status:404});
      start({session:{id:'old',token:'token',share:false}});
    }""")
    expect(page.locator("#status")).to_contain_text("History unavailable")
    assert not page.evaluate("saved")
    expect(page.locator("form button")).to_be_disabled()


def test_failed_first_save_cleans_up_and_keeps_draft(page):
    page.evaluate("window.failSave = true; start()")
    page.locator("textarea").fill("First question")
    page.locator("form button").click()
    page.wait_for_function("requests.length === 2")
    assert page.evaluate("requests[1][0].endsWith('/conversations/chat')")
    page.evaluate("finish(200,{deleted:true})")
    expect(page.locator("textarea")).to_have_value("First question")
    expect(page.locator("#status")).to_contain_text("try again")


def test_keyboard_and_clear_during_navigation(page):
    page.evaluate("start({session:{id:'chat', token:'token',share:true}})")
    expect(page.locator("form button")).to_be_enabled()
    page.keyboard.press("Escape")
    expect(page.locator("#launch")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("textarea")).to_be_focused()
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#clear").click()
    page.evaluate("chat.pause();finish(200,{deleted:true})")
    expect(page.locator("#status")).to_contain_text("cleared")
    expect(page.locator("form button")).to_be_disabled()
    page.evaluate("chat.setContext({question:'New screen'})")
    expect(page.locator("form button")).to_be_enabled()


def test_sharing_disclosure_and_policy_links(page):
    page.evaluate("start({consent:'opt-in',litLabPolicy:true})")
    sharing = page.get_by_role("checkbox", name="Include the current question")
    expect(sharing).not_to_be_checked()
    privacy = page.locator("#privacy")
    expect(privacy).to_contain_text("with each message")
    toggle = privacy.locator("summary")
    expect(privacy.locator("#terms")).to_be_hidden()
    toggle.press("Enter")
    expect(privacy.locator("#terms")).to_be_visible()
    expect(privacy).to_contain_text("doesn’t use them to train AI")
    expect(privacy).to_contain_text("Messages and replies are saved for up to 7 days")
    expect(privacy).to_contain_text("Only authorized LIT Lab staff may review chats")
    for label, path in [("Terms of service", "/terms"), ("Privacy policy", "/privacy")]:
        link = privacy.get_by_role("link", name=label)
        expect(link).to_have_attribute("href", "https://example.invalid" + path)
        expect(link).to_have_attribute("target", "_blank")
        expect(link).to_have_attribute("rel", "noopener noreferrer")
    sharing.check()
    page.evaluate("chat.setContext({question:'Next question'})")
    expect(sharing).to_be_checked()
    expect(privacy.locator("pre")).to_be_visible()
    expect(privacy.locator("pre")).to_have_text("Next question")
    assert not page.evaluate("requests")
    page.locator("textarea").fill("Help")
    page.locator("form button").click()
    expect(privacy.locator("#terms")).to_be_hidden()
    expect(sharing).to_be_checked()


def test_terms_available_without_context(page):
    page.evaluate("start({context:null})")
    expect(page.locator("input")).to_be_hidden()
    page.locator("summary").click()
    expect(page.locator("#policy")).to_be_visible()
    expect(page.locator("#preview")).to_be_hidden()
    page.locator("#close").click()
    page.locator("#launch").click()
    expect(page.locator("#policy")).to_be_hidden()


def test_custom_host_and_notice(page):
    page.evaluate("start({retentionDays:1})")
    expect(page.locator("#notice")).to_be_visible()
    page.locator("input").uncheck()
    expect(page.locator("#notice")).to_be_hidden()
    page.locator("summary").click()
    expect(page.locator("#retention")).to_contain_text("up to 1 day after")
    expect(page.locator("#retention")).not_to_contain_text("LIT Lab")


def test_retry_after_disconnect(page):
    page.evaluate("""()=>{
      AbortSignal.any = AbortSignal.timeout = undefined;
      start();
      window.fetch = async (url, init) => {
        requests.push([url, JSON.parse(init.body)]);
        if (url.endsWith('/conversations')) return Response.json({id:'chat',token:'token'});
        throw TypeError("Disconnected");
      };
    }""")
    box = page.locator("textarea")
    box.fill("Help")
    for i in range(3):
        if i == 2:
            page.evaluate("chat.setContext({question:'Different'})")
        page.locator("form button").click()
        expect(box).to_have_value("Help")
    ids = page.evaluate("requests.slice(1).map(r=>r[1].request_id)")
    assert ids[0] == ids[1] != ids[2]


def test_stale_tab_blocks_send(page):
    page.evaluate("""start({saveSession:async()=>{throw {code:"session_changed"}}})""")
    page.locator("input").uncheck()
    expect(page.locator("#status")).to_contain_text("another tab")
    page.evaluate("chat.setContext({question:'Different'})")
    expect(page.locator("form button")).to_be_disabled()
    page.locator("textarea").fill("Hello")
    page.keyboard.press("Enter")
    assert not page.evaluate("requests")


def test_partial_clear_and_preference_recovery(page):
    page.evaluate("start({session:{id:'chat', token:'token', share:true}})")
    page.evaluate("window.failSave=true")
    share = page.locator("input")
    share.uncheck()
    status = page.locator("#status")
    expect(status).to_contain_text("Could not save")
    page.evaluate("window.failSave=false")
    share.check()
    expect(status).to_have_text("")
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#clear").click()
    page.evaluate("window.failSave=true; finish(200,{deleted:true})")
    expect(status).to_contain_text("Try Clear chat again")
    page.evaluate("window.failSave=false")
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#clear").click()
    expect(status).to_have_text("Conversation cleared.")
    assert page.evaluate("saved.at(-1)") is None


def test_footer_is_optional_plain_text(page):
    page.evaluate("start()")
    expect(page.locator("footer")).to_be_hidden()
    page.evaluate("chat.destroy(); start({footer:'<em>Reminder</em>'})")
    expect(page.locator("footer")).to_have_text("<em>Reminder</em>")
    expect(page.locator("footer em")).to_have_count(0)
    expect(page.locator("textarea")).to_have_accessible_description("<em>Reminder</em>")


def test_live_translation_preserves_chat_and_draft(page):
    page.evaluate("""start({litLabPolicy:true, strings:{
      send:'Enviar', chat:'Chat de AskLIT', message:'Mensaje',
      placeholder:'Escriba aquí', share:'Compartir', thinking:'Pensando…',
      retentionDays:'Hasta {days} días', you:'Usted:', assistant:'Ayuda:',
      confirmClear:'¿Borrar?', policy:'<b>Privacidad</b>'
    },footer:'Aviso'})""")
    box = page.get_by_role("textbox", name="Mensaje")
    expect(box).to_have_attribute("placeholder", "Escriba aquí")
    expect(page.get_by_role("dialog")).to_have_accessible_name("Chat de AskLIT")
    expect(page.get_by_role("checkbox", name="Compartir")).to_be_checked()
    expect(page.locator("#policy")).to_have_text("<b>Privacidad</b>")
    expect(page.locator("#policy b")).to_have_count(0)
    expect(page.locator("#retention")).to_contain_text("Hasta 7 días")
    box.fill("Hola")
    page.get_by_role("button", name="Enviar").click()
    page.wait_for_function("window.finish !== undefined")
    expect(page.locator("#status")).to_have_text("Pensando…")
    expect(page.locator(".speaker")).to_have_text("Usted:")
    box.fill("Draft")
    page.evaluate("chat.setLanguage({},'Notice')")
    expect(page.locator("#status")).to_have_text("Thinking…")
    expect(page.locator(".speaker")).to_have_text("You:")
    page.evaluate("finish(200,{answer:'Respuesta'})")
    expect(page.locator("#log")).to_contain_text("Respuesta")
    expect(page.locator("textarea")).to_have_value("Draft")
    expect(page.locator("footer")).to_have_text("Notice")
    page.evaluate(
        "chat.setLanguage({screenFailed:'Error al cargar',confirmClear:'¿Borrar?'},'Aviso');chat.pause();chat.refreshFailed(()=>{})"
    )
    expect(page.locator("#screen-status")).to_have_text("Error al cargar")
    page.evaluate("chat.setContext({question:'Otra'})")
    prompts = []

    def dismiss(dialog):
        prompts.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", dismiss)
    page.locator("#clear").click()
    assert prompts == ["¿Borrar?"]


def test_docassemble_templates_match_widget_english(page):
    import re

    import yaml

    questions = STATIC.parent / "questions"
    templates = {
        item["template"]: item["content"]
        for item in yaml.safe_load_all((questions / "strings.yml").read_text())
    }
    js = (STATIC / "asklit-widget.js").read_text()
    dictionary = js.split("const english = ", 1)[1].split(";", 1)[0]
    english = page.evaluate(f"({dictionary})")
    bindings = dict(
        re.findall(
            r'"(\w+)": str\((asklit_ui_\w+)\)', (questions / "asklit.yml").read_text()
        )
    )
    assert {key: templates[name] for key, name in bindings.items()} == english
    assert set(templates) == set(bindings.values()) | {"asklit_chat_footer"}


@pytest.mark.parametrize("active", [True, False])
def test_clear_preserves_opt_out(page, active):
    page.evaluate(
        "start({session:"
        + ("{id:'chat',token:'token',share:true}" if active else "null")
        + "})"
    )
    share = page.locator("input")
    expect(share).to_be_enabled()
    expect(page.locator("#notice")).to_contain_text("choices you haven’t submitted")
    share.uncheck()
    page.once("dialog", lambda d: d.accept())
    page.locator("#clear").click()
    if active:
        page.evaluate("finish(200,{deleted:true})")
    expect(page.locator("#status")).to_have_text("Conversation cleared.")
    expect(share).not_to_be_checked()
    assert page.evaluate("saved.at(-1)") == {"share": False}
    page.locator("textarea").fill("Hello")
    page.locator("form button").click()
    page.wait_for_function("requests.at(-1)[0].endsWith('/messages')")
    assert "context" not in page.evaluate("requests.at(-1)[1]")
