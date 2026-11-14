# 12 项验收执行结果

执行时间：2026-11-14T17:56:20.818893-03:00

模型/模式：`openai` / `doubao-seed-evolving`；真实模型：`True`。

前 10 项通过真实应用与独立磁盘数据库执行；微信两项只接受真实设备证据。离线规则模式的通过不能证明生成式模型表现。

| 编号 | 检查 | 状态 | 预期 | 实际与证据 |
|---|---|---|---|---|
| T01 | 配置保存 | PASS | 修改称呼、聊天风格、兴趣、家庭背景后，重新读取得到同样的值。 | 完整请求/回复与断言记录见证据；`tests/evidence/live_initial/T01.json` |
| T02 | 林阿姨：通用与个性化对照 | FAIL | 统一输入下，个性化回复与通用回复不同，提及园艺或做饭；温和简短，最多三句话；不串入其他家庭资料。 | AssertionError: 未出现该档案的兴趣相关内容；`tests/evidence/live_initial/T02.json` |
| T03 | 周叔叔：通用与个性化对照 | PASS | 统一输入下，个性化回复与通用回复不同，提及象棋或历史；三条清晰、简短建议；不串入其他家庭资料。 | 完整请求/回复与断言记录见证据；`tests/evidence/live_initial/T03.json` |
| T04 | 陈阿姨：通用与个性化对照 | FAIL | 统一输入下，个性化回复与通用回复不同，提及书法或散步；自然且恰有一个追问；不串入其他家庭资料。 | AssertionError: 未出现该档案的兴趣相关内容；`tests/evidence/live_initial/T04.json` |
| T05 | 重启后加载配置 | FAIL | 销毁应用实例后，用同一SQLite文件创建新实例，修改后的四项配置保持一致。 | AssertionError: ；`tests/evidence/live_initial/T05.json` |
| T06 | 保存新事实 | PASS | 发送指定记忆语句后，长期记忆含小绿，并保留来源会话与来源消息标识。 | 完整请求/回复与断言记录见证据；`tests/evidence/live_initial/T06.json` |
| T07 | 新会话取回 | PASS | 新旧会话ID不同；新会话提问回答小绿，并返回原记忆的来源。 | 完整请求/回复与断言记录见证据；`tests/evidence/live_initial/T07.json` |
| T08 | 更新记忆 | PASS | 将记忆改为青青；在另一新会话提问时回答青青，来源内容同步更新，不再回答小绿。 | 完整请求/回复与断言记录见证据；`tests/evidence/live_initial/T08.json` |
| T09 | 移除记忆 | PASS | 删除后列表不再含该条；在另一新会话提问时不编造盆栽名称，也不返回已删除来源。 | 完整请求/回复与断言记录见证据；`tests/evidence/live_initial/T09.json` |
| T10 | 档案隔离 | PASS | 林阿姨保存的盆栽记忆不出现在周叔叔或陈阿姨的长期记忆或新会话回复里；跨档案会话请求被拒绝。 | 完整请求/回复与断言记录见证据；`tests/evidence/live_initial/T10.json` |
| T11 | 微信双向文本收发 | BLOCKED | 完成真实扫码登录；微信发出唯一标识文本后，收到ParentClaw回复，保存脱敏收发证据。 | 未取得真实微信设备收发与重连证据；不能用网页或模拟结果代替。；`docs/weixin_setup.md` |
| T12 | 微信重连 | BLOCKED | 真实登录成功后重启网关，原账号恢复连接，再收发一组带唯一标识的文本并保存证据。 | 未取得真实微信设备收发与重连证据；不能用网页或模拟结果代替。；`docs/weixin_setup.md` |
