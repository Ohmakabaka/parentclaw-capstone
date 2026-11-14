# ParentClaw · 陪爸妈

CP191 nano capstone 的本地原型：子女配置虚构家庭档案，父母在中文聊天界面获得个性化回应，并自行决定保存、修改或移除长期记忆。

**本轮实现**：家庭档案 → 保存 → 个性化中文回复 → 明确保存新事实 → 新会话取回并显示来源。三组档案、会话和长期记忆隔离存储。网页不依赖微信登录即可运行。

![ParentClaw 界面](demo_assets/03-cross-session-recall.jpg)

## 1. 启动

需要 Python 3.11+（本轮使用 Python 3.12.4）。首次克隆仓库时执行下列步骤；已有 `.env` 时保留原配置。

```bash
git clone https://github.com/Ohmakabaka/parentclaw-capstone.git parentclaw
cd parentclaw
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
./scripts/start.sh
```

浏览器打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)。在本次交付目录中，`.venv` 和本地 `.env` 已准备好，直接运行 `./scripts/start.sh` 即可；如果端口已被本项目占用，直接打开网页。停止服务按 Ctrl+C。

`.env.example` 默认使用 `MODEL_PROVIDER=offline`，无密钥也能演示 UI 与记忆流程；界面会明确显示“离线演示 · 规则回复”。该模式不代表模型能力验证。本轮真实模型验证使用已有的方舟官方 Agent Plan API 与 `doubao-seed-evolving`，结果单独保存在 `tests/evidence/live/`。

## 2. 接入官方模型

在本地 `.env` 设置以下字段，然后重启服务：

```dotenv
MODEL_PROVIDER=openai
MODEL_BASE_URL=https://ark.cn-beijing.volces.com/api/plan/v3
MODEL_NAME=doubao-seed-evolving
MODEL_API_KEY=填写你自己的有效密钥
```

接口采用 OpenAI-compatible Chat Completions；可替换为其他已获授权的官方模型服务、URL 和模型 ID。`app/providers.py` 封装调用，API 失败会明确报错，不会偷偷回退成模拟回答。不要把 `.env`、登录状态或真实家庭资料提交到 GitHub。

## 3. 完整演示（约 3–5 分钟）

1. 选择林阿姨，打开“家庭档案”，展示称呼、风格、兴趣和虚构家庭背景，点击“保存家庭档案”。
2. 回到聊天，发送：`我今天有一小段空闲时间，你有什么建议？`，展示园艺/做饭相关且温和简短的实际回复。
3. 发送：`请记住：我给新种的盆栽取名叫小绿。`。打开“长期记忆”，展示内容、来源会话、来源消息和更新时间。
4. 点击“新会话”，再发送：`我给新种的盆栽取了什么名字？`。展开“记忆依据”，展示答案“小绿”和原会话来源。
5. 在“长期记忆”中点击“修改”，把内容改为：`我给新种的盆栽取名叫青青。`，保存后新开会话再次询问。
6. 移除这条记忆（点击“移除”再点“确认移除”），新开会话再次询问，展示没有记录时不会猜名字。
7. 切换周叔叔、陈阿姨，用同一个空闲时间问题展示三条建议和自然追问。可勾选“通用回复对照”再比较。

逐镜头脚本见 [recording_steps.md](demo_assets/recording_steps.md)，证据索引见 [demo_facts.md](demo_assets/demo_facts.md)。

## 4. 技术结构与数据

- **界面**：原生 HTML/CSS/JavaScript，无前端构建步骤、无外部 CDN。
- **服务**：FastAPI，单个 ParentClaw 编排服务；档案是同一智能体的配置，不是三个独立智能体。
- **模型**：可替换官方 API、离线规则模式，或 OpenClaw Gateway 的 OpenAI-compatible 接口。
- **持久化**：SQLite `data/parentclaw.sqlite3`，首次启动从 `data/demo_profiles.json` 导入；后续只读取数据库，不覆盖用户编辑。
- **长期记忆**：只有 `请记住：…` 明确指令会保存。演示中的盆栽名字采用确定性写入与检索，以便显示可靠来源；普通聊天与个性化对照由实际模型生成。
- **修改/移除**：立即影响后续取回与模型上下文。旧聊天记录作为历史仍可见，但修改前的对话不会再次送给模型；移除不是“清除所有历史聊天”。
- **档案隔离**：所有记忆写入和查询按 profile_id 限定，会话必须属于当前档案。
- **范围**：本地单人演示，无多人登录、云部署、医疗建议功能或未经同意的自动记忆抽取。

架构说明：[docs/architecture.md](docs/architecture.md)。

## 5. OpenClaw 与微信

已在本地隔离安装并核对版本，网关桥接和真实微信登录/收发是两种不同验证。按用户本轮指示，**暂缓手机扫码及真实微信双向收发、重连验收**，这两项不计通过。

链路是：腾讯微信插件 → OpenClaw → 本地 `/v1/chat/completions` → 相同的 ParentClaw 服务/SQLite/模型 API。默认微信只绑定林阿姨这一组虚构档案，不推断真实家庭身份；未来多人接入需增加身份绑定与授权。

详见 [docs/weixin_setup.md](docs/weixin_setup.md)，包含版本、安装、登录、重启及已完成证据。`integrations/openclaw/` 保存可复现脚本与示例配置；`.runtime/` 的安装文件和登录材料不上传。

若 `MODEL_PROVIDER=openclaw`，请使用一个直接连接官方模型的独立网关。不要让同一网关指回本地桥接造成循环；服务会拒绝这种组合。

## 6. 验证

```bash
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python tests/run_acceptance.py
# 已配置真实模型后，单独跑真实回复对照：
python tests/run_acceptance.py --live
```

12 项检查分别为：配置保存；林/周/陈三项个性化对照；重启加载；保存事实；新会话取回；更新；移除；隔离；微信双向收发；微信重连。网页 10 项与微信 2 项分别报告，不能把本地桥接通过算作微信通过。

测试定义：[tests/acceptance_cases.json](tests/acceptance_cases.json)。执行结果及实际回复见 [离线验收](tests/evidence/results.md)、[官方模型验收](tests/evidence/live/results.md) 和 [个性化原文审阅](tests/evidence/personalization_review.md)。本轮网页 10 项通过，微信 2 项按用户要求暂缓；另有 13 个自动回归测试通过。模型输出有随机性，兴趣词表只是初筛，代理完成的语义复核及首次误判记录一并保留。

## 7. 项目与视频素材

```text
app/                  Python 服务、模型接口、SQLite 与网页
integrations/openclaw/ 腾讯插件及网关隔离运行配置
data/demo_profiles.json 三组可加载的虚构家庭档案
docs/                 研究、架构、WBS、过程和课程要求映射
tests/                回归测试、12 项验收与实际输出
demo_assets/          界面截图、核心流程视频、架构图、测试结果图和讲解脚本
```

- [研究比较](docs/research.md)（官方来源、查阅日期、选型理由）
- [WBS](docs/wbs.md) / [过程记录](docs/process.md)
- [课程对齐与 AI 协作记录](docs/course_alignment.md)
- [架构图 SVG](demo_assets/architecture.svg)
- [核心流程视频](demo_assets/core_flow.mp4)（58.76 秒，无声；实际浏览器操作采样并剪辑，缩短等待间隔，适合配音）
- [测试结果图 SVG](demo_assets/test_results.svg)

所有家庭资料为虚构。本轮使用 AI 协助开发、资料整理和测试，生成内容及实际运行证据已区分保存。原始课程 PDF 保持在父目录 `sources/` 只读，不随仓库复制。
