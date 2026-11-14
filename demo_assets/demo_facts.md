# 演示事实与证据索引

更新日期：2026-11-14。本文件只描述本轮实现与验证，不代表真实家庭使用效果。

实际结果：网页 10 项验收通过；微信双向收发与重连 2 项由用户主动暂缓（DEFERRED_USER）；13 个自动回归测试通过。官方模型 `doubao-seed-evolving` 已完成三个档案的通用/个性化真实回复对照。盆栽名称的保存与取回由本地记忆服务完成，界面与返回值明确标记，不作为模型推理效果证据。

| 事实/设计 | 证据位置 | 验证边界 |
|---|---|---|
| 三组虚构家庭档案可分别加载并编辑，重开应用后配置仍保留 | `data/demo_profiles.json`、T01 与 T05 | 无真实家庭资料；用同一 SQLite 文件创建新应用实例实测 |
| 同一输入比较通用和个性化回复，三组均通过 | T02–T04、`tests/evidence/live/personalization_comparison.md`、`tests/evidence/personalization_review.md` | 官方模型真实输出；单次样本不能代表稳定质量 |
| 采用 Python FastAPI、SQLite、原生网页，模型通过适配器替换 | `app/`、README、`docs/architecture.md` | 本地原型，不是公开部署的多用户服务 |
| 新信息显式保存，并记录来源会话和来源消息 | T06、`tests/evidence/T06.json` | 仅明确保存的事实进入长期记忆 |
| 新会话能取回盆栽名字，并显示对应来源 | T07、`tests/evidence/T07.json` | 必须确认新旧 session_id 不同 |
| 记忆可以改成青青，也可以移除 | T08、T09 | 修改/移除后在新会话复测；历史聊天记录不等于当前长期记忆 |
| 三个档案分别保存资料与记忆 | T10、`tests/test_core.py` | 不是生产级身份认证与授权系统 |
| OpenClaw 及腾讯插件完成隔离安装，网关桥接验证通过；微信设备验证由用户暂停 | `docs/weixin_setup.md`、`tests/evidence/weixin_gateway_bridge.json`、T11、T12 | T11/T12 为 DEFERRED_USER；网关通过不等于微信实际收发 |
| 课程材料和过程记录支持范围与取舍 | `docs/course_alignment.md`、`docs/wbs.md`、`docs/process.md` | 不把自动辅助工作写成已完成的用户研究 |

## 关键发现

1. “新会话回答正确”需要排除旧会话历史，并同时展示数据库来源；只看自然语言回复不足以证明长期记忆。
2. 修改和删除需要在新会话验证，且来源展示也要跟随修改或删除。
3. 个性化包含兴趣、表达方式、家庭事实三个维度。未引用家庭信息只能说明没有该类错误，不能证明模型使用了家庭背景。
4. 网页、模型服务和微信是独立验证层；一层通过不能推出其他层通过。
5. 关键词初筛曾将“薄荷/番茄”和“毛笔/楷书/步道”误判为无关；原文核对发现是测试词表问题。首次结果已归档，修正并重跑的记录可追溯。

## 下一步

在用户准备好后恢复微信扫码与两项真实设备验收；重复多次个性化比较；邀请目标家庭做可用性评价；补充正式课程所需的英文摘要与字幕；再考虑多人权限、数据备份和生产部署。

## 素材索引

操作与讲述：[recording_steps.md](recording_steps.md)。下列截图来自本轮实际浏览器运行，图示用于解释实现与测试状态。

| 素材 | 文件 | 对应事实/验收 |
|---|---|---|
| 核心流程视频 | [core_flow.mp4](core_flow.mp4) / [录制清单](video_manifest.json) | 58.76 秒无声素材：配置、真实模型回复、保存、小绿跨会话取回、改为青青与移除 |
| 家庭档案界面 | [01-family-profile.jpg](01-family-profile.jpg) | 四项配置可编辑；T01 |
| 官方模型个性化聊天 | [02-personalized-chat.jpg](02-personalized-chat.jpg) | 兴趣与风格影响回复；T02 |
| 记忆保存 | [memory-saved.jpg](memory-saved.jpg) | 保存小绿；T06 |
| 新会话取回与来源 | [03-cross-session-recall.jpg](03-cross-session-recall.jpg) | 回答小绿并展示对应来源；T07 |
| 修改记忆 | [04-memory-updated.jpg](04-memory-updated.jpg) | 更新青青后的取回；T08 |
| 移除记忆 | [05-memory-removed.jpg](05-memory-removed.jpg) | 删除后不编造名字；T09 |
| 架构图 | [architecture.svg](architecture.svg) / [JPG](architecture.jpg) / [浏览版](architecture.html) | 网页、模型、SQLite 与已验证网关；微信暂缓 |
| 测试结果图 | [test_results.svg](test_results.svg) / [JPG](test_results.jpg) / [浏览版](test_results.html) | 网页 10 PASS、微信 2 DEFERRED_USER；13 回归通过 |

完整逐条输出在 `tests/evidence/`；真实模型原文在 `tests/evidence/live/`。截图是所示时刻的界面证据，持续性与隔离性由对应自动测试补充验证。

视频由实际浏览器操作时约每秒 2 次采集的画面编码为 24fps，片段按讲解顺序组织，缩短了模型等待间隔；无旁白、无虚构回复或界面状态。它是可继续剪辑配音的演示素材，不是未经剪辑的实时性能录像。录制信息与章节时间在 `video_manifest.json`。
