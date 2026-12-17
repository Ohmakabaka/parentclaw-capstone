# 初始工作分解与后续调整

2026-12-17 更新。下表保留初始计划。Stage 5 已完成微信真机双向收发与重连，Stage 6 已完成模型设置，Stage 7 已重新验收网页并整理交付。见[实际进度](process.md)和[最终验收](../tests/evidence/stage7_final_2026-12-17.json)。

建立日期：2026-11-14。范围：单个聊天智能体、三组虚构档案、本地持久化、独立网页演示；微信作为并行接入验证。验收以实际证据为准。

| 工作包 | 目标与本轮产物 | 验收依据 | 调整理由与边界 |
|---|---|---|---|
| 1. 范围与架构 | 阅读课程材料；技术比较；Python 服务 + SQLite；可替换模型接口；架构图 | `docs/research.md`、`docs/course_alignment.md`、`docs/architecture.md` | 小型原型优先减少部署部件；不加入多智能体、向量数据库或正式账号系统 |
| 2. 微信接入 | 已核对版本并隔离安装；获取登录二维码；验证 OpenClaw 网关桥接；按用户后续指示暂停真实微信接入 | `docs/weixin_setup.md`、`tests/evidence/weixin*` | 原计划最多 90 分钟集中调试；用户明确“暂时不接微信，继续网页部分”，T11/T12 为 DEFERRED_USER |
| 3. 配置与个性化 | 三组结构化档案；界面编辑并保存；统一输入下通用/个性化回复对照 | T01–T05；`tests/evidence/personalization_comparison.md` | 通用与个性化保持相同输入、不同新会话；规则回复与真实模型分开标注 |
| 4. 记忆 | 显式“请记住”保存；来源消息及会话；跨会话取回；修改、移除；按档案隔离 | T06–T10；`tests/test_core.py` | 以 SQLite 为唯一长期记忆来源；不让不可追溯的模型猜测变成保存事实 |
| 5. 测试 | 12 项验收、回归测试、执行 JSON/Markdown、截图与视频核验 | `tests/acceptance_cases.json`、`tests/evidence/results.json` | 用户暂缓标为 DEFERRED_USER，外部阻塞与功能失败另记；未执行的步骤不能写 PASS |
| 6. 文档与演示 | README、过程记录、录屏步骤、功能事实表、架构和测试图、实际网页素材、GitHub 仓库 | `demo_assets/`、README 中仓库/运行方式 | 视频聚焦配置→个性化→小绿→新会话→青青→删除的闭环；外部依赖单独说明 |

## 依赖与顺序

范围与数据契约 → 服务/界面并行 → 配置和记忆验收 → 实际浏览器演示 → 最终文档与仓库推送。官方文档与微信验证和主流程并行；真实模型凭证到位后补充同输入对照。

## 完成状态的读法

本表记录已安排和本轮落实的工作包，不等于每项外部集成都成功。实际通过数量、模型模式、微信状态均以 `tests/evidence/results.json`、`docs/weixin_setup.md` 和 `demo_assets/demo_facts.md` 的最新记录为准。
