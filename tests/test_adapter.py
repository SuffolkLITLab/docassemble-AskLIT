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
                window.lastArgs = args;
                calls.push(callback);
                return {fail(reject) { window.rejectScreen = reject; }};
            };
            window.daQuestionData = {
                id: "first", questionText: "<b>Who?</b><script>private script</script>",
                subquestionText: "<p>First.</p><p>Next.</p>", fields: [
                    ...Array(21).fill({label:"private conditional", show_if_var:"choice"}),
                    {label:"private JS", show_if_js:{}},
                    {label:"private inactive", active:false},
                    {choices:[{label:"Unlabelled option"}]},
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
        expect(preview).to_contain_text("Unlabelled option")
        expect(preview).to_contain_text("First. Next.")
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
        draft = page.locator(".asklit-widget textarea")
        draft.fill("Keep my draft")
        page.evaluate("loadPage();rejectScreen()")
        expect(send).to_be_disabled()
        expect(preview).not_to_contain_text("Safe wording")
        failure = page.locator("#screen-status")
        expect(failure).to_contain_text("Could not load this screen")
        expect(failure).to_be_visible()
        page.locator("#retry").press("Enter")
        expect(draft).to_be_focused()
        page.evaluate("calls.at(-1)({...config, safeQuestion:'Reconnected'})")
        expect(failure).to_have_text("")
        expect(draft).to_have_value("Keep my draft")
        expect(preview).to_contain_text("Reconnected")
        expect(send).to_be_enabled()
        assert not page.evaluate("lastArgs.need_labels")
        for language, label in [("es", "Enviar"), ("en", "Send"), ("es", "Mandar")]:
            page.evaluate(
                "lang => {document.documentElement.lang=lang; loadPage()}", language
            )
            assert page.evaluate("lastArgs.language") == language
            assert page.evaluate("lastArgs.need_labels")
            page.evaluate(
                "label => calls.at(-1)({...config,strings:{send:label},footer:label})",
                label,
            )
            expect(send).to_have_text(label)
            expect(page.locator("footer")).to_have_text(label)
            expect(draft).to_have_value("Keep my draft")
        page.evaluate("loadPage();calls.at(-1)({...config,scope:'different'})")
        expect(send).to_have_text("Mandar")
        expect(page.locator(".asklit-widget")).to_have_count(1)
        expect(page.locator("#launch")).to_be_visible()
        expect(draft).to_have_value("")
        browser.close()


def test_conditional_labels_default_on_and_follow_visibility():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.set_content("""
          <form id="daform">
            <div class="accordion-collapse"><div class="dashowif"><label id="da-label-1">Agreements</label>
              <input value="private input"></div></div>
            <div class="dajsshowif" style="display:none"><label id="da-label-2">Partner</label></div>
            <label id="da-label-3">private upload</label>
          </form>""")
        page.evaluate("""() => {
          window.$ = () => ({on(name, callback){ window.loadPage = callback; }});
          window.config = {baseUrl:"https://example.invalid",botId:"test",scope:"abc",answers:{}};
          window.da_action_call = (name,args,cb) => {cb(config);return {fail(){}}};
          window.daQuestionData = {questionText:"Status",fields:[
            {number:1,label:"Agreements",show_if_var:"private",show_if_val:"private",
             choices:[{label:"private choice"}]},
            {number:2,label:"Partner",show_if_js:{}},
            {number:3,label:"private upload",show_if_js:{},datatype:"file"},
            {number:4,label:"private missing",show_if_js:{}}
          ]};
        }""")
        for script in ("asklit-widget.js", "adapter.js"):
            page.add_script_tag(path=STATIC / script)
        page.evaluate("loadPage()")
        page.locator("#launch").click()
        preview = page.locator(".asklit-widget pre")
        expect(preview).to_contain_text("Agreements")
        page.evaluate("config.visibleConditionalLabels=false;loadPage()")
        expect(preview).to_have_text("Status")
        page.evaluate("config.visibleConditionalLabels=true;loadPage()")
        expect(preview).to_contain_text("Agreements")
        page.evaluate(
            "document.querySelector('.accordion-collapse').style.display='none'"
        )
        expect(preview).not_to_contain_text("Agreements")
        page.evaluate("document.querySelector('.accordion-collapse').style.display=''")
        expect(preview).to_contain_text("Agreements")
        expect(preview).not_to_contain_text("Partner")
        expect(preview).not_to_contain_text("private")
        page.evaluate("""() => {
          document.querySelector('.dashowif').style.display='none';
          document.querySelector('.dajsshowif').style.display='';
        }""")
        expect(preview).to_contain_text("Partner")
        expect(preview).not_to_contain_text("Agreements")
        page.evaluate("config.safeQuestion='Safe';loadPage()")
        expect(preview).to_have_text("Safe")
        browser.close()


def test_collapsed_help_is_bounded_and_respects_privacy():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.set_content("""
          <details>private outside question</details>
          <div id="daquestion">
            <div class="al_collapse_template">
              <a class="al_toggle"><span class="subject">About trusts</span></a>
              <div class="collapse"><p>Trust example</p><span hidden>private</span></div>
            </div>
            <div class="accordion-item">
              <h2 class="accordion-header"><button class="accordion-button">Fees</button></h2>
              <div class="accordion-collapse collapse"><div class="accordion-body">
                <p>School costs</p><p style="display:none">private</p>
              </div></div>
            </div>
            <details><summary>Terms</summary>Definitions</details>
            <div style="display:none"><details>private ancestor</details></div>
            <style>.hidden-section {display:none}</style>
            <div class="hidden-section"><details>private css</details></div>
            <details>private editable section<input value="private"></details>
            <div class="dashowif"><details>private conditional</details></div>
            <div id="daquestionhelp" class="collapse">Native help</div>
          </div>""")
        page.evaluate("""() => {
          window.$ = () => ({on(name, callback){window.loadPage=callback;}});
          window.config = {baseUrl:"https://example.invalid",botId:"test",scope:"abc",answers:{}};
          window.da_action_call = (name,args,cb) => {cb(config);return {fail(){}}};
          window.daQuestionData = {questionText:"Question",
            subquestionText:"Introduction" + document.querySelector("#daquestion").innerHTML};
        }""")
        for script in ("asklit-widget.js", "adapter.js"):
            page.add_script_tag(path=STATIC / script)
        page.evaluate("loadPage()")
        page.locator("#launch").click()
        preview = page.locator(".asklit-widget pre")
        expect(preview).to_contain_text("Native help")
        text = preview.text_content()
        for phrase in [
            "Terms",
            "Definitions",
            "About trusts",
            "Trust example",
            "Fees",
            "School costs",
        ]:
            assert text.count(phrase) == 1
        assert "private" not in text
        assert not page.locator("details[open]").count()
        page.evaluate("config.includeHelp=false;loadPage()")
        expect(preview).to_have_text("Question Introduction")
        page.evaluate("""() => {
          config.includeHelp=true;
          document.querySelector('#daquestionhelp').textContent='x'.repeat(6000);
          loadPage();
        }""")
        expect(preview).to_contain_text("School costs")
        assert len(preview.text_content()) <= 3000 + len("Question\n")
        page.evaluate("""() => {
          config.answers = Object.fromEntries(Array.from({length:30}, (_,i)=>[i,'z'.repeat(500)]));
          daQuestionData.fields = Array(20).fill({label:'y'.repeat(240)});
          loadPage();
        }""")
        expect(preview).to_contain_text("zzzz")
        assert len(preview.text_content()) <= 11500
        assert page.evaluate("Object.keys(config.answers).length") == 30
        page.evaluate("config.safeQuestion='Safe';config.answers={};loadPage()")
        expect(preview).to_have_text("Safe")
        browser.close()


def test_launcher_survives_delayed_failed_and_out_of_order_translations():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.set_content("<html lang='es'><body></body></html>")
        page.evaluate("""() => {
          window.$ = () => ({on(name, callback){ window.loadPage = callback; }});
          window.calls = [];
          window.da_action_call = (name,args,cb) => {
            const call = {name, cb}; calls.push(call);
            return {fail(f){call.fail=f;}};
          };
        }""")
        for script in ("asklit-widget.js", "adapter.js"):
            page.add_script_tag(path=STATIC / script)
        page.evaluate("loadPage()")
        launch = page.locator("#launch")
        expect(launch).to_be_enabled()
        page.evaluate(
            "loadPage();calls[1].cb({launch:'Ayuda'});calls[0].cb({launch:'Old'})"
        )
        expect(launch).to_have_text("Ayuda")
        page.evaluate("loadPage();calls[2].fail()")
        expect(launch).to_be_enabled()
        page.evaluate("loadPage()")
        launch.click()
        assert page.evaluate("calls.at(-1).name") == "asklit_screen"
        page.evaluate("calls[3].cb({launch:'Late'});calls[4].fail()")
        expect(launch).to_be_enabled()
        expect(launch).to_contain_text("Retry")
        browser.close()
