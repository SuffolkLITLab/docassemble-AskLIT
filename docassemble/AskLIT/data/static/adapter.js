(() => {
  "use strict";
  let chat,
    scope,
    generation = 0;

  function plain(html, limit) {
    const template = document.createElement("template");
    template.innerHTML = String(html ?? "");
    template.content
      .querySelectorAll(
        "script,style,form,textarea,select,input,button,[hidden]",
      )
      .forEach((node) => node.remove());
    return template.content.textContent
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, limit);
  }

  function snapshot(data, config) {
    const safe = config.safeQuestion != null;
    const context = {
      interview: plain(config.interview, 256),
      jurisdiction: plain(config.jurisdiction, 120),
      question_id: plain(data.id, 256),
      language: plain(
        data.language === "*" ? document.documentElement.lang : data.language,
        50,
      ),
      question: plain(safe ? config.safeQuestion : data.questionText, 1500),
      subquestion: safe ? "" : plain(data.subquestionText, 3000),
      guidance: plain(config.guidance, 1500),
      answers: config.answers,
      fields: [],
    };
    if (!safe) {
      for (const field of (data.fields || []).slice(0, 20)) {
        if (
          !field.label ||
          /password|file|camera|signature|hidden/i.test(field.datatype)
        )
          continue;
        context.fields.push({
          label: plain(field.label, 240),
          type: plain(field.datatype, 64),
          choices: (field.choices || [])
            .slice(0, 20)
            .map((choice) => plain(choice.label, 120)),
        });
      }
    }
    // Leave room for schema defaults. Drop whole entries rather than truncate JSON.
    const large = () => JSON.stringify(context).length > 11500;
    while (large() && context.fields.length) context.fields.pop();
    for (const key of Object.keys(context.answers).reverse()) {
      if (!large()) break;
      delete context.answers[key];
    }
    if (large()) context.subquestion = "";
    return context;
  }

  function action(name, args) {
    return new Promise((resolve, reject) => {
      da_action_call(name, args, resolve, false, true).fail(reject);
    });
  }

  let launcher;
  function waitForOpen() {
    launcher?.destroy();
    launcher = AskLIT.launcher(async () => {
      const instance = await refresh();
      if (instance) instance.open();
    });
  }

  async function refresh(current = ++generation) {
    const data = window.daQuestionData || {};
    chat?.pause();
    const config = await action("asklit_screen", { screen: data.id || "" });
    if (current !== generation) return;
    const context = snapshot(data, config);
    if (chat && config.scope === scope) {
      chat.setContext(context);
      return chat;
    }
    chat?.destroy();
    scope = config.scope;
    chat = AskLIT.mount({
      ...config,
      context,
      async saveSession(chat) {
        const result = await action("asklit_save", {
          scope: config.scope,
          chat,
        });
        if (!result.ok) throw new Error("Could not save conversation");
      },
    });
    return chat;
  }

  $(document).on("daPageLoad", () => {
    const current = ++generation;
    if (!chat) return waitForOpen();
    refresh(current).catch(() => {
      if (generation !== current) return;
      chat.destroy();
      chat = null;
      waitForOpen();
    });
  });
})();
