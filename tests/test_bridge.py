"""Exercise session migration and credential expiry independently of the UI."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


class Store(dict):
    def transaction(self, callback, *keys, value_from_callable=False):
        assert value_from_callable
        return callback(self)

    def multi(self):
        pass

    def exists(self, key):
        return key in self

    def rename(self, source, dest):
        self[dest] = self.pop(source)

    def set(self, key, value, **kwargs):
        self[key] = value

    def setex(self, key, seconds, value):
        assert seconds == 7 * 86400
        self[key] = value

    def delete(self, key):
        self.pop(key, None)


@pytest.fixture
def bridge(monkeypatch):
    store = Store()
    util = SimpleNamespace(
        DARedis=lambda: store,
        current_context=lambda: SimpleNamespace(filename="test.yml", session="demo"),
        user_info=lambda: SimpleNamespace(id=1),
        defined=lambda _: False,
        value=lambda _: None,
    )
    monkeypatch.setitem(sys.modules, "docassemble.base.util", util)
    path = Path(__file__).resolve().parents[1] / "docassemble/AskLIT/bridge.py"
    spec = importlib.util.spec_from_file_location("bridge", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_expiring_connection_preserves_only_opt_out(bridge):
    config = {"bot_id": "test"}
    scope = bridge._scope(config)
    store = bridge.DARedis()
    chat = {"id": "a" * 32, "token": "b" * 43, "share": False}
    assert bridge.asklit_store(config, scope, chat)["ok"]
    store.delete("asklit:" + scope)
    assert list(store.values()) == ["1"]
    assert bridge._read_session(config, scope) == {"share": False}
    assert bridge.asklit_store(config, scope, {"share": True})["ok"]
    store.delete("asklit:" + scope)
    assert bridge._read_session(config, scope) is None


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("shared", [True, False])
def test_only_one_mode_can_claim_a_legacy_connection(bridge, explicit, shared):
    default = {"bot_id": "test"}
    opt_in = dict(default, consent="opt-in")
    notice = dict(default, consent="notice")
    scopes = {bridge._scope(c) for c in (default, opt_in, notice)}
    assert len(scopes) == 3
    config, other = (opt_in, default) if explicit else (default, opt_in)
    store = bridge.DARedis()
    legacy = "asklit:" + bridge._scope(default, legacy=True)
    chat = {"id": "a" * 32, "token": "b" * 43, "share": shared}
    store[legacy] = json.dumps(chat)
    scope = bridge._scope(config)
    for _ in range(2):
        assert bridge._read_session(config, scope) == dict(
            chat, share=shared and not explicit
        )
    assert legacy not in store
    assert bridge._read_session(other, bridge._scope(other)) is None
    assert not bridge.asklit_store(other, scope, chat)["ok"]
    store.delete("asklit:" + scope)
    if not shared and not explicit:
        assert bridge._read_session(config, scope) == {"share": False}
