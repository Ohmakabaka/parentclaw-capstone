# 微信接入与集中调试记录

日期：2026-11-14。上限：90 分钟。安装与本地联调 8.4 分钟（精确起止见证据；此前已进行文档阅读）。用户随后明确要求“暂时不接微信，继续网页部分”，已停止扫码流程，不再刷新二维码或进行微信消息发送。已完成的本地 Gateway 桥接验证独立保留。

## 本次环境

- 系统：macOS arm64；原系统 Node 22.11.0 保持不变。
- 项目内安装：Node 26.13.1、OpenClaw 2026.11.3、腾讯插件 2.4.10。
- 状态目录：`.runtime/openclaw-state/`；与用户原来的 `~/.openclaw` 分离。
- 本地 Gateway：`127.0.0.1:18789`；ParentClaw：`127.0.0.1:8765`。
- 单个 ParentClaw agent。微信映射 `WEIXIN_PROFILE_ID=lin`；当前原型不提供多微信用户到三组档案的权限映射。

## 已实际执行

1. 访问官方文档及 npm 元数据，发现 Node 版本不兼容。
2. 下载 Node 官方 arm64 26.13.1 并校验 SHA-256；在 `.runtime/openclaw` 隔离安装 OpenClaw。
3. 执行 `plugins install @tencent-weixin/openclaw-weixin@2.4.10`，成功安装并启用插件。
4. `config validate` 通过；Gateway 实际启动，日志显示 `parentclaw/parentclaw`。
5. `channels login --channel openclaw-weixin` 实际生成二维码，等待手机确认；二维码过期后插件自动刷新。
6. `channels status --json` 查询成功；扫码前 `channelAccounts.openclaw-weixin` 为空。此状态不能算作微信连接成功。
7. 实际测试 Gateway → ParentClaw → 官方模型链路；发现 OpenClaw 会追加 runtime-context 用户消息，已将此兼容性发现交给主程序修复。修复后建议、保存“小绿”、取回“小绿”三次真实请求通过，证据在 `tests/evidence/weixin_gateway_bridge.json`。

微信双向收发和微信重启重连均标记为 `DEFERRED_USER`（用户主动延后）。它们的证据以 [微信证据](../tests/evidence/weixin_status.json) 和 12 项测试总表为准。生成二维码、插件已加载、Gateway 可回答都不能替代这些验证。

## 后续恢复微信时，一次完成手机配合

先启动网页服务（见根 README），确认网页能得到真实模型回复。以下命令都在仓库根目录执行：

```bash
# 第一次准备；已准备并运行时无需重复。先停止 Gateway 再重新生成配置。
python3 integrations/openclaw/cli.py prepare
python3 integrations/openclaw/cli.py config validate

# 手机微信扫描终端显示的二维码，并在手机确认授权。
python3 integrations/openclaw/cli.py channels login --channel openclaw-weixin

# 第二个终端以前台方式启动，便于录屏和查看日志。
python3 integrations/openclaw/cli.py gateway run
```

若 Gateway 已在运行，登录后的配置应用情况以 CLI 输出为准；必要时在运行终端按 Ctrl+C 后再次 `gateway run`。本原型不安装后台系统服务，因此不依赖 `gateway restart` 的服务管理行为。

1. 扫码成功后执行 `python3 integrations/openclaw/cli.py channels status --json`，确认账号已出现。
2. 在微信机器人会话发送：`我今天有一小段空闲时间，你有什么建议？`，记录用户消息和回复同屏截图。
3. 发送：`请记住：我给新种的盆栽取名叫小绿。`；在网页林阿姨的记忆页确认该条目。
4. 在微信新开会话后询问名字；保留回复及网页记忆来源。网页端新会话是已独立实现的演示入口。
5. 停止并重新启动 Gateway，等待通道就绪，再发送：`重连测试：你好，陪爸妈。`。只有重启后的真实回复才算重连通过。
6. 将截图存入 `demo_assets/`，脱敏后补充 `tests/evidence/weixin_status.json` 和测试报告；不要提交二维码、微信账号标识或登录令牌。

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

- 当前 OpenClaw 的 `messages` 中可能额外追加 `OpenClaw runtime context:`，不能简单取最后一条 user 当作用户实际输入。
- Gateway 的两个测试 user 产生不同 OpenClaw 会话；当前 provider 转发未传入 `user` 时，Python 桥接降级到单个演示账号。微信多用户隔离尚未验证，不能将该测试称为多家庭微信会话隔离。
- 模型调用传输可使用 `stream:true`，桥接需返回 OpenAI 格式 SSE。
- 本轮禁用 OpenClaw memory slot 与周期 heartbeat，所有长期事实仍由 ParentClaw SQLite 管理。
- OpenClaw 的 Node 与插件声明的 Node 下限不同，取两者兼容范围的交集。
- 自动化执行环境限制对私有临时缓存目录的写入时，CLI 校验会失败；本次在获准的正常本机执行环境下验证通过。
- Gateway token、模型 API key、微信凭证与原始扫码链接都只留在忽略目录或本地环境文件，不进入 Git。

官方依据见 [研究比较](research.md)，尤其是腾讯仓库、OpenClaw 微信页、Node 兼容页和自定义 provider 页。
