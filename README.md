# docassemble.AskLIT

Add a collapsible AskLIT chat to a Docassemble interview. On small screens the
chat opens as a bottom drawer. Users can keep chatting as they navigate, ask
“What does this mean?”, preview the details that will be shared, and turn
sharing off at any time. Chat never fills in or submits interview answers.

## Set up

1. Use a published, public text assistant on an [AskLIT](https://github.com/SuffolkLITLab/asklit)
   server that supports message context and conversation history. Add your
   Docassemble origin to the server’s `ASKLIT_CORS_ORIGINS`, for example
   `https://interviews.example.org`. This requires access to the AskLIT server
   configuration. Use HTTPS in production.
2. From Docassemble’s package manager, install
   `https://github.com/SuffolkLITLab/docassemble-AskLIT` from branch `main`.
3. Include the package and define `asklit_config` in your interview. Replace
   the bot ID with the public ID, not a secret or the chat page URL.

```yaml
include:
  - docassemble.AskLIT:asklit.yml
---
variable name: asklit_config
use objects: False
data:
  bot_id: "YOUR_PUBLIC_BOT_ID"
  interview: Estate planning
  screens:
    trustee:
      answers:
        Guardian: guardian_name
      guidance: >-
        If asked for trustee ideas, mention the shared guardian as one option.
        Explain a tradeoff between combining and separating the roles.
```

The [example interview](docassemble/AskLIT/data/questions/demo.yml) asks for a
guardian, then a trustee. Copy it into your package or Playground and set the
bot ID. Enter a fictional name like Jim, continue, open AskLIT, leave sharing checked,
and ask “What should I consider when picking someone?” The model receives the
trustee screen and the name you entered. Its answer depends on your bot’s
prompt, model and sources.

For this example, the assistant’s Studio instructions should allow it to
suggest people as options. A screen hint cannot override a bot that forbids
individual suggestions. Here’s a sample prompt.

> Answer conversationally in two or three short sentences unless more detail
> is requested. When asked who to consider for trustee, start with the name of the person
> chosen as guardian for the children if shared. Present that person as one
> option, including on follow-ups. Explain a tradeoff between
> combining and separating the roles. Ask about willingness and financial
> skills. The chat footer already displays a disclaimer. Never assume the guardian is
> qualified or has been chosen as trustee. If no name is shared, offer
> criteria without inventing a candidate.

## Configure sharing

Starting in 0.1.6, sharing is checked by default for new Docassemble chats.
Users see a reminder and can uncheck the box before sending a message.
Only the current screen and any answers you explicitly select are included
with their message. Opening chat or navigating alone sends no interview
details to AskLIT. Older versions used one storage key for the default and explicit opt-in.
The first matching mode to open an older chat moves it to a separate key
without extending its expiry. Explicit opt-in requires fresh permission when
migrating a chat from that ambiguous key.

To start unchecked, add `consent: opt-in` alongside `bot_id` in `asklit_config`.

```yaml
variable name: asklit_config
use objects: False
data:
  bot_id: "YOUR_PUBLIC_BOT_ID"
  consent: opt-in
```

The only required setting is `bot_id`. Optional settings inside `data` include

| Setting | Behavior |
| --- | --- |
| `base_url` | Defaults to `https://asklit.suffolklitlab.org`. Use an origin without a path. |
| `retention_days` | Set this positive integer to match the server’s `ASKLIT_RETENTION_DAYS`. It controls the chat notice and Redis lifetime. The Suffolk LIT Lab default is 7. |
| `profile` | Published prompt key. Defaults to the first public profile. |
| `footer` | Plain text shown above the message box. Defaults to “AskLITs use AI and can make mistakes. This is not legal advice.” Set `footer: ""` to hide it. |
| `consent` | `notice` (default) starts checked with a visible reminder. `opt-in` starts unchecked. |
| `interview`, `jurisdiction` | Short descriptive strings. |
| `include_help` | Defaults to `True`. Set to `False` globally or per screen to omit collapsible help. |
| `visible_conditional_labels` | Defaults to `True`. Set to `False` for the whole interview or a specific screen to omit conditional labels. |
| `answers` | Map friendly labels to previously defined variables. Empty by default. |
| `screens` | Map question IDs to overrides. A screen’s `answers` replaces the global mapping. Use `answers: {}` to suppress earlier answers on that screen. |
| `screens.<id>.guidance` | A short hint, treated as untrusted context. Put binding instructions in the bot prompt. |
| `screens.<id>.safe_question` | Replace rendered question text and omit the subquestion, field labels and choices. |

Use unique, stable question IDs. Answer paths can be simple names, attributes
or numeric indices such as `children[0].name.first`. Only defined strings,
numbers and booleans are returned. Choose individual attributes for objects.
The bridge limits answers to 30 entries and 500 characters per value. Long
screens may lose fields and answers to fit the API limit. Open “Sharing details, terms & privacy” to review the preview.

## Translating the widget

The [interface phrases](docassemble/AskLIT/data/questions/strings.yml) are
Docassemble `template` blocks, including the default footer, button labels,
screen-reader text, privacy notice, confirmation prompt and error messages.
Use [Docassemble translations](https://docassemble.org/docs/language.html)
and load your translation file before including the widget.

```yaml
translations:
  - interview-es.xlf
---
include:
  - docassemble.AskLIT:asklit.yml
```

Preserve `{days}` in the multi-day retention message. The one-day message
has its own template. Omit `footer` from the settings to use the translated
`asklit_chat_footer` template. A custom `footer` replaces that template.

The launch button is available immediately in English. On non-English pages,
Docassemble supplies fresh launcher phrases without blocking the button. Opening
the panel or switching languages loads all labels through the screen action.
The chat, draft and sharing choice survive a language switch. Existing
messages, author-supplied content and linked policy pages retain their
own languages.

## Data flow and privacy

- The include enables [send question data](https://docassemble.org/docs/initial.html).
  The adapter waits until the user first opens chat to request settings and
  previous answers. On opening and each subsequent [daPageLoad](https://docassemble.org/docs/functions.html#daPageLoad),
  one read-only Docassemble action resolves the configured variables. It never
  requests the entire session dictionary. Selected answers are available to
  the interview page even when external sharing is off.
- The preview includes explanatory text from Assembly Line `collapse_template`,
  Bootstrap accordion items, HTML `details` and the Docassemble question help
  button, even when closed. Panels with form fields are skipped. Help and
  subquestion text share a 3,000-character limit. Rendered help can contain
  names or other answers. Set `include_help: False` to exclude those panels,
  or use `safe_question` to replace all question text and omit fields and help.
- Only sending a chat message with sharing enabled attaches the current
  snapshot to an AskLIT request. It includes the question ID, language,
  plain question and explanatory text, field labels, types and choice labels.
  The adapter excludes field defaults, live input values, uploads, inactive
  fields and raw session IDs. By default, the preview follows visible show-if
  labels without sending their choices or values. A label can reveal which
  answer triggered it, even before submission. Set `visible_conditional_labels: False`
  where that inference would be sensitive. Rendered text and choices can still contain personal details.
  Use safe wording for sensitive screens, for example

  ```yaml
  screens:
    account:
      safe_question: Enter the account information from your statement.
      answers: {}
  ```

- AskLIT can use the question for knowledge retrieval. The snapshot goes to
  the model for this turn. Chat messages and replies can include those facts
  after sharing is switched off. Clear chat to delete the AskLIT conversation.
  The widget links to `/terms` and `/privacy` on your AskLIT server.
  Custom hosts default to a general notice and omit the retention period
  unless configured. Only LIT Lab deployments with the same policies should
  opt into the Suffolk disclosure with `lit_lab_policy: True`.
  Verify that the server matches the disclosure about training and storage
  and check your AI provider’s retention policy before use.
- Docassemble Redis stores the conversation ID, secret bearer token and
  sharing choice for the configured period after saving (default seven days), scoped to the interview file,
  session, signed-in user and bot settings. AskLIT can expire the chat earlier.
  A participant can turn off sharing before the first message. In a default-on
  interview, a separate Redis flag preserves that choice after Clear chat or
  connection expiry. The flag contains only `1` under a hashed scope, has no
  automatic expiry and is removed when the participant re-enables sharing.
  It holds no answers, conversation ID or token. With explicit opt-in, clearing
  always turns sharing off. Leaving or restarting
  the interview does not delete an existing AskLIT conversation.
  Resuming the same interview as the same user restores text history on open.
  Anonymous participants sharing the same session can share chat access.
  Signing in changes scope. Multiple tabs do not sync live. Reload if another
  tab has created or cleared a chat and the widget reports a change. Avoid shared
  sessions with confidential answers. Screen mappings control presentation,
  not access rights. A participant can request a different configured screen.
- This integration targets public text Q&A. Password unlock, voice, file
  upload, interactive tools and restored source links are outside this widget.

See the [estate planning performance results](benchmarks/README.md) for navigation timings and response sizes.

## Development

The reusable widget is vendored from AskLIT’s
`asklit/hosted/static/asklit-widget.js` so the interview loads local scripts.
Copy that file unchanged into `docassemble/AskLIT/data/static/` when updating.
The Docassemble-specific code lives in `adapter.js`, `bridge.py` and `asklit.yml`.

Run `python -m build` to produce the distribution. For the browser tests,
install this package on a local Docassemble test server and leave the demo’s
placeholder ID unchanged. The test intercepts the AskLIT API by default.

```sh
python -m pip install pytest playwright pyyaml
python -m playwright install chromium
DOCASSEMBLE_TEST_ORIGIN=http://localhost python -m pytest tests
```

To exercise a local AskLIT test backend, set `ASKLIT_TEST_ORIGIN` to its
origin and `ASKLIT_TEST_DEMO` to a copy of the demo configured with that origin
and a test bot. Use a fake completion returning `Grounded answer`.
