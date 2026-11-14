#!/usr/bin/env python3
"""Run the project-isolated OpenClaw without touching ~/.openclaw.

Usage: python3 integrations/openclaw/cli.py --version
       python3 integrations/openclaw/cli.py prepare
       python3 integrations/openclaw/cli.py channels login --channel openclaw-weixin
"""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".runtime" / "openclaw-state"
WORKSPACE = STATE / "workspace"
CONFIG = STATE / "openclaw.json"


def environment():
    env = dict(os.environ)
    dotenv = ROOT / ".env"
    if dotenv.exists():
        for line in dotenv.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            # No shell evaluation, interpolation or external secret lookup.
            env.setdefault(key.strip(), value.strip().strip("\"'"))
    STATE.mkdir(parents=True, exist_ok=True)
    STATE.chmod(0o700)
    WORKSPACE.mkdir(exist_ok=True)
    token_file = STATE / "gateway-token"
    if not token_file.exists():
        token_file.write_text(secrets.token_urlsafe(32))
        token_file.chmod(0o600)
    env["OPENCLAW_GATEWAY_TOKEN"] = token_file.read_text().strip()
    env["OPENCLAW_STATE_DIR"] = str(STATE)
    env["OPENCLAW_CONFIG_PATH"] = str(CONFIG)
    env["OPENCLAW_WORKSPACE_DIR"] = str(WORKSPACE)
    local_nodes = sorted((ROOT / ".runtime").glob("node-v*-*/bin/node"))
    node = str(local_nodes[-1]) if local_nodes else shutil.which("node")
    if not node:
        raise SystemExit("请先安装 Node 26.12.1+ 或 Node 24.22.1+。")
    env["PATH"] = str(Path(node).parent) + os.pathsep + env.get("PATH", "")
    return env, node


def prepare(env):
    if not env.get("BRIDGE_API_KEY"):
        raise SystemExit("请先在 .env 设置 BRIDGE_API_KEY（与网页服务相同）。")
    template = json.loads((Path(__file__).with_name("openclaw.example.json")).read_text())
    if CONFIG.exists():
        old = json.loads(CONFIG.read_text())
        # Preserve installed package records and channel credentials/config.
        if "channels" in old:
            template["channels"] = old["channels"]
        if "installs" in old.get("plugins", {}):
            template["plugins"]["installs"] = old["plugins"]["installs"]
    CONFIG.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n")
    CONFIG.chmod(0o600)
    (WORKSPACE / "AGENTS.md").write_text(
        "你是 ParentClaw 陪爸妈的微信通道。只进行中文日常聊天。\n"
        "家庭档案与长期记忆由 ParentClaw 模型服务统一管理。\n"
        "不要另写 MEMORY.md，不要调用工具，不要执行系统操作。\n"
    )
    print("已准备项目内 OpenClaw 配置。凭证不会输出，也不会写入仓库。")


def main():
    env, node = environment()
    args = sys.argv[1:]
    if args == ["prepare"]:
        prepare(env)
        return
    executable = ROOT / ".runtime" / "openclaw" / "node_modules" / "openclaw" / "openclaw.mjs"
    if executable.exists():
        cmd = [node, str(executable), *args]
    elif shutil.which("openclaw", path=env["PATH"]):
        cmd = [shutil.which("openclaw", path=env["PATH"]), *args]
    else:
        raise SystemExit("OpenClaw 未安装。请按 docs/weixin_setup.md 的步骤安装。")
    raise SystemExit(subprocess.call(cmd, env=env, cwd=ROOT))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
