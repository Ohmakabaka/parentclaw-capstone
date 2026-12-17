# CP191 nano capstone：材料核对与学习目标

2026-12-17 补充。实际验收和学习目标对应的最新材料见 [README](../README.md) 和[开发记录](process.md)。以下为早期课程材料核对。

查阅日期：2026-11-14。参考材料为项目 `sources/` 内两份只读 PDF；未修改、移动或复制进发布仓库。

实际发现：目录提供了《Capstone Learning Outcomes》和《Capstone Handbook 2026-2027》，没有单独的 ParentClaw 提案或旧调研稿。本轮产品目标与三组人物设定来自用户本次任务说明，不能声称已有访谈或用户验证。

## 适用范围

Handbook 第 15 页将 CP191 描述为学习项目管理并完成 nano capstone 的阶段。本轮按一个可运行、可检验的小原型安排工作，不将 CP193/194 完整年度 capstone 的工作量或提交要求直接当作本周完成要求。Handbook 标题与部分页脚年份不一致，引用采用文件标题和实际 PDF 页码；若涉及课程正式截止时间，应向教师核对。

## 四项学习目标如何作用于本轮工作

| 学习目标 | 本轮具体决策 | 可核对的产物 | 尚不能证明的内容 |
|---|---|---|---|
| `#qualitydeliverables` | 将范围压缩为配置、中文回复、显式记忆和新会话取回；让网页独立运行 | `README.md`、`app/`、`data/demo_profiles.json` | 产品已适合真实老年人长期使用 |
| `#navigation` | 六个工作包并行推进；微信集中调试最多 90 分钟，外部登录阻塞不阻止网页交付 | `docs/wbs.md`、`docs/process.md`、`docs/weixin_setup.md` | 对未来工期的精确预测 |
| `#outcomeanalysis` | 开发前定义 12 项验收；统一输入比较三个档案；将模型质量与数据流程分别记录 | `tests/acceptance_cases.json`、`tests/evidence/results.json`、个性化原文对照 | 单次演示可代表普遍模型表现、提升陪伴感或降低孤独感 |
| `#curation` | 主演示围绕一条记忆，原始证据另存；截图、流程录屏、架构图和结果图分工清晰 | `demo_assets/recording_steps.md`、`demo_assets/demo_facts.md` | 已完成适配所有受众的最终 capstone 视频 |

以上依据 Learning Outcomes 第 2–6 页的四项定义。此表记录可核对的应用，不替代学生本人对学习、选择与成果的反思。

## 工作产物与过程文档

Handbook 第 9–14 页区分作品和过程材料，并要求过程解释来源选择、项目管理与生成式 AI 使用。本项目对应：

- 作品：可运行服务、适合中文录屏的网页、演示档案和实际运行素材。
- 过程：技术比较、WBS、决策与修复记录、测试预期与实际输出、未完成项及原因。
- 生成式 AI 使用：本轮由 Codex 辅助研究、编码、文档、测试与素材整理。使用者应审阅代码与证据，补充自己的判断、学习和演示讲述。不能把自动生成代码或规则演示写成独立用户研究。

Handbook 第 37 页对正式提交的英文可读性提出要求。当前任务明确要求中文原型与中文交付，故先交付中文资料；正式课程提交前补充英文摘要、主要发现和视频字幕，并由教师确认 nano capstone 的具体格式。

## 参考材料

1. 《Capstone Learning Outcomes》，CP191 镜像中的 `sources/Capstone Learning Outcomes.pdf`，PDF 第 2–6 页。
2. 《Capstone Handbook 2026-2027》，CP191 镜像中的 `sources/Capstone Handbook 2026-2027.pdf`，PDF 第 9–15、37 页。

路径以 CP191 镜像目录为基准；GitHub 仓库中不包含课程 PDF。
