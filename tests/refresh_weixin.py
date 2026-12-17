"""Refresh only integration status in existing reports without rerunning model calls."""
from datetime import datetime
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def refresh():
    status_file = ROOT / "tests/evidence/weixin_results.json"
    if not status_file.exists():
        return
    external = json.loads(status_file.read_text())
    for directory in (ROOT / "tests/evidence", ROOT / "tests/evidence/live"):
        path = directory / "results.json"
        if not path.exists():
            continue
        report = json.loads(path.read_text())
        for case in report["cases"]:
            if case["id"] in external:
                item = external[case["id"]]
                for key in ("status", "actual", "evidence"):
                    if key in item:
                        case[key] = item[key]
        report["summary"] = {s: sum(c["status"] == s for c in report["cases"])
                             for s in ("PASS", "FAIL", "BLOCKED", "DEFERRED_USER", "SKIP")}
        report["integration_status_updated_at"] = datetime.now().astimezone().isoformat()
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        markdown = directory / "results.md"
        if markdown.exists():
            lines = markdown.read_text().splitlines()
            lines = [line for line in lines if not line.startswith("微信结果更新于")]
            lines.insert(3, "微信结果更新于 " + report["integration_status_updated_at"] + "，网页十项保留原执行结果。")
            for case in report["cases"]:
                if case["id"] not in external:
                    continue
                actual = case["actual"] if isinstance(case["actual"], str) else json.dumps(case["actual"], ensure_ascii=False)
                replacement = f"| {case['id']} | {case['title']} | {case['status']} | {case['expected']} | {actual}；`{case['evidence']}` |"
                lines = [replacement if line.startswith(f"| {case['id']} |") else line for line in lines]
            markdown.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(directory.relative_to(ROOT), report["summary"])


if __name__ == "__main__":
    refresh()
