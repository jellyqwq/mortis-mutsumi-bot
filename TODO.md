这份文档我会按照**真正准备开发的架构文档**来整理，而不是功能清单。核心思想已经明确：

> Mortis 不是 Telegram Bot。
>
> Mortis 是一个基于 Telegram 的 Agent Runtime。

---

# Mortis（nanobot-channel-mortis）需求与架构设计文档 V2.0

## 1. 项目定位

### 项目名称

```text
nanobot-channel-mortis
```

### 项目目标

构建一个面向 Telegram 的 Agent Runtime。

支持：

* Telegram 全量 Update 接入
* 长期运行 Agent
* 长期记忆系统
* Dream 记忆整理机制
* 历史消息检索
* Tool/Capability 系统
* 流式输出
* 事件回放
* MCP 兼容

---

## 2. 核心设计原则

### Principle 1：事实永远保留

所有 Telegram Update 必须永久保存。

```text
Update
 ↓
Event Store
 ↓
永不丢失
```

Dream 永远不能替代原始事实。

---

### Principle 2：记忆不是历史

历史：

```text
SQLite
JSONL
```

记忆：

```text
Dream
```

两者必须分离。

---

### Principle 3：能力与核心解耦

不要：

```text
Agent
 ↓
直接调用API
```

必须：

```text
Agent
 ↓
Capability
 ↓
External Service
```

---

### Principle 4：Capability First

Mortis 内部统一使用 Capability。

MCP 只是适配层。

```text
Capability
      ↓
Tool Adapter
      ↓
MCP Adapter
```

---

# 3. 系统架构

```text
┌─────────────────────┐
│      Telegram       │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Telegram Runtime    │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Event Bus           │
└──────────┬──────────┘
           │
 ┌─────────┼─────────┐
 ▼         ▼         ▼

Event    Memory    Agent
Store    Layer     Runtime

 │         │         │
 ▼         ▼         ▼

JSONL   Dream    Capability
SQLite            System

                     │
                     ▼

               Telegram
               Finance
               Search
               Render
               Weather
```

---

# 4. Core 模块

---

## 4.1 Telegram Runtime

职责：

* 接收 Update
* 发送消息
* 处理 Callback
* 处理 Topic
* 处理群事件

支持：

* Webhook
* Long Polling

---

## 4.2 Event Bus

统一事件总线。

所有事件：

```text
Telegram Update
 ↓
Event
 ↓
Event Bus
```

发布。

---

事件：

```text
MessageReceived
MessageEdited
MessageDeleted

CallbackReceived

UserJoined
UserLeft

TopicCreated
TopicClosed

ReactionAdded
ReactionRemoved
```

---

## 4.3 Event Store

职责：

保存全部事实。

---

### JSONL

目录：

```text
data/

updates/

2026/
└── 06/
    ├── 18.jsonl
    └── 19.jsonl
```

每行：

```json
{
  "update_id":123,
  "message":{}
}
```

100%保留。

---

### SQLite

用于快速检索。

表：

```sql
telegram_messages
```

字段：

```text
id

chat_id
user_id

message_id

topic_id

text

date

reply_to

update_id
```

支持：

```sql
FTS5
```

全文检索。

---

## 4.4 Replay Engine

支持：

```bash
mortis replay --date 2026-06-18
```

```bash
mortis replay --chat -100123
```

```bash
mortis replay --message 12345
```

---

# 5. Memory Layer

## 5.1 三层记忆模型

### L1 Context

即时上下文。

```text
最近20条消息
```

---

### L2 Historical Memory

历史消息库。

来源：

```text
SQLite
JSONL
```

用于：

```text
群里以前说过什么？
```

---

### L3 Dream Memory

长期知识。

来源：

```text
Dream Engine
```

用于：

```text
项目结论
用户画像
群组画像
```

---

## 5.2 Dream Engine

周期运行。

例如：

```text
每6小时
```

扫描：

```text
历史消息
```

生成：

```text
User Profile
Group Profile
Project Memory
```

---

### User Profile

```markdown
Name: 果冻

Interests:
- AI
- 投资

Projects:
- Mortis
```

---

### Group Profile

```markdown
Topics:
- MCP
- Agent
- Telegram
```

---

### Project Memory

```markdown
Project:
Mortis

Decision:
- Telegram优先
- Capability优先
- SQLite历史检索
```

---

## 5.3 Memory Router

核心模块。

职责：

决定查哪里。

---

示例：

用户：

```text
我叫什么？
```

↓

```text
Dream
```

---

用户：

```text
我们以前讨论过SQLite吗？
```

↓

```text
SQLite
```

---

用户：

```text
把2026-06-18那天关于SQLite的原话找出来
```

↓

```text
JSONL
```

---

# 6. Agent Runtime

## 会话模型

私聊：

```text
private:<chat_id>
```

群：

```text
group:<chat_id>
```

Topic：

```text
group:<chat_id>:<topic_id>
```

---

## 群模式

### Mention

```text
@Mortis
```

---

### Keyword

```text
mortis
```

---

### All Message

监听全部。

---

# 7. Capability System

## 设计目标

统一所有外部能力。

---

## Capability Interface

```python
class Capability:

    name: str

    async def execute(...)
```

---

## Capability Registry

```python
registry.register(...)
```

统一注册。

---

# 8. Telegram Capability

支持：

```text
sendMessage
editMessageText
deleteMessage

sendPhoto
sendVideo
sendDocument

createForumTopic
editForumTopic

banChatMember
restrictChatMember
```

---

支持 Telegram 全 Bot API。

统一接口：

```python
telegram.call(
    method="sendMessage"
)
```

---

# 9. Finance Capability

支持：

```text
黄金价格
股票价格
汇率
加密货币
```

示例：

```python
get_gold_price()

get_stock_price("AAPL")

get_fx_rate("USD","JPY")
```

---

# 10. Search Capability

支持：

```text
Web Search
News Search
Document Search
```

---

# 11. Render Capability

用于图形生成。

支持：

```text
Mermaid

PlantUML

Graphviz

SVG

PNG

Chart
```

---

示例：

用户：

```text
生成系统架构图
```

↓

```text
Render Capability
```

↓

```text
PNG
```

↓

Telegram发送图片

---

# 12. Weather Capability

支持：

```text
天气
空气质量
预报
```

---

# 13. Custom Capability

支持用户扩展。

目录：

```text
capabilities/custom/
```

---

# 14. Streaming System

## Token Streaming

支持：

```text
OpenAI

Claude

Gemini
```

---

流程：

```text
LLM Stream
 ↓
Stream Manager
 ↓
Telegram editMessage
```

---

## 更新频率

配置：

```yaml
stream:

  enabled: true

  update_interval_ms: 1000
```

---

## 长消息拆分

Telegram：

```text
4096字符限制
```

自动分页。

---

# 15. Tool Adapter

Capability 转 Tool。

```text
Capability
 ↓
Tool
```

---

例如：

```text
telegram_send_message
```

映射：

```text
Telegram Capability
```

---

# 16. MCP Adapter

非核心模块。

用于兼容标准 MCP。

```text
Capability
 ↓
MCP Adapter
 ↓
MCP Tool
```

---

支持：

```text
Claude Desktop

Cursor

OpenAI Agent SDK

外部MCP Client
```

---

# 17. 权限系统

Capability 级别权限。

```yaml
permissions:

  telegram:
    enabled: true

  finance:
    enabled: true

  render:
    enabled: true

  admin:
    enabled: false
```

---

高风险能力：

```text
Ban User
Delete Message
Kick User
```

单独授权。

---

# 18. 管理命令

普通：

```text
/status
/help
/reset
```

管理员：

```text
/reload
/restart

/memory
/dream

/replay

/capabilities
```

---

# 19. V1 范围

必须完成：

* Telegram Runtime
* Event Bus
* JSONL Event Store
* SQLite History Store
* Replay Engine
* Dream Engine
* Memory Router
* Agent Runtime
* Capability System
* Telegram Capability
* Finance Capability
* Streaming
* Tool Adapter

---

# 20. V2 规划

新增：

* MCP Adapter
* Web 管理后台
* Prometheus
* OpenTelemetry
* 多 Bot 实例
* 多 Agent
* 分布式 Worker

---

# 21. 推荐目录结构

```text
mortis/

core/
├── runtime/
├── eventbus/
├── eventstore/
├── replay/
├── memory/
├── dream/
├── router/
└── streaming/

capabilities/
├── telegram/
├── finance/
├── search/
├── render/
├── weather/
└── custom/

agent/
├── runtime/
├── session/
└── planner/

adapters/
├── tool/
└── mcp/

storage/
├── sqlite/
└── jsonl/

config/

tests/

plugin.py
```

如果按这份设计落地，Mortis 的定位就非常明确：

**Core（事实、记忆、Agent） + Capability（能力域） + Adapter（Tool/MCP兼容）**

这样未来新增图形渲染、GitHub、浏览器自动化、数据库查询、股票分析、甚至 CAD 渲染，都只是增加新的 Capability，而不会污染 Runtime、Dream 或 Memory 架构。
