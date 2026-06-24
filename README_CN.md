# Mortis (mortis-mutsumi-bot)

基于 Telegram 的 Agent Runtime。  
不是 bot —— 是寄生在 Telegram 里的 Agent 运行时。

## 快速开始

```bash
uv sync
uv run mortis init        # 创建 config/dev.yaml + workspace/*.md

export MORTIS_BOT_TOKEN=123456:ABC-DEF1234
export DEEPSEEK_API_KEY=sk-your-key

# 编辑个人配置
vi config/dev.yaml
vi config/workspace/user.md

uv run mortis --config config/dev.yaml run
```

## 开发 / 生产环境

```bash
uv run mortis --config config/dev.yaml run
uv run mortis --config config/prod.yaml run
```

配置使用 deep merge：`default.yaml` 作为基础，环境配置文件只覆盖需要改的字段，无需重复写。

## 命令

| 命令 | 权限 | 说明 |
|---|---|---|
| `/tg_id` | 公开 | 显示聊天 ID 和用户 ID |
| `/new` | 公开 | 清空当前聊天上下文 |
| `/status` | 管理员 | Bot 版本、运行时间、触发配置、活跃会话 |
| `/help` | 管理员 | 列出所有命令 |
| `/model` | 管理员 | LLM 模型、配置、余额、可用模型列表 |
| `/capabilities` | 管理员 | 列出已注册的能力 |
| `/restart` | 管理员 | 重新加载配置并重启（保留 --config 路径） |

## CLI

| 命令 | 用途 |
|---|---|
| `mortis init` | 从模板创建缺失的配置文件 |
| `mortis run` | 启动 bot（长轮询） |
| `mortis replay` | 从 JSONL 重放事件 |
| `mortis search` | SQLite FTS5 全文搜索消息 |
| `mortis merge` | 合并两个目录的数据（SQLite + JSONL） |

## 项目结构

```
mortis-mutsumi-bot/
├── mortis/
│   ├── config.py                  # Pydantic 配置 + YAML deep merge + 环境变量解析
│   ├── main.py                    # CLI 入口（click）+ 组件装配
│   ├── core/
│   │   ├── eventbus.py            # 异步发布/订阅事件总线（fire-and-forget）
│   │   ├── events.py              # 事件模型 + Telegram Update 解析
│   │   │                          # （sticker、编辑、回调、reaction、成员事件）
│   │   ├── runtime.py             # Telegram 长轮询，支持优雅关闭
│   │   └── streaming.py           # 原生 sendMessageDraft 流式
│   │                              # （Bot API 9.5+）含 debounce + editMessageText 降级
│   ├── agent/
│   │   └── runtime.py             # 会话管理、触发（mention/keyword/random/reply）
│   │                              # 命令、LLM 调度、上下文持久化
│   ├── capabilities/
│   │   ├── base.py                # Capability 抽象基类
│   │   ├── registry.py            # Capability 注册中心
│   │   └── telegram.py            # Telegram Bot API 能力（sendMessage、sendSticker 等）
│   ├── llm/
│   │   ├── client.py              # 基于 AsyncOpenAI 的 LLM 客户端
│   │   │                          # - streaming chat()，非流式 chat_complete()
│   │   │                          # - chat_with_tools() OpenAI 函数调用
│   │   │                          # - get_balance()、list_models()（DeepSeek 特有）
│   │   ├── context.py             # L1 上下文 → OpenAI 消息格式（system/user/assistant）
│   │   └── tools.py               # Capability → OpenAI function schema 转换
│   ├── tools/
│   │   ├── __init__.py            # ToolRegistry — 可插拔工具系统
│   │   └── sticker.py             # send_sticker 工具 — 查库 + Telegram 发送
│   └── storage/
│       ├── jsonl_store.py         # JSONL 只追加事件存储（按日期分区）
│       └── sqlite_store.py        # SQLite + FTS5 + stickers 贴纸库
├── config/
│   ├── default.yaml               # git 中唯一的配置文件 —— 基础配置
│   ├── dev.yaml                   # 开发环境覆盖（gitignore，init 创建）
│   ├── prod.yaml                  # 生产环境覆盖（gitignore，init 创建）
│   ├── dev.yaml                   # 开发环境覆盖（gitignore，init 创建）
│   └── workspace/                 # 人格文件（gitignore，init 创建）
│       ├── agent.md               # 执行契约 — 读、决、答
│       ├── soul.md                # 人格池（6 种 Mortis 人格）
│       ├── user.md                # 用户画像
│       └── tools.md               # 可用工具
├── tests/                         # 56 个测试
├── pyproject.toml                 # UV 项目配置
├── README.md                      # 英文版本
└── README_CN.md                   # 中文版本
```

## 数据流

```
Telegram Update → Event (Pydantic) → EventBus ─┬→ JSONL（永久存储）
                                                 ├→ SQLite + FTS5（搜索）
                                                 ├→ 贴纸库
                                                 └→ Agent 运行时
                                                       ↓
                                                  触发？（mention / keyword / reply / random）
                                                       ↓
                                                  上下文（每聊天滑动窗口）+ workspace/*.md
                                                       ↓
                                                  LLM + tools → 流式回复 + 贴纸
```

## 配置

| 文件 | 用途 |
|---|---|
| `config/default.yaml` | 基础配置（git 中唯一） |
| `config/dev.yaml` | 开发环境覆盖（gitignore） |
| `config/prod.yaml` | 生产环境覆盖（gitignore） |
| `config/dev.yaml` | 开发环境覆盖（gitignore） |
| `config/workspace/*.md` | Agent 人格（gitignore） |

`${ENV_VAR}` 在加载时自动解析。`mortis init` 从默认值创建缺失的文件。`git pull` 永不覆盖个人配置。

## 人格系统

编辑 `config/workspace/*.md` 塑造 Agent：

| 文件 | 用途 |
|---|---|
| `agent.md` | 执行契约 — 读、决、答 |
| `soul.md` | 6 种 Mortis 人格 |
| `user.md` | 用户画像 |
| `tools.md` | 可用工具 |

`/restart` 重新加载所有 workspace 文件。`/new` 仅清空聊天上下文。

## LLM 功能

- **Provider**: DeepSeek V4 Flash（OpenAI 兼容 API）
- **流式输出**: 原生 `sendMessageDraft`（Bot API 9.5+）— 平滑动画草稿
- **工具调用**: LLM 可调用 `send_sticker` 及其他已注册工具
- **思考模式**: 可配置 `thinking_enabled` + `reasoning_effort`（high/max）
- **上下文**: 富文本记录（角色、名字、回复链），bot 自我追踪
- **余额**: `/model` 显示 DeepSeek 账户余额和可用模型
- **每聊天持久化**: 上下文跨重启保留（JSONL 存每聊天）

## 触发条件

| 触发 | 说明 |
|---|---|
| 私聊 | 永远回复 |
| 关键词 | 消息包含任意 trigger 关键词 |
| 引用回复 | 回复 bot 自己的消息 |
| @mention | 消息中包含 @用户名 |
| 随机 | 配置的概率抽插嘴 |

## 贴纸系统

- 收到的贴纸自动记录到 `stickers` 表（file_id、emoji、set_name）
- `get_stickers_by_emoji("😊")` 按使用次数返回匹配贴纸
- LLM 工具 `send_sticker(emoji)` 查库后通过 `sendSticker` 发送
- 基于氛围：LLM 根据对话情绪选择合适的 emoji

## 工具系统

`mortis/tools/` 中有 `ToolRegistry`——无需修改 runtime 即可添加工具：

```python
# 1. mortis/tools/my_tool.py
MY_SCHEMA = {"type": "function", "function": {...}}
def make_executor(deps):
    async def execute(**kwargs): ...

# 2. main.py
tool_registry.register("my_tool", MY_SCHEMA, make_executor(...))
```

## 存储

- **JSONL**（`data/updates/YYYY/MM/DD.jsonl`）：所有 Telegram update，append-only
- **SQLite**（`data/mortis.db`）：消息 + FTS5 + 贴纸库
- **每聊天上下文**（`data/contexts/<session_key>.jsonl`）：滑动窗口，含角色、名字、回复链、bot 自我追踪

## 部署

```bash
# 新服务器
git clone <repo> && cd mortis-mutsumi-bot
uv sync
uv run mortis init
vi config/dev.yaml config/workspace/user.md
export MORTIS_BOT_TOKEN=xxx DEEPSEEK_API_KEY=sk-xxx
uv run mortis --config config/dev.yaml run

# 或用 systemd
cat > /etc/systemd/system/mortis.service << EOF
[Unit]
Description=Mortis
After=network.target
[Service]
Type=simple
User=root
WorkingDirectory=/path/to/mortis-mutsumi-bot
Environment="MORTIS_BOT_TOKEN=xxx"
Environment="DEEPSEEK_API_KEY=sk-xxx"
ExecStart=/root/.local/bin/uv run mortis --config config/dev.yaml run
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
systemctl enable --now mortis
```

## 更新日志

### 2026-06-24
- **修复 `mortis merge` SQLite 去重**: 修正 key 顺序 `(chat_id, message_id)` — 之前顺序颠倒导致全部作为重复插入
- **`.claude/` 加入 gitignore**
- **自动补全旧引用上下文**: 当用户引用上下文窗口外的消息时，runtime 自动查询 mortis.db 并将引用消息注入 LLM 上下文 — 无需 tool call
- **message_context 工具**: LLM 可通过 tool call 主动从 SQLite 拉取任意消息的上下文
- **消息内嵌回复上下文**: context records 中包含 `reply_to_message_id` + `reply_text` + `reply_chat_id`，格式化后 LLM 可直接看到被回复的内容
- **动态 chat_info**: LLM 收到当前 session/chat type 作为 system message（如 "Session: private:1828471572, Chat type: private"）
- **Tool 调用循环**: 按 OpenAI API 规范正确交错 assistant + tool 消息；tool 结果反馈给 LLM 支持多工具对话
- **Markdown 富文本解析**: bot 回复使用 `parse_mode="Markdown"`，LLM 输出中的粗体/斜体/代码块等格式会被 Telegram 客户端正确渲染

### 2026-06-23
- **Git 整洁**: 仓库内只有 `config/default.yaml`，其余 gitignore + `mortis init` 创建
- **Deep merge 配置**: 环境配置只覆盖，不重复
- **引用触发**: bot 被 reply 时自动回复
- **原生流式**: `sendMessageDraft`（Bot API 9.5+），含 editMessageText 降级
- **贴纸库**: 自动收录收到的贴纸，LLM 工具调用基于情绪发送
- **可插拔工具**: `mortis/tools/` 中的 `ToolRegistry` 模式
- **富文本上下文**: role、first_name、username、sender_tag、reply chain
- **bot 自我追踪**: bot 自己的回复以 `role=assistant` 写入上下文
- **命令不进上下文**: 在加入窗口前先检查是否为命令
- **命令**: `/tg_id`、`/new`、`/model`、`/restart`、`/status`、`/help`、`/capabilities`
- **管理员访问控制**: 空列表 = 锁定，公开命令（`/tg_id`、`/new`）
- **配置自动初始化**: `mortis init` 从默认值创建缺失文件
- **DeepSeek V4 Flash**: 流式 + 工具调用 + 思考模式
- **每聊天上下文持久化**: 通过 JSONL 跨重启保留

## TODO / 路线图

- [ ] Finance 能力（股票、黄金、外汇、加密货币）
- [ ] Search 能力（网页、新闻）
- [ ] Render 能力（图表、流程图）
- [ ] Weather 能力（天气查询）
- [ ] L2 / L3 记忆路由（SQLite 历史、记忆整理）
- [ ] MCP Adapter — 外部工具兼容
- [ ] Web 管理后台
- [ ] 多 Bot / 多 Agent 支持

## Issues

- **GitHub Issues**: 创建仓库后在此添加链接
