(() => {
  "use strict";
  let chat,
    scope,
    generation = 0;

  const helpPanels =
    ".al_collapse_template, .accordion-item, details, #daquestionhelp";
  const excluded =
    "[hidden], .d-none, [aria-hidden=true], .dashowif, .dajsshowif, .visually-hidden, .sr-only, [inert]";

  function explicitlyHidden(node) {
    return node.style.display === "none" || node.style.visibility === "hidden";
  }

  // Allow a help panel's own collapsed state, but do not extract help from
  // a hidden section of the interview. Walk past the panel to its container.
  function hiddenHelp(node, panel, root) {
    if (node.closest(excluded)) return true;
    for (
      let parent = node;
      parent && parent !== root;
      parent = parent.parentElement
    ) {
      if (explicitlyHidden(parent)) return true;
      if (!panel.contains(parent)) {
        const style = getComputedStyle(parent);
        if (style.display === "none" || style.visibility === "hidden")
          return true;
      }
    }
    return false;
  }

  function plain(html, limit) {
    const template = document.createElement("template");
    template.innerHTML = String(html ?? "");
    template.content
      .querySelectorAll(
        `script,style,form,textarea,select,input,button,output,iframe,template,[contenteditable],${excluded},${helpPanels}`,
      )
      .forEach((node) => node.remove());
    template.content.querySelectorAll("[style]").forEach((node) => {
      if (explicitlyHidden(node)) node.remove();
    });
    template.content
      .querySelectorAll("p,div,li,br,tr,td,th,h1,h2,h3,h4,h5,h6,summary")
      .forEach((node) => node.after(" "));
    return Array.from(template.content.textContent.replace(/\s+/g, " ").trim())
      .slice(0, limit)
      .join("");
  }

  // Use rendered help in the current question only. A collapsed panel can
  // contain an entire editable interview section rather than an explanation.
  function explanation(data, config) {
    if (config.safeQuestion != null) return "";
    const base = plain(data.subquestionText, 3000);
    const root = document.getElementById("daquestion");
    if (!root || config.includeHelp === false || base.length >= 3000)
      return base;
    const parts = new Set([base]);
    let size = base.length;
    for (const panel of root.querySelectorAll(helpPanels)) {
      if (
        hiddenHelp(panel, panel, root) ||
        panel.querySelector(
          "form,input,select,textarea,output,[contenteditable],.da-field-container,.da-form-group",
        )
      )
        continue;
      let body = panel,
        title;
      if (panel.matches(".accordion-item")) {
        body = panel.querySelector(
          ":scope > .accordion-collapse > .accordion-body",
        );
        title = panel.querySelector(
          ":scope > .accordion-header .accordion-button",
        );
      } else if (panel.matches(".al_collapse_template")) {
        body = panel.querySelector(":scope > .collapse, :scope > .collapsing");
        title = panel.querySelector(":scope > .al_toggle .subject");
      }
      if (!body || hiddenHelp(body, panel, root)) continue;
      const text = plain(body.innerHTML, 3000);
      if (!text || base.includes(text)) continue;
      const heading =
        title && !hiddenHelp(title, panel, root)
          ? plain(title.innerHTML, 256)
          : "";
      const section = heading ? heading + " — " + text : text;
      if (parts.has(section)) continue;
      parts.add(section);
      size += section.length + 1;
      if (size >= 3000) break;
    }
    return Array.from([...parts].filter(Boolean).join("\n"))
      .slice(0, 3000)
      .join("");
  }

  // Match structured labels by field number. Never read the user's input.
  function conditionalLabel(field) {
    if (!Number.isInteger(field.number)) return null;
    return document.querySelector(`#daform #da-label-${field.number}`);
  }

  let observer;
  function watchLabels(data, config, current, subquestion) {
    if (
      config.visibleConditionalLabels === false ||
      config.safeQuestion != null
    )
      return;
    const form = document.getElementById("daform");
    if (!form) return;
    const labels = (data.fields || [])
      .filter((field) => "show_if_var" in field || "show_if_js" in field)
      .map(conditionalLabel)
      .filter(Boolean);
    if (!labels.length) return;
    // Docassemble toggles show-if wrappers without a daPageLoad event.
    observer = new MutationObserver((changes) => {
      if (current !== generation || !chat) return;
      if (
        changes.some(({ target }) =>
          labels.some((label) => target.contains(label)),
        )
      )
        chat.setContext(snapshot(data, config, subquestion));
    });
    observer.observe(form.closest("#daquestion") || form, {
      attributes: true,
      subtree: true,
      attributeFilter: ["style", "class", "open", "hidden", "aria-hidden"],
    });
  }

  function snapshot(data, config, subquestion) {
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
      subquestion,
      guidance: plain(config.guidance, 1500),
      answers: { ...config.answers },
      fields: [],
    };
    if (!safe) {
      for (const field of data.fields || []) {
        if (context.fields.length === 20) break;
        if (
          field.active === false ||
          (!field.label && !field.choices?.length) ||
          /password|file|camera|signature|hidden/i.test(field.datatype)
        )
          continue;
        if ("show_if_var" in field || "show_if_js" in field) {
          if (config.visibleConditionalLabels === false || !field.label)
            continue;
          const label = conditionalLabel(field);
          if (
            !label ||
            label.closest('[hidden], [aria-hidden="true"]') ||
            !label.getClientRects().length ||
            getComputedStyle(label).visibility !== "visible"
          )
            continue;
          context.fields.push({
            label: plain(field.label, 240),
            type: "",
            choices: [],
          });
          continue;
        }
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
  function waitForOpen(current) {
    launcher?.destroy();
    const language = pageLanguage();
    launcher = AskLIT.launcher(async () => {
      const instance = await refresh();
      if (instance) instance.open();
    });
    if (language !== "en") {
      action("asklit_labels", { language })
        .then((strings) => {
          if (current === generation) launcher.setLanguage(strings);
        })
        .catch(() => {}); // The English launcher remains usable.
    }
  }

  async function refresh(current = ++generation) {
    const data = window.daQuestionData || {};
    observer?.disconnect();
    chat?.pause();
    const language = pageLanguage();
    const config = await action("asklit_screen", {
      language,
      need_labels: !chat || language !== activeLanguage,
      screen: data.id || "",
      scope: chat ? scope : null,
    });
    if (current !== generation) return;
    const subquestion = explanation(data, config);
    const context = snapshot(data, config, subquestion);
    watchLabels(data, config, current, subquestion);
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
