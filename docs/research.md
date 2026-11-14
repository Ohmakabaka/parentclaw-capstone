# ParentClaw 技术研究与本轮选择

查阅日期：**2026-11-14**。本轮对象是本地单智能体、三个虚构家庭档案及文字对话；未开展真实老年用户研究，因此不把工程演示当作陪伴效果证据。

| 方案 | 在系统中的作用 | 优势与限制 | 本轮选择 |
|---|---|---|---|
| OpenClaw | 智能体运行与通道网关；提供模型适配、会话、工具和可选记忆 | 可连接微信并提供 OpenAI 兼容 HTTP 入口；完整运行时比本周核心闭环重，版本要求变化较快 | 真实安装并运行，作为微信通道层；模型后端接 ParentClaw 本地桥接 |
| Tencent/openclaw-weixin | 腾讯维护的 OpenClaw 微信通道插件 | 提供二维码登录、凭证持久化、长轮询接收和发送；登录必须由手机微信确认，双向收发须独立实测 | 使用稳定 npm 包 `2.4.10`，不采用 main 分支预发布 `3.0.0-beta-0` |
| 官方模型 API | 产生自然语言回复；不自动替应用保存家庭档案或长期记忆 | 接口直接、易替换，要求有效凭证；网络/配额错误必须可见 | 使用已有火山方舟 Agent Plan 官方接口；配置/记忆由 Python + SQLite 管理 |
| workbuddy2api | 第三方把 WorkBuddy/CodeBuddy 登录态包装为兼容 API 的代理 | 多个同名仓库，维护状态和行为不同；增加登录态、代理与协议维护依赖，不能等同腾讯官方模型 API | 只做比较，不安装、不提取 WorkBuddy 登录态；本轮有官方接口可用 |

OpenClaw 官方记忆以工作区文件为持久层，例如 `USER.md`、`MEMORY.md` 和日期笔记；模型会话本身不等于长期记忆。ParentClaw 的记忆需要可编辑、可删除、按档案隔离并展示来源，因此本轮选 SQLite 作为唯一业务事实源。OpenClaw 的 memory slot 与周期 heartbeat 已关闭，避免第二套长期记忆产生旧值。网页和微信桥接调用同一业务服务。

官方 Gateway 的 `/v1/chat/completions` 默认关闭，启用后仍需 Gateway 鉴权；它与 ParentClaw 自己的 `/v1/chat/completions` 是两个不同入口。前者在 `127.0.0.1:18789` 运行 OpenClaw 智能体，后者在 `127.0.0.1:8765` 读取档案与记忆并调用真实模型。模型供应商地址绝不能反指 Gateway，否则会形成调用环路。

## 版本核对与实测

| 组件 | 本机原值 / 官方要求 | 本次实装 |
|---|---|---|
| Python | 本机 3.12.4 | 3.12.4，本地虚拟环境 |
| Node | 本机 22.11.0；当前 OpenClaw npm engines 为 `>=24.16.0 <25 || >=26.1.0` | 项目内 Node **26.13.1**，官方 SHA-256 校验通过 |
| OpenClaw | npm `latest` 实查 | **2026.11.3**，CLI 输出 commit `847611d` |
| 腾讯插件 | npm `latest` 实查；Node `>=22.13.0`；peer OpenClaw `>=2026.5.12` | **2.4.10**，插件已安装并启用 |

腾讯仓库 main 的包版本与 npm stable 不同。OpenClaw 微信说明页仍出现 2.4.8，本轮以实时 npm 元数据、2.4.10 tag 的 package.json 和实际安装结果共同记录，未把页面示例版本当作最新版本。Node 22.11 同时低于腾讯插件和当前 OpenClaw 要求；只升级插件无法解决。

## 官方来源与第三方项目来源

所有链接均于 **2026-11-14** 查阅。下列 1–9 为对应项目/厂商一手资料；10 是第三方项目自身 README，不是腾讯官方文档。

1. [OpenClaw 概览](https://docs.openclaw.ai/)
2. [OpenClaw Memory](https://docs.openclaw.ai/concepts/memory)
3. [OpenClaw Gateway OpenAI HTTP API](https://docs.openclaw.ai/gateway/openai-http-api)
4. [OpenClaw Node 兼容要求](https://docs.openclaw.ai/install/node)
5. [OpenClaw 自定义模型提供方](https://docs.openclaw.ai/gateway/config-tools/custom-providers)
6. [OpenClaw 微信通道说明](https://docs.openclaw.ai/channels/wechat)
7. [Tencent/openclaw-weixin 官方仓库](https://github.com/Tencent/openclaw-weixin)、[2.4.10 package.json](https://github.com/Tencent/openclaw-weixin/blob/v2.4.10/package.json)、[中文 README](https://github.com/Tencent/openclaw-weixin/blob/main/README.zh_CN.md)
8. [方舟第三方工具接入：Agent Plan 与平台 API 地址区别](https://docs.volcengine.com/docs/ark/integrate-third-party-tools?lang=en)
9. [Agent Plan 个人版 OpenClaw 接入](https://docs.volcengine.com/docs/ark/agent-plan-personal-openclaw?lang=en)、[个人版支持模型](https://docs.volcengine.com/docs/ark/agent-plan-personal-plan-overview?lang=en)
10. [hawklithm/workbuddy2api 项目 README](https://github.com/hawklithm/workbuddy2api/blob/main/README.md)（作为明确命名的比较样本，未断言所有同名项目行为一致）

实时包核对命令及执行状态见 [微信证据](../tests/evidence/weixin_status.json)，具体接入步骤与限制见 [微信接入记录](weixin_setup.md)。
