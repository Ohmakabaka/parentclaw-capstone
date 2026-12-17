# 陪爸妈 · ParentClaw

**CP191 Final Nano Capstone · 本机运行的中文 AI 助手**

家人可以设置称呼、兴趣和回答方式。父母在网页或微信里聊天，需要长期保留一件事时明确说“请记住”。每条记忆都有来源，可以逐条更正或移除。

ParentClaw is a local Chinese-language assistant for parents. The prototype combines configurable profiles, conversation and explicit memory across a web interface and one WeChat account. Tests used fictional profiles. They establish functional behavior, not long-term outcomes for older adults.

[启动](#启动) · [演示流程](#三分钟演示) · [验收结果](#验收结果) · [系统架构](docs/architecture.md) · [开发记录](docs/process.md)

![真实模型根据已保存的名字和兴趣提出做菜建议，并接着解释第一步](demo_assets/final/conversation.png)

## 启动

需要 Python 3.11 或以上版本，实测环境为 macOS 和 Python 3.12。解压后进入包含本文件的目录，在终端执行以下命令。

```bash
bash scripts/start.sh
```

首次启动会创建虚拟环境并安装依赖，需要联网。浏览器打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)，按 Ctrl+C 停止服务。已有本机配置会继续使用。全新副本默认离线，可体验页面、保存和取回记忆。离线回复由规则生成。

### 启用真实模型

1. 打开「模型设置」，勾选「使用在线 AI」。
2. 填入支持 OpenAI Chat Completions 的 HTTPS 基础地址、模型 ID 和自己的 API Key。地址末尾无需加 `/chat/completions`。本轮使用方舟 `https://ark.cn-beijing.volces.com/api/plan/v3` 和 `doubao-seed-evolving`。可用模型和配额取决于账号。
3. 点「验证并保存」。验证请求只包含通用指令和一句测试消息，会使用模型额度。成功后新请求立即使用该模型。失败保留原设置。取消勾选并保存可切回离线。

服务端把密钥以明文保存在本机 `.env`，保存时设置文件权限为 0600。网页不回显密钥，地址不变可留空沿用，更换地址须重填。切回离线会保留密钥。请勿共享 `.env`、数据库、网关状态或原始日志。环境变量优先于文件，重启后配置不符时先检查终端导出的 `MODEL_*`。也可参考 [.env.example](.env.example) 手动配置。

### 微信单独启动

网页可独立使用。微信需要另装兼容版本的 Node、OpenClaw 和腾讯插件，并由账号本人扫码授权。分发包不包含运行环境和登录材料。安装、首次登录和重连见[微信说明](docs/weixin_setup.md)。

本机已安装且授权有效时，保持网页服务运行，在项目目录另开终端执行以下命令。

```bash
.venv/bin/python integrations/openclaw/cli.py gateway run
```

当前微信只使用 `WEIXIN_PROFILE_ID` 指定的档案，默认林阿姨。切换网页档案不会改变微信绑定。页面展示档案映射，连接状态请用 OpenClaw 查看。结束时先停网关，再停网页服务。

## 三分钟演示

使用虚构资料。需要每次从空白记忆开始时，可用 `PARENTCLAW_DB=data/demo-run.sqlite3 bash scripts/start.sh` 启动，下一轮换一个新文件名。日常数据库保留在 `data/parentclaw.sqlite3`。

| 时间 | 操作 | 观察重点 |
|---|---|---|
| 0:00–0:30 | 选林阿姨，打开家庭档案，兴趣填“园艺、做饭”，选择“温和简短”，保存并去聊天 | 右侧显示当前偏好 |
| 0:30–1:00 | 问“我今天有一小段空闲时间，你有什么建议？”再勾选“仅这次用通用回复”问同一句 | 比较兴趣和风格，下一次自动回到个性化 |
| 1:00–1:30 | 发送“请记住：我给阳台上的迷迭香取名叫云舟。”再保存“每周四下午，我和邻居一起去上陶艺课。” | 两条记录独立保存。第二条也需使用「记一件事」或加“请记住：” |
| 1:30–2:00 | 点“新会话”，问“我的迷迭香叫什么？能用它做道简单的菜吗？”追问“这道菜第一步要准备什么？” | 名字来自长期记忆，指代来自当前会话。展开来源核对 |
| 2:00–2:40 | 在长期记忆页把云舟改成春晓，新会话再问。随后移除、确认，另开会话再问 | 新值生效，移除后不再提供该事实，陶艺课保留 |
| 2:40–3:00 | 切换周叔叔，问同一个空闲时间问题。若已连接微信，可再从微信询问陶艺课时间 | 周叔叔侧重象棋和历史，微信仍对应林阿姨 |

### 最新产品截图

[聊天首页](demo_assets/final/welcome.png) · [多轮对话](demo_assets/final/conversation.png) · [家庭档案](demo_assets/final/profile.png) · [长期记忆](demo_assets/final/memory.png) · [模型设置](demo_assets/final/settings.png) · [手机尺寸](demo_assets/final/mobile.png)

## 验收结果

2026-12-17 分阶段累计 **12/12 项通过**。另有 22 项离线自动回归通过，1 条依赖弃用警告。下表区分真实在线回复、本地操作和手机端确认。

| 范围 | 实际结果 | 记录 |
|---|---|---|
| T01–T05 | 保存和重启读取配置。林阿姨收到阳台种植建议，周叔叔收到三条象棋与历史建议，陈阿姨收到书法和散步建议及一个追问 | [Stage 7 原始问答与验收](tests/evidence/stage7_final_2026-12-17.json) |
| T06–T10 | 保存、跨会话读取、改名、删除和档案隔离均通过。保存回执由本地生成，在线回忆由模型生成 | [记忆专项记录](tests/evidence/stage3_memory_2026-12-16.json) |
| T11–T12 | 真实微信扫码后双向回复。网关重启免扫码恢复，手机收到保存确认和正确回答，网页也能读到微信保存的事实 | [Stage 5 手机收发证据](tests/evidence/stage5_weixin_2026-12-17.json) |
| Chrome 实测 | 配置切换、服务重启、自然追问、手机视口下修改和删除。360、390、768、1024、1366 像素宽度无横向溢出，发送按钮首屏可见 | [浏览器记录见 browser 字段](tests/evidence/stage7_final_2026-12-17.json) |

### 复测

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python tests/run_acceptance.py --output-dir .runtime/offline-check
.venv/bin/python tests/run_acceptance.py --live --output-dir .runtime/live-check
```

最后一条需启用在线 AI，会使用模型额度。脚本重跑网页十项，微信两项读取已有设备记录。重新验证微信需本人发送测试消息。[测试方法](tests/README.md) · [验收定义](tests/acceptance_cases.json)

## 架构和边界

- 原生 HTML、CSS 和 JavaScript 提供界面。FastAPI 统一处理聊天、配置和微信桥接，SQLite 按档案保存会话和长期记忆。第一次启动加载三个虚构档案。详见[架构与数据流](docs/architecture.md)。
- 在线个性化请求会把当前档案、有效记忆和近期对话发送给所选模型服务。通用对照不使用这些资料。模型可能出错，来源列表表示提供给模型的资料，无法证明模型使用了每一条。
- 修改和移除改变后续模型上下文，原聊天和当时的来源快照仍可查看。请只用虚构或已获同意的数据。
- 本地单用户演示，无登录权限管理。档案隔离用于避免串用数据。请勿向公网开放。微信验证限一个账号、文本私聊和一次网关重启。
- 小样本功能测试和浏览器模拟视口无法替代父母用户研究、真机网页测试或长期评估。产品不提供医疗诊断。

[项目过程](docs/process.md) · [课程目标](docs/course_alignment.md) · [技术研究](docs/research.md) · [工作分解](docs/wbs.md)

早期录屏和图表反映当时的版本。最终展示请以上述实际截图、步骤和分阶段证据为准。开发、测试和文档整理使用了 Codex 辅助。
