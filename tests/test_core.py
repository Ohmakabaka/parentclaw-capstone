"""Behavioral regressions: persistence, isolation, and memory provenance."""
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.main import create_app
from app.providers import ProviderError
from tests.run_acceptance import run_suite


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(db_path=tmp_path / "test.sqlite3", provider="offline")) as c:
        yield c


def session(client, profile_id="lin"):
    response = client.post("/api/sessions", json={"profile_id": profile_id})
    assert response.is_success
    return response.json()["id"]


def send(client, message, profile_id="lin", session_id=None):
    return client.post("/api/chat", json={"profile_id": profile_id,
        "session_id": session_id or session(client, profile_id), "message": message})


def test_ten_web_acceptance_cases(tmp_path):
    report = run_suite(tmp_path / "evidence", provider="offline")
    failures = [(c["id"], c["actual"]) for c in report["cases"][:10] if c["status"] != "PASS"]
    assert not failures, failures


def test_memory_cannot_be_edited_or_deleted_through_other_profile(client):
    send(client, "请记住：我给新种的盆栽取名叫小绿。")
    memory = client.get("/api/profiles/lin/memories").json()[0]
    mid = memory["id"]
    assert client.put(f"/api/profiles/zhou/memories/{mid}", json={"content": "错误改动"}).status_code in (403, 404)
    assert client.delete(f"/api/profiles/chen/memories/{mid}").status_code in (403, 404)
    assert client.get("/api/profiles/lin/memories").json()[0]["content"] == memory["content"]


def test_ordinary_chat_is_not_saved_as_long_term_memory(client):
    response = send(client, "今天阳光很好，我想出去走走。")
    assert response.is_success
    assert client.get("/api/profiles/lin/memories").json() == []


def test_empty_message_is_rejected_without_creating_memory(client):
    response = send(client, "   ")
    assert response.status_code in (400, 422)
    assert client.get("/api/profiles/lin/memories").json() == []


def test_unknown_profile_cannot_create_session(client):
    assert client.post("/api/sessions", json={"profile_id": "missing"}).status_code in (400, 404, 422)


def test_memory_has_message_source_and_survives_new_app(tmp_path):
    path = tmp_path / "persist.sqlite3"
    with TestClient(create_app(db_path=path, provider="offline")) as client:
        sid = session(client)
        response = send(client, "请记住：我每周三学习书法。", session_id=sid)
        assert response.is_success
        entry = client.get("/api/profiles/lin/memories").json()[0]
        messages = client.get(f"/api/sessions/{sid}/messages").json()
        assert any(m["id"] == entry["source_message_id"] and m["role"] == "user" for m in messages)
    with TestClient(create_app(db_path=path, provider="offline")) as restarted:
        assert restarted.get("/api/profiles/lin/memories").json()[0]["id"] == entry["id"]


def test_session_message_history_does_not_mix_threads(client):
    first, second = session(client), session(client)
    send(client, "这是第一段聊天。", session_id=first)
    assert len(client.get(f"/api/sessions/{first}/messages").json()) >= 2
    assert client.get(f"/api/sessions/{second}/messages").json() == []


def test_provider_failure_is_an_error_not_a_successful_offline_reply(tmp_path):
    class UnavailableProvider:
        name = "unavailable-test"
        model = "test"
        live = False

        def reply(self, *args, **kwargs):
            raise ProviderError("测试模型不可用")

    with TestClient(create_app(db_path=tmp_path / "error.sqlite3", provider=UnavailableProvider())) as client:
        sid = session(client)
        response = send(client, "你好", session_id=sid)
        assert response.status_code == 502
        assert client.get(f"/api/sessions/{sid}/messages").json() == []


def test_edit_and_delete_remove_stale_context_from_model_input(tmp_path):
    class InspectProvider:
        name = "inspection-test"
        model = "test"
        live = False
        calls = []

        def reply(self, profile, memories, history, message, generic=False):
            self.calls.append({"memories": memories, "history": history})
            return "测试回复"

    provider = InspectProvider()
    with TestClient(create_app(db_path=tmp_path / "context.sqlite3", provider=provider)) as client:
        sid = session(client)
        send(client, "请记住：我家养了一只叫豆豆的小猫。", session_id=sid)
        send(client, "说说我的宠物", session_id=sid)
        entry = client.get("/api/profiles/lin/memories").json()[0]
        assert "豆豆" in provider.calls[-1]["memories"][0]["content"]
        client.put(f"/api/profiles/lin/memories/{entry['id']}", json={"content": "我家养了一只叫团团的小猫。"})
        send(client, "说说我的宠物", session_id=sid)
        assert "团团" in provider.calls[-1]["memories"][0]["content"]
        assert not provider.calls[-1]["history"]
        client.delete(f"/api/profiles/lin/memories/{entry['id']}")
        send(client, "说说我的宠物", session_id=sid)
        assert not provider.calls[-1]["memories"]
        assert not provider.calls[-1]["history"]


def test_openclaw_bridge_requires_token_and_shares_web_memory(client, monkeypatch):
    monkeypatch.setenv("BRIDGE_API_KEY", "local-test-token")
    monkeypatch.setenv("WEIXIN_PROFILE_ID", "lin")
    body = {"model": "parentclaw", "messages": [
        {"role": "user", "content": "请记住：我给新种的盆栽取名叫小绿。"},
        {"role": "user", "content": "OpenClaw runtime context: local test environment"},
    ]}
    assert client.post("/v1/chat/completions", json=body).status_code == 401
    headers = {"Authorization": "Bearer local-test-token"}
    response = client.post("/v1/chat/completions", json=body, headers=headers)
    assert response.is_success
    assert "小绿" in response.json()["choices"][0]["message"]["content"]
    assert "小绿" in client.get("/api/profiles/lin/memories").json()[0]["content"]
    body["messages"][0]["content"] = "/new"
    assert client.post("/v1/chat/completions", json=body, headers=headers).is_success
    body["messages"][0]["content"] = "我给新种的盆栽取了什么名字？"
    body["stream"] = True
    streamed = client.post("/v1/chat/completions", json=body, headers=headers)
    assert "text/event-stream" in streamed.headers["content-type"]
    assert "小绿" in streamed.text and "data: [DONE]" in streamed.text


def test_nonlocal_browser_origin_cannot_write_profile(client):
    profile = client.get("/api/profiles").json()[0]
    response = client.put("/api/profiles/lin", json=profile, headers={"Origin": "https://unrelated.example"})
    assert response.status_code == 403


def test_generic_mode_does_not_reuse_personalized_history(tmp_path):
    class InspectProvider:
        name = "inspection-test"
        model = "test"
        live = False
        calls = []

        def reply(self, profile, memories, history, message, generic=False):
            self.calls.append({"memories": memories, "history": history, "generic": generic})
            return "测试回复"

    provider = InspectProvider()
    with TestClient(create_app(db_path=tmp_path / "generic.sqlite3", provider=provider)) as client:
        sid = session(client)
        send(client, "请记住：我家养了一只叫豆豆的小猫。", session_id=sid)
        send(client, "说说我的兴趣", session_id=sid)
        response = client.post("/api/chat", json={"profile_id": "lin", "session_id": sid,
            "message": "我今天有一小段空闲时间，你有什么建议？", "generic": True})
        assert response.is_success
        assert provider.calls[-1] == {"memories": [], "history": [], "generic": True}


def test_gardening_question_is_not_misrouted_as_name_recall(tmp_path):
    class InspectProvider:
        name = "inspection-test"
        model = "test"
        live = False
        calls = []

        def reply(self, profile, memories, history, message, generic=False):
            self.calls.append({"message": message, "memories": memories})
            return "这是园艺问题，已交给模型处理。"

    provider = InspectProvider()
    with TestClient(create_app(db_path=tmp_path / "routing.sqlite3", provider=provider)) as client:
        send(client, "请记住：我给新种的盆栽取名叫小绿。")
        question = "我新种的盆栽需要什么肥料？"
        response = send(client, question).json()
        assert response["provider"] == "inspection-test"
        assert provider.calls[-1]["message"] == question
        assert "小绿" in provider.calls[-1]["memories"][0]["content"]
        assert "取名叫" not in response["reply"]
        recall = send(client, "我给新种的盆栽取了什么名字？").json()
        assert recall["provider"] == "memory" and "小绿" in recall["reply"]
