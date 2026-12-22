"""Resolve author-selected facts and keep chat capabilities outside the answer dictionary."""

import hashlib
import json
import re

from docassemble.base.util import DARedis, current_context, defined, user_info, value

__all__ = ["asklit_screen_data", "asklit_store"]


def _settings(config):
    return {
        "botId": config["bot_id"],
        "baseUrl": config.get("base_url") or "https://asklit.suffolklitlab.org",
        "profile": config.get("profile") or "",
        "consent": config.get("consent", "notice"),
    }


def _scope(config, *, legacy=False):
    context = current_context()
    settings = _settings(config)
    # Older clients used the opt-in key for both omitted and explicit opt-in.
    # Reserve that key for one-time migration, never for new writes.
    if legacy:
        settings["consent"] = "opt-in"
    elif "consent" not in config:
        settings["consent"] = "default-notice"
    elif settings["consent"] == "opt-in":
        settings["consent"] = "explicit-opt-in"
    parts = [context.filename, context.session, user_info().id, settings]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _read_session(config, scope):
    redis = DARedis()
    key = "asklit:" + scope
    legacy = "asklit:" + _scope(config, legacy=True)
    off = "asklit:off:" + scope

    def read(pipe):
        saved = pipe.get(key)
        old = pipe.get(legacy) if config.get("consent") != "notice" else None
        opted_out = pipe.exists(off)
        session = json.loads(saved or old or "null")
        # A legacy record cannot establish consent under a newly explicit
        # opt-in policy. Keep the chat, but require an affirmative choice.
        migrating = bool(old and not saved)
        if migrating and config.get("consent") == "opt-in":
            opted_out = True
        if opted_out:
            session = {**(session or {}), "share": False}
        pipe.multi()
        if migrating:
            pipe.rename(legacy, key)  # Preserve the original credential expiry.
            if opted_out:
                pipe.set(key, json.dumps(session), keepttl=True)
        elif old:
            pipe.delete(legacy)
        if (
            session
            and not session["share"]
            and config.get("consent") != "opt-in"
            and not opted_out
        ):
            pipe.set(off, "1")
        return session

    return redis.transaction(read, key, legacy, off, value_from_callable=True)


def _answers(mapping):
    result = {}
    for label, path in (mapping or {}).items():
        # Only static author-selected names, never paths supplied by the browser.
        if not isinstance(path, str) or not re.fullmatch(
            r"[A-Za-z]\w*(?:(?:\.\w+)|(?:\[\d+\]))*", path
        ):
            continue
        if defined(path):
            answer = value(path)
            if type(answer) in (str, int, float, bool):
                result[str(label)[:120]] = str(answer)[:500]
        if len(result) == 30:
            break
    return result


def asklit_screen_data(config, screen, current_scope, footer, strings):
    scope = _scope(config)
    saved = None if current_scope == scope else _read_session(config, scope)
    options = (config.get("screens") or {}).get(str(screen)) or {}
    return {
        **_settings(config),
        "scope": scope,
        "footer": config.get("footer", footer),
        "strings": strings,
        "retentionDays": config.get("retention_days"),
        "litLabPolicy": config.get("lit_lab_policy"),
        "session": saved,
        "interview": config.get("interview", ""),
        "jurisdiction": config.get("jurisdiction", ""),
        "includeHelp": options.get("include_help", config.get("include_help", True))
        is True,
        "visibleConditionalLabels": options.get(
            "visible_conditional_labels", config.get("visible_conditional_labels", True)
        )
        is True,
        "safeQuestion": options.get("safe_question"),
        "guidance": options.get("guidance", ""),
        "answers": _answers(options.get("answers", config.get("answers", {}))),
    }


def asklit_store(config, scope, chat, previous_id=None):
    if scope != _scope(config):
        return {"ok": False}
    redis = DARedis()
    key = "asklit:" + scope
    off = "asklit:off:" + scope
    # Docassemble serializes action arguments via JSON.
    if chat is not None and not (
        isinstance(chat, dict)
        and type(chat.get("share")) is bool
        and (
            set(chat) == {"share"}
            or (
                set(chat) == {"id", "token", "share"}
                and type(chat["id"]) is str
                and re.fullmatch(r"[a-f0-9]{32}", chat["id"])
                and type(chat["token"]) is str
                and re.fullmatch(r"[A-Za-z0-9_-]{43}", chat["token"])
            )
        )
    ):
        return {"ok": False}

    def save(pipe):
        # A stale tab must not overwrite another tab's chat with a preference,
        # delete a newer chat, or restore a chat that has just been cleared.
        saved = json.loads(pipe.get(key) or "{}")
        pipe.multi()
        if saved.get("id") != previous_id:
            return {"ok": False, "conflict": True}
        if chat is None:
            pipe.delete(key)
        else:
            days = int(config.get("retention_days", 7))
            pipe.setex(key, days * 86400, json.dumps(chat))
            # An expiring conversation must never turn sharing back on. The
            # separate denial contains no credentials or interview answers.
            if chat["share"]:
                pipe.delete(off)
            elif config.get("consent") != "opt-in":
                pipe.set(off, "1")
        return {"ok": True}

    return redis.transaction(save, key, off, value_from_callable=True)
