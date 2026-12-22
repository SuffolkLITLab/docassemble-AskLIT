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


def _scope(config):
    context = current_context()
    settings = _settings(config)
    # Keep the pre-0.1.6 Redis key for interviews that omit consent so an
    # upgrade preserves existing chats and saved opt-outs.
    if "consent" not in config:
        settings["consent"] = "opt-in"
    parts = [context.filename, context.session, user_info().id, settings]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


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
    saved = None if current_scope == scope else DARedis().get("asklit:" + scope)
    options = (config.get("screens") or {}).get(str(screen)) or {}
    return {
        **_settings(config),
        "scope": scope,
        "footer": config.get("footer", footer),
        "strings": strings,
        "retentionDays": config.get("retention_days"),
        "litLabPolicy": config.get("lit_lab_policy"),
        "session": json.loads(saved) if saved else None,
        "interview": config.get("interview", ""),
        "jurisdiction": config.get("jurisdiction", ""),
        "includeHelp": options.get("include_help", config.get("include_help", True)) is True,
        "visibleConditionalLabels": options.get(
            "visible_conditional_labels", config.get("visible_conditional_labels", True)
        ) is True,
        "safeQuestion": options.get("safe_question"),
        "guidance": options.get("guidance", ""),
        "answers": _answers(options.get("answers", config.get("answers", {}))),
    }


def asklit_store(config, scope, chat, previous_id=None):
    if scope != _scope(config):
        return {"ok": False}
    redis = DARedis()
    key = "asklit:" + scope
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
        return {"ok": True}

    return redis.transaction(save, key, value_from_callable=True)
