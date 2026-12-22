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
        "script,style,form,textarea,select,input,button,[hidden],.d-none,[aria-hidden=true]",
      )
      .forEach((node) => node.remove());
    template.content
      .querySelectorAll("p,div,li,br,tr,td,th,h1,h2,h3,h4,h5,h6")
      .forEach((node) => node.after(" "));
    return Array.from(template.content.textContent.replace(/\s+/g, " ").trim())
      .slice(0, limit)
      .join("");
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
      for (const field of data.fields || []) {
        if (context.fields.length === 20) break;
        if (
          // Visibility can depend on unsent form values. Omit conditional fields entirely.
          field.active === false ||
          "show_if_var" in field ||
          "show_if_js" in field ||
          (!field.label && !field.choices?.length) ||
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

  let launcher, activeLanguage, activeStrings;
  const pageLanguage = () => document.documentElement.lang || "en";
  async function waitForOpen(current) {
    launcher?.destroy();
    const language = pageLanguage();
    // The standalone widget already carries the English source text.
    const strings =
      language === "en"
        ? {}
        : await action("asklit_labels", { language }).catch(() => ({}));
    if (current !== generation) return;
    launcher = AskLIT.launcher(async () => {
      const instance = await refresh();
      if (instance) instance.open();
    }, strings);
  }

  async function refresh(current = ++generation) {
    const data = window.daQuestionData || {};
    chat?.pause();
    const language = pageLanguage();
    const config = await action("asklit_screen", {
      language,
      need_labels: !chat || language !== activeLanguage,
      screen: data.id || "",
      scope: chat ? scope : null,
    });
    if (current !== generation) return;
    const context = snapshot(data, config);
    // Keep only the currently rendered labels. A language switch always
    // requests fresh templates, even when returning to a previous language.
    if (config.strings) activeStrings = config.strings;
    activeLanguage = language;
    if (chat && config.scope === scope) {
      if (config.strings) chat.setLanguage(config.strings, config.footer);
      chat.setContext(context);
      return chat;
    }
    chat?.destroy();
    scope = config.scope;
    let previousId = config.session?.id ?? null;
    chat = AskLIT.mount({
      ...config,
      strings: activeStrings,
      context,
      async saveSession(chat) {
        const result = await action("asklit_save", {
          scope: config.scope,
          previous_id: previousId,
          chat,
        });
        if (result.conflict) {
          throw Object.assign(new Error("Chat changed in another tab"), {
            code: "session_changed",
          });
        }
        if (!result.ok) throw new Error("Could not save conversation");
        previousId = chat?.id ?? null;
      },
    });
    return chat;
  }

  function loadScreen() {
    const current = ++generation;
    if (!chat) return waitForOpen(current);
    refresh(current).catch(() => {
      if (generation !== current) return;
      chat.refreshFailed(loadScreen);
    });
  }
  $(document).on("daPageLoad", loadScreen);
})();
