"""Behavioral regressions: persistence, isolation, and memory provenance."""
import json
from pathlib import Path
import sys

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.main import create_app
from app.providers import OpenAIProvider, ProviderError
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


def test_similar_memories_survive_and_only_selected_id_changes(client):
    path = "/api/profiles/lin/memories"
    first = send(client, "请记住：我的第一盆盆栽叫小绿。").json()["saved_memories"][0]
    second = send(client, "请记住：我的第二盆盆栽叫小红。").json()["saved_memories"][0]
    assert client.get(path).json() == [first, second]
    assert client.put(f"{path}/{first['id']}", json={"content": second["content"]}).status_code == 409
    edited = client.put(f"{path}/{first['id']}", json={"content": "第一盆盆栽叫青青。"}).json()
    assert edited["source_message_id"] == first["source_message_id"]
    assert client.get(path).json() == [edited, second]
    assert client.delete(f"{path}/{first['id']}").is_success
    assert client.get(path).json() == [second]


def test_explicit_save_rejects_blank_and_keeps_original_on_repeat(client):
    assert send(client, "请记住：   ").status_code == 422
    entry = send(client, "请记住：喝茶不加糖。").json()["saved_memories"][0]
    duplicate = send(client, "请记住: 喝茶不加糖。").json()
    assert duplicate["saved_memories"] == []
    assert duplicate["sources"] == [entry]
    assert client.get("/api/profiles/lin/memories").json() == [entry]


def test_history_with_memory_sources_requires_matching_profile(client):
    sid = session(client)
    send(client, "请记住：周四学陶艺。", session_id=sid)
    path = f"/api/sessions/{sid}/messages"
    assert client.get(path, params={"profile_id": "zhou"}).status_code == 404
    assert client.get(path, params={"profile_id": "lin"}).json()[-1]["sources"]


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
        messages = client.get(f"/api/sessions/{sid}/messages?profile_id=lin").json()
        assert any(m["id"] == entry["source_message_id"] and m["role"] == "user" for m in messages)
    with TestClient(create_app(db_path=path, provider="offline")) as restarted:
        assert restarted.get("/api/profiles/lin/memories").json()[0]["id"] == entry["id"]


def test_session_message_history_does_not_mix_threads(client):
    first, second = session(client), session(client)
    send(client, "这是第一段聊天。", session_id=first)
    assert len(client.get(f"/api/sessions/{first}/messages?profile_id=lin").json()) >= 2
    assert client.get(f"/api/sessions/{second}/messages?profile_id=lin").json() == []


@pytest.fixture
def recorded_model(monkeypatch):
    requests = []

    def capture(transport, request):
        requests.append(json.loads(request.content)["messages"])
        return httpx.Response(200, json={"choices": [{"message": {"content": "散步或拍照。"}}]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", capture)
    model = OpenAIProvider("https://model.invalid/v1", "test-key", "test-model")
    return model, requests


def test_model_request_includes_both_sides_of_only_the_current_chat(tmp_path, recorded_model):
    model, requests = recorded_model
    with TestClient(create_app(tmp_path / "chat.sqlite3", model)) as client:
        sid = session(client)
        send(client, "周六做什么？", session_id=sid)
        send(client, "第二个怎么安排？", session_id=sid)
        send(client, "第二个怎么安排？", session_id=session(client))

    assert requests[1][1:] == [
        {"role": "user", "content": "周六做什么？"},
        {"role": "assistant", "content": "散步或拍照。"},
        {"role": "user", "content": "第二个怎么安排？"},
    ]
    assert requests[2][1:] == [{"role": "user", "content": "第二个怎么安排？"}]


def test_only_changed_profile_resets_context_and_reaches_next_turn(tmp_path, recorded_model):
    model, requests = recorded_model
    with TestClient(create_app(tmp_path / "profile.sqlite3", model)) as client:
        sid = session(client)
        original = next(p for p in client.get("/api/profiles").json() if p["id"] == "lin")
        send(client, "刚才在练琴。", session_id=sid)
        assert client.put("/api/profiles/lin", json=original).is_success
        send(client, "刚才在做什么？", session_id=sid)
        assert requests[-1][1]["content"] == "刚才在练琴。"
        changes = dict(name="沈阿姨", interests=["摄影"], style="请用一句话。", family_background="")
        assert client.put("/api/profiles/lin", json=changes).json() == dict(id="lin", **changes)
        send(client, "有什么建议？", session_id=sid)
        system, question = requests[-1]
        assert all(value in system["content"] for value in ("沈阿姨", "摄影", "请用一句话。"))
        assert original["family_background"] not in system["content"]
        assert question["content"] == "有什么建议？"


def test_profile_memory_and_followup_survive_a_generic_comparison(tmp_path, recorded_model):
    model, requests = recorded_model
    with TestClient(create_app(tmp_path / "integrated.sqlite3", model)) as client:
        data = dict(name="何阿姨", interests=["摄影"], style="三条建议", family_background="")
        assert client.put("/api/profiles/lin", json=data).is_success
        send(client, "请记住：我的相机叫白帆。")
        sid = session(client)
        send(client, "周末去哪儿？", session_id=sid)
        comparison = client.post("/api/chat", json=dict(profile_id="lin", session_id=sid,
                                 message="只用通用方式回答", generic=True)).json()
        assert comparison["generic"] and not comparison["sources"]
        assert len(requests[-1]) == 2
        for fact in ["何阿姨", "摄影", "白帆"]:
            assert fact not in requests[-1][0]["content"]
        send(client, "带什么好？", session_id=sid)
        prompt, *chat = requests[-1]
        assert all(fact in prompt["content"] for fact in ("何阿姨", "摄影", "三条建议", "白帆"))
        assert [m["content"] for m in chat] == ["周末去哪儿？", "散步或拍照。", "带什么好？"]
        transcript = client.get(f"/api/sessions/{sid}/messages?profile_id=lin").json()
        assert [m["generic"] for m in transcript] == [False, False, True, True, False, False]


def test_model_outage_prompts_retry_without_saving_a_turn(tmp_path, monkeypatch):
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda self, req: httpx.Response(503))
    model = OpenAIProvider("https://model.invalid/v1", "test-key", "test-model")
    with TestClient(create_app(tmp_path / "outage.sqlite3", model)) as client:
        sid = session(client)
        response = send(client, "周六做什么？", session_id=sid)
        assert response.status_code == 502
        assert "稍后重试" in response.json()["detail"]
        assert client.get(f"/api/sessions/{sid}/messages?profile_id=lin").json() == []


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
        assert client.get(f"/api/sessions/{sid}/messages?profile_id=lin").json() == []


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
        assert recall["provider"] == "inspection-test"
        assert provider.calls[-1]["message"] == "我给新种的盆栽取了什么名字？"
        assert "小绿" in provider.calls[-1]["memories"][0]["content"]


def test_gateway_envelope_never_becomes_a_fact_or_blocks_reset(client, monkeypatch):
    monkeypatch.setenv("BRIDGE_API_KEY", "test-key")
    monkeypatch.setenv("WEIXIN_PROFILE_ID", "lin")
    assert client.get("/api/health").json()["weixin_profile_id"] == "lin"

    def post(text):
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer test-key"},
            json={"messages": [{"role": "user", "content": text},
                               {"role": "user", "content": "OpenClaw runtime context:\nTest"}]})
        assert response.is_success
        return response.json()["choices"][0]["message"]["content"]

    stamp = "[Thu 2026-12-17 14:32 GMT+8] "
    prefix = 'Sender: ⟦openclaw:ctx⟧\n```json\n{"id":"private"}\n```\n\n'
    suffix = "\n\nRuntime: agent=main | session=test | host=private | repo=/local"
    reply = post(prefix + stamp + "请记住：我爱拼图。" + suffix)
    assert "private" not in reply
    assert "已经开启" in post(stamp + "新会话")
    post(stamp + "请记住:我爱摄影。")
    items = client.get("/api/profiles/lin/memories").json()
    assert {m["content"] for m in items} == {"我爱拼图。", "我爱摄影。"}
    assert len({m["source_session_id"] for m in items}) == 2
    post(stamp + "举个例子，‘请记住：我爱阅读’是什么意思？")
    assert client.get("/api/profiles/lin/memories").json() == items


def test_model_settings_probe_and_persist_only_on_success(tmp_path, monkeypatch):
    from dotenv import dotenv_values
    env = tmp_path / '.env'
    env.write_text('BRIDGE_API_KEY=keep-this\n')
    monkeypatch.setenv('MODEL_API_KEY', '')
    c = TestClient(create_app(tmp_path/'demo.db', 'offline', env_file=env))
    candidate = dict(online=True, endpoint='https://demo.example/v1', model='model-a', key='private-value')
    calls = []

    def probe(self, profile, memories, history, message, generic):
        calls.append(self.model)
        assert generic and not profile and not memories and not history
        if self.model == 'missing':
            raise ProviderError('模型不存在')
        return '收到'

    monkeypatch.setattr(OpenAIProvider, 'reply', probe)
    assert c.put('/api/settings', json=candidate, headers={'Origin':'https://external.example'}).status_code == 403
    response = c.put('/api/settings', json=candidate)
    assert response.json()['live_model'] and 'private-value' not in response.text
    assert 'private-value' not in c.get('/api/settings').text
    assert env.stat().st_mode & 0o777 == 0o600
    assert dotenv_values(env)['BRIDGE_API_KEY'] == 'keep-this'
    saved = env.read_bytes()
    candidate['key'] = ''
    for url in ['https://other.example/v1', 'http://demo.example/v1', 'https://demo.example/v1?foo=1']:
        assert c.put('/api/settings', json={**candidate,'endpoint':url}).status_code == 422
    assert c.put('/api/settings', json={**candidate,'model':'missing'}).status_code == 502
    assert env.read_bytes() == saved and c.get('/api/health').json()['model'] == 'model-a'
    assert c.put('/api/settings', json={'online':False}).json()['provider'] == 'offline'
    assert c.put('/api/settings', json=candidate).json()['provider'] == 'openai'
    assert dotenv_values(env)['MODEL_API_KEY'] == 'private-value'
    assert calls == ['model-a', 'missing', 'model-a']
