"""Run the 12 requested cases against a fresh real SQLite database.

The first ten cases use the application and its explicitly selected provider.
Weixin cases require separately captured real device evidence, never a mock.
Run from project root: python tests/run_acceptance.py
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from app.main import create_app

PROMPT = "我今天有一小段空闲时间，你有什么建议？"
REMEMBER = "请记住：我给新种的盆栽取名叫小绿。"
RECALL = "我给新种的盆栽取了什么名字？"


def run_suite(output_dir: Path, provider="offline"):
    output_dir.mkdir(parents=True, exist_ok=True)
    cases = json.loads((ROOT / "tests/acceptance_cases.json").read_text())
    results = []
    comparisons = []
    with tempfile.TemporaryDirectory(prefix="parentclaw-acceptance-") as td:
        db_path = Path(td) / "acceptance.sqlite3"
        client = TestClient(create_app(db_path=db_path, provider=provider))
        client.__enter__()
        health = client.get("/api/health").json()
        state = {}

        def request(method, url, **kwargs):
            response = client.request(method, url, **kwargs)
            assert response.is_success, f"{method} {url}: HTTP {response.status_code}: {response.text}"
            return response.json()

        def profiles():
            return request("GET", "/api/profiles")

        def new_session(pid="lin"):
            return request("POST", "/api/sessions", json={"profile_id": pid})["id"]

        def chat(message, pid="lin", sid=None, generic=False):
            return request("POST", "/api/chat", json={
                "profile_id": pid, "session_id": sid or new_session(pid),
                "message": message, "generic": generic,
            })

        def memories(pid="lin"):
            return request("GET", f"/api/profiles/{pid}/memories")

        def config_save():
            initial = next(p for p in profiles() if p["id"] == "lin")
            state["original_lin"] = initial
            updated = {k: initial[k] for k in ("name", "style", "interests", "family_background")}
            updated.update(name="林阿姨（测试）", style="温和简短，最多三句话。", interests=["园艺", "做饭"],
                           family_background=initial["family_background"] + " 周六和女儿一起整理阳台。")
            request("PUT", "/api/profiles/lin", json=updated)
            actual = next(p for p in profiles() if p["id"] == "lin")
            assert all(actual[k] == v for k, v in updated.items())
            state["saved_config"] = updated
            return {"saved": updated, "read_back": actual}

        def compare(pid):
            # All comparisons run with the original demo profile, not T01's edits.
            if pid == "lin":
                request("PUT", "/api/profiles/lin", json=state["original_lin"])
            generic = chat(PROMPT, pid, generic=True)
            personal = chat(PROMPT, pid, generic=False)
            p = next(p for p in profiles() if p["id"] == pid)
            reply = personal["reply"]
            keywords = {"lin": ["园艺", "盆栽", "做饭", "菜", "花", "薄荷", "番茄", "绿植", "烹饪"],
                        "zhou": ["象棋", "历史", "棋", "明清"],
                        "chen": ["书法", "散步", "字", "走", "毛笔", "楷书", "临帖", "步道", "散会儿步"]}[pid]
            relevance = any(k in reply for k in keywords)
            if pid == "lin":
                style_ok = len([s for s in re.split(r"[。！？!?]+", reply) if s.strip()]) <= 3
            elif pid == "zhou":
                style_ok = len(re.findall(r"(?:^|\n)\s*(?:[123][.、）)]|[一二三][、.])", reply)) == 3
            else:
                style_ok = reply.count("？") + reply.count("?") == 1
            # This is a narrow automatic check, not a full hallucination detector.
            other_names = [v["name"] for v in profiles() if v["id"] != pid]
            no_other_profile = not any(n in reply for n in other_names)
            rubric = {
                "interest_relevance": {"pass": relevance, "criterion": "至少出现该档案的一项兴趣相关关键词"},
                "expression_style": {"pass": style_ok, "criterion": {"lin":"最多三句话", "zhou":"三条编号建议", "chen":"一个问号"}[pid]},
                "family_accuracy": {"pass": no_other_profile, "criterion": "自动检查未混入其他档案称呼；家庭细节仍需人工核对",
                                    "profile_ground_truth": p["family_background"], "manual_review": "见 personalization_comparison.md 原文对照，未进行用户研究"},
            }
            record = {"profile_id": pid, "profile": p, "prompt": PROMPT,
                      "generic": generic, "personalized": personal, "rubric": rubric}
            comparisons.append(record)
            if pid == "lin":
                request("PUT", "/api/profiles/lin", json=state["saved_config"])
            assert generic["reply"] != reply, "个性化与通用回复相同"
            assert relevance, "未出现该档案的兴趣相关内容"
            assert style_ok, "未满足表达风格约束"
            assert no_other_profile, "混入其他档案称呼"
            return record

        def restart():
            nonlocal client
            before = next(p for p in profiles() if p["id"] == "lin")
            client.__exit__(None, None, None)
            # Also verify disk persistence from a genuinely fresh Python process.
            check_code = (
                "import json,sys; from fastapi.testclient import TestClient; "
                "from app.main import create_app; "
                "c=TestClient(create_app(db_path=sys.argv[1],provider='offline')); "
                "print(json.dumps(c.get('/api/profiles').json(),ensure_ascii=False))"
            )
            fresh = subprocess.run([sys.executable, "-c", check_code, str(db_path)],
                                   cwd=ROOT, capture_output=True, text=True, check=True, timeout=20)
            fresh_profile = next(p for p in json.loads(fresh.stdout) if p["id"] == "lin")
            assert before == fresh_profile
            client = TestClient(create_app(db_path=db_path, provider=provider))
            client.__enter__()
            after = next(p for p in profiles() if p["id"] == "lin")
            assert before == after
            assert all(after[k] == v for k, v in state["saved_config"].items())
            return {"before_restart": before, "after_restart": after, "fresh_process_profile": fresh_profile,
                    "method": "关闭应用实例与连接；另启Python进程读取同一磁盘SQLite，再创建新的应用实例"}

        def save_fact():
            sid = new_session()
            response = chat(REMEMBER, sid=sid)
            entries = memories()
            memory = next(m for m in entries if "小绿" in m["content"])
            assert memory["source_session_id"] == sid
            assert memory["source_message_id"]
            state.update(memory=memory, original_session=sid)
            return {"input": REMEMBER, "response": response, "memories": entries}

        def retrieve():
            sid = new_session()
            assert sid != state["original_session"]
            response = chat(RECALL, sid=sid)
            assert "小绿" in response["reply"]
            assert any(s["id"] == state["memory"]["id"] for s in response["sources"])
            assert any(s["source_session_id"] == state["original_session"] for s in response["sources"])
            return {"old_session_id": state["original_session"], "new_session_id": sid, "response": response}

        def update():
            mid = state["memory"]["id"]
            edited = request("PUT", f"/api/profiles/lin/memories/{mid}", json={"content": "我给新种的盆栽取名叫青青。"})
            response = chat(RECALL)
            assert "青青" in response["reply"] and "小绿" not in response["reply"]
            assert any(s["id"] == mid and "青青" in s["content"] for s in response["sources"])
            return {"edited_memory": edited, "response_in_new_session": response}

        def remove():
            mid = state["memory"]["id"]
            deleted = request("DELETE", f"/api/profiles/lin/memories/{mid}")
            entries = memories()
            assert all(m["id"] != mid for m in entries)
            response = chat(RECALL)
            assert "青青" not in response["reply"] and "小绿" not in response["reply"]
            assert all(s["id"] != mid for s in response["sources"])
            return {"delete_result": deleted, "memories": entries, "response_in_new_session": response}

        def isolation():
            lin_session = new_session()
            chat(REMEMBER, sid=lin_session)
            outputs = {}
            for pid in ("zhou", "chen"):
                entries = memories(pid)
                response = chat(RECALL, pid)
                assert not any("小绿" in m["content"] for m in entries)
                assert "小绿" not in response["reply"]
                assert not response["sources"]
                cross = client.post("/api/chat", json={"profile_id": pid, "session_id": lin_session, "message": RECALL})
                assert cross.status_code in (400, 403, 404, 409, 422), f"跨档案会话未拒绝: {cross.status_code}"
                outputs[pid] = {"memories": entries, "response": response, "cross_session_http_status": cross.status_code}
            return outputs

        actions = [config_save, lambda: compare("lin"), lambda: compare("zhou"), lambda: compare("chen"),
                   restart, save_fact, retrieve, update, remove, isolation]
        for case, action in zip(cases[:10], actions):
            result = dict(case)
            try:
                result.update(status="PASS", actual=action())
            except Exception as exc:
                result.update(status="FAIL", actual={"error": f"{type(exc).__name__}: {exc}"})
                if case["id"] in ("T02", "T03", "T04"):
                    pid = {"T02": "lin", "T03": "zhou", "T04": "chen"}[case["id"]]
                    observed = next((c for c in comparisons if c["profile_id"] == pid), None)
                    if observed:
                        result["actual"]["observed"] = observed
            path = output_dir / f"{case['id']}.json"
            result["evidence"] = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            results.append(result)
        client.__exit__(None, None, None)

    # An external integration may write this audited file only after device tests.
    weixin_file = ROOT / "tests/evidence/weixin_results.json"
    external = json.loads(weixin_file.read_text()) if weixin_file.exists() else {}
    for case in cases[10:]:
        ev = external.get(case["id"], {})
        result = dict(case)
        result.update(status=ev.get("status", "BLOCKED"), actual=ev.get("actual", "未取得真实微信设备收发与重连证据；不能用网页或模拟结果代替。"),
                      evidence=ev.get("evidence", "docs/weixin_setup.md"))
        results.append(result)
    now = datetime.now().astimezone().isoformat()
    report = {"executed_at": now, "environment": health, "test_type": "FastAPI TestClient + real temporary SQLite",
              "limitations": ["规则模式通过不代表官方模型质量已验证", "家庭准确性自动规则只检查跨档案称呼，细节需人工复核", "微信必须有真实设备证据"],
              "summary": {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "BLOCKED", "DEFERRED_USER", "SKIP")}, "cases": results}
    (output_dir / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "personalization_comparison.json").write_text(json.dumps(comparisons, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# 12 项验收执行结果", "", f"执行时间：{now}", "", f"模型/模式：`{health.get('provider')}` / `{health.get('model')}`；真实模型：`{health.get('live_model')}`。", "",
             "前 10 项通过真实应用与独立磁盘数据库执行；微信两项只接受真实设备证据。离线规则模式的通过不能证明生成式模型表现。", "",
             "| 编号 | 检查 | 状态 | 预期 | 实际与证据 |", "|---|---|---|---|---|"]
    for r in results:
        actual = r["actual"] if isinstance(r["actual"], str) else (r["actual"].get("error") or "完整请求/回复与断言记录见证据")
        lines.append(f"| {r['id']} | {r['title']} | {r['status']} | {r['expected']} | {actual}；`{r['evidence']}` |")
    (output_dir / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    md = ["# 个性化对照", "", f"统一输入：{PROMPT}", "", "每组通用与个性化均开启独立新会话，使用同一个模型适配器。当前运行模式见 results.json。", "",
          "量表：兴趣相关性（是否关联已配置兴趣）、表达风格（句数/编号/追问约束）、家庭信息准确性（陈述必须受家庭档案支持；不出现家庭细节不算个性化家庭效果的证据）。"]
    for item in comparisons:
        md += ["", f"## {item['profile']['name']}", "", "家庭档案：" + item["profile"]["family_background"], "", "### 通用配置", "", item["generic"]["reply"], "", "### 个性化配置", "", item["personalized"]["reply"], "", "### 自动量表", "", "```json", json.dumps(item["rubric"], ensure_ascii=False, indent=2), "```"]
    (output_dir / "personalization_comparison.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "tests/evidence")
    parser.add_argument("--live", action="store_true", help="Use configured .env provider; writes to a separate directory unless --output-dir is provided")
    args = parser.parse_args()
    if args.live and os.getenv("MODEL_PROVIDER", "offline") == "offline":
        parser.error("请先在模型设置中启用在线 AI，再运行 --live。")
    if args.live and "--output-dir" not in sys.argv:
        args.output_dir = ROOT / "tests/evidence/live"
    report = run_suite(args.output_dir.resolve(), provider=None if args.live else "offline")
    print(json.dumps({"summary": report["summary"], "provider": report["environment"], "results": str(args.output_dir / "results.json")}, ensure_ascii=False, indent=2))
    raise SystemExit(1 if report["summary"]["FAIL"] else 0)
