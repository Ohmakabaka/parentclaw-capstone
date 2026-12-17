# 微信接入与集中调试记录

## 2026-12-17 · Stage 5 设备验收

[脱敏证据](../tests/evidence/stage5_weixin_2026-12-17.json)包含网关启动与停止时间、插件收发时间、测试消息、模型回复、手机端确认及网页验证结果。版本沿用下方安装记录。只验收了一个账号的私聊文本。

- **T11 通过**　手机扫码确认后，微信“云杉517”提问取回“云舟”。用户确认手机收到回复。
- **T12 通过**　停止并重启网关，原账号免扫码恢复。微信保存小番茄“海棠618”，用“青禾619”追问得到正确名称。用户确认两条回复均收到。
- **网页验证**　浏览器在另一端口打开同一测试库，林阿姨的长期记忆页能查到微信保存的内容及来源。独立网页会话正确区分两个名字。两个测试名字未写入日常使用的数据库。

扫码后热重载曾有配置后处理警告和轮询中断。通道随后正常运行。状态命令中的 lastOutboundAt 为空，验收使用插件发出事件和用户手机确认。不要分享系统临时目录中的 OpenClaw 原始日志，插件可能记录登录链接。

## 2026-11-14 · 早期安装记录

上限：90 分钟。安装与本地联调 8.4 分钟（精确起止见证据；此前已进行文档阅读）。用户随后明确要求“暂时不接微信，继续网页部分”，已停止扫码流程，不再刷新二维码或进行微信消息发送。已完成的本地 Gateway 桥接验证独立保留。

### 当时环境

- 系统：macOS arm64；原系统 Node 22.11.0 保持不变。
- 项目内安装：Node 26.13.1、OpenClaw 2026.11.3、腾讯插件 2.4.10。
- 状态目录：`.runtime/openclaw-state/`；与用户原来的 `~/.openclaw` 分离。
- 本地 Gateway：`127.0.0.1:18789`；ParentClaw：`127.0.0.1:8765`。
- 单个 ParentClaw agent。微信映射 `WEIXIN_PROFILE_ID=lin`；当前原型不提供多微信用户到三组档案的权限映射。

### 当时执行情况

1. 访问官方文档及 npm 元数据，发现 Node 版本不兼容。
2. 下载 Node 官方 arm64 26.13.1 并校验 SHA-256；在 `.runtime/openclaw` 隔离安装 OpenClaw。
3. 执行 `plugins install @tencent-weixin/openclaw-weixin@2.4.10`，成功安装并启用插件。
4. `config validate` 通过；Gateway 实际启动，日志显示 `parentclaw/parentclaw`。
5. `channels login --channel openclaw-weixin` 实际生成二维码，等待手机确认；二维码过期后插件自动刷新。
6. `channels status --json` 查询成功；扫码前 `channelAccounts.openclaw-weixin` 为空。此状态不能算作微信连接成功。
7. 实际测试 Gateway → ParentClaw → 官方模型链路；发现 OpenClaw 会追加 runtime-context 用户消息，已将此兼容性发现交给主程序修复。修复后建议、保存“小绿”、取回“小绿”三次真实请求通过，证据在 `tests/evidence/weixin_gateway_bridge.json`。

当时微信双向收发和微信重启重连均标记为 `DEFERRED_USER`（用户主动延后）。它们的证据以 [微信证据](../tests/evidence/weixin_status.json) 和 12 项测试总表为准。生成二维码、插件已加载、Gateway 可回答都不能替代这些验证。

## 在已配置的电脑上复测

从项目目录打开两个终端。确认 `.env` 使用直接连接模型的 `MODEL_PROVIDER=openai`，并已设置模型凭证、`BRIDGE_API_KEY` 和 `WEIXIN_PROFILE_ID=lin`。要使用独立演示数据，可在启动前指定另一个 `PARENTCLAW_DB`。微信和网页必须共用同一 ParentClaw 服务。

终端一启动网页和模型桥接。

```bash
./scripts/start.sh
```

终端二启动网关。已扫码且凭证仍有效时会自动恢复。请勿在已有服务运行时重复启动。

```bash
.venv/bin/python integrations/openclaw/cli.py config validate
.venv/bin/python integrations/openclaw/cli.py gateway run
```

若首次连接或登录失效，在网关启动前执行下列命令。用手机微信扫码，在手机上确认授权。凭证保存在项目的 `.runtime/openclaw-state/`。若网关已经运行，扫码后检查是否成功热重载，必要时重启网关。

```bash
.venv/bin/python integrations/openclaw/cli.py channels login --channel openclaw-weixin
```

1. 另开终端运行 `.venv/bin/python integrations/openclaw/cli.py channels status --json`，本机查看账号是否已配置并运行。不要分享原始输出。
2. 在微信机器人私聊发送带独特标记的测试问题，并核对手机收到回复。聊天内容、当前档案和有效记忆会用于在线模型请求，请使用虚构测试资料。
3. 发送“请记住：我给小番茄取名叫海棠618。”，再单独发送“新会话”，随后问“小番茄叫什么？”。在网页打开对应档案的长期记忆页，核对事实和来源。微信绑定档案由服务配置指定，切换网页档案不会改变绑定。
4. 在网关终端按 Ctrl+C，再执行 `gateway run` 对应的完整命令。验证同一账号无需重新扫码，发送另一条带独特标记的问题并核对手机收到新回复。
5. 测试结束后先停止网关，再停止网页服务，分别按 Ctrl+C。停止网关会停止自动回复，已保存的登录凭证可供下次启动使用。不要提交二维码、原始日志、账号标识、密钥或登录凭证。

## 新机器安装

网页主流程只需要 Python。微信需要额外的兼容 Node，推荐 Node 26.12.1+ 或 Node 24.22.1+；本轮锁定并实测 26.13.1。安装 Node 后：

```bash
npm install --prefix .runtime/openclaw --no-audit --no-fund openclaw@2026.11.3
python3 integrations/openclaw/cli.py plugins install @tencent-weixin/openclaw-weixin@2.4.10
python3 integrations/openclaw/cli.py prepare
python3 integrations/openclaw/cli.py config validate
```

`cli.py` 优先选择项目 `.runtime/node-v*-*/bin/node`，没有时使用 PATH 的 Node。`prepare` 从 `.env` 读取 `BRIDGE_API_KEY` 并通过环境变量提供给 OpenClaw；Gateway token 在隔离状态目录随机生成，不输出。发布的 `openclaw.example.json` 只包含变量引用。

## 关键调试结论

- 当前 OpenClaw 的 `messages` 中可能额外追加 `OpenClaw runtime context:`，桥接会跳过该条消息，并清理首轮 Runtime 附注、带标记的元数据和时间前缀，再解释“请记住”和“新会话”。
- Gateway 的两个测试 user 产生不同 OpenClaw 会话；当前 provider 转发未传入 `user` 时，Python 桥接降级到单个演示账号。微信多用户隔离尚未验证，不能将该测试称为多家庭微信会话隔离。
- 模型调用传输可使用 `stream:true`，桥接需返回 OpenAI 格式 SSE。
- 本轮禁用 OpenClaw memory slot 与周期 heartbeat，所有长期事实仍由 ParentClaw SQLite 管理。
- OpenClaw 的 Node 与插件声明的 Node 下限不同，取两者兼容范围的交集。
- 自动化执行环境限制对私有临时缓存目录的写入时，CLI 校验会失败；本次在获准的正常本机执行环境下验证通过。
- Gateway token、模型 API key、微信凭证与原始扫码链接都只留在忽略目录或本地环境文件，不进入 Git。

官方依据见 [研究比较](research.md)，尤其是腾讯仓库、OpenClaw 微信页、Node 兼容页和自定义 provider 页。
