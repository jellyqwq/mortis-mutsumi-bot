# Mortis (mortis-mutsumi-bot)

基于 Telegram 的 Agent Runtime。  
不是 bot —— 是寄生在 Telegram 里的 Agent 运行时。

## 快速开始

```bash
uv sync

# 设置 API 密钥
export MORTIS_BOT_TOKEN=123456:ABC-DEF1234
export DEEPSEEK_API_KEY=sk-your-key

# 启动
uv run mortis run
```

## 开发 / 生产环境

```bash
uv run mortis --config config/dev.yaml run
uv run mortis --config config/prod.yaml run
uv run mortis --config config/local.yaml run   # 个人配置，不入 git
```

## 命令

| 命令 | 权限 | 说明 |
|---|---|---|
| `/tg_id` | 公开 | 显示当前聊天 ID 和用户 ID |
| `/new` | 公开 | 清空当前聊天上下文 |
| `/status` | 管理员 | Bot 版本、运行时间、触发配置 |
| `/help` | 管理员 | 列出所有命令 |
| `/model` | 管理员 | LLM 模型、余额、可用模型列表 |
| `/capabilities` | 管理员 | 列出已注册的能力 |
| `/restart` | 管理员 | 重新加载配置并重启 |

## 项目结构

```
mortis-mutsumi-bot/
├── mortis/                        # 应用包
│   ├── __init__.py
│   ├── config.py                  # Pydantic 配置模型 + YAML 加载
│   ├── main.py                    # CLI 入口（click）
│   ├── core/
│   │   ├── eventbus.py            # 异步发布/订阅事件总线
│   │   ├── events.py              # 事件模型 + Telegram Update 解析
│   │   ├── runtime.py             # Telegram 长轮询运行时
│   │   └── streaming.py           # Token 流式 → Telegram editMessage
│   ├── agent/
│   │   └── runtime.py             # 会话管理、触发检测、命令、LLM 调度
│   ├── capabilities/
│   │   ├── base.py                # Capability 抽象接口
│   │   ├── registry.py            # Capability 注册中心
│   │   └── telegram.py            # Telegram Bot API 能力封装
│   ├── llm/
│   │   ├── client.py              # 异步 LLM 客户端（OpenAI 兼容）
│   │   ├── context.py             # L1 上下文 → OpenAI 消息格式
│   │   └── tools.py               # Capability → OpenAI function schema
│   └── storage/
│       ├── jsonl_store.py         # JSONL 事实存储（只追加）
│       └── sqlite_store.py        # SQLite + FTS5 全文检索
├── config/
│   ├── default.yaml               # 共享默认值（提交 git，无秘密）
│   ├── dev.yaml                   # 开发环境
│   ├── prod.yaml                  # 生产环境
│   ├── local.yaml                 # 个人配置（gitignore）
│   └── workspace/
│       ├── agent.md               # 行为规则、执行契约
│       ├── soul.md                # 人格定义
│       ├── user.md                # 用户画像
│       └── tools.md               # 可用工具
├── tests/
│   ├── test_eventbus.py
│   ├── test_integration.py
│   ├── test_llm.py
│   └── test_runtime.py
├── pyproject.toml
├── TODO.md                        # 架构设计文档
├── README.md                      # English version
└── README_CN.md                   # 中文版本
```

## 数据流

```
Telegram Update → Event (Pydantic) → EventBus ─┬→ JSONL 存储（永久）
                                                 ├→ SQLite 存储（FTS5）
                                                 └→ Agent Runtime
                                                       ↓
                                                  触发？（mention/keyword/random）
                                                       ↓
                                                  构建上下文 + workspace/*.md
                                                       ↓
                                                  LLM (DeepSeek) → 流式回复
```

## 配置

| 文件 | 用途 |
|---|---|
| `config/default.yaml` | 共享默认值（提交 git，无秘密） |
| `config/dev.yaml` | 开发环境 |
| `config/prod.yaml` | 生产环境 |
| `config/local.yaml` | 个人覆盖（gitignore） |
| `config/workspace/*.md` | Agent 人格与行为（提交 git） |

环境变量（`${VAR}`）在加载时自动解析。

## 人格系统

编辑 `config/workspace/` 下的文件来塑造 Agent 的行为：

| 文件 | 用途 |
|---|---|
| `agent.md` | 执行契约 — 如何阅读上下文、决策、回复 |
| `soul.md` | 人格池 — 6 种 Mortis 人格及语气规则 |
| `user.md` | 用户画像 — bot 在和谁说话 |
| `tools.md` | 可用工具和能力 |

修改后 `/restart` 生效。`/new` 命令清空聊天上下文，不重载人格。

## 运行测试

```bash
uv run pytest
```

## 更新日志

### 2026-06-22
- **LLM**: DeepSeek V4 Flash 集成，支持流式回复
- **人格**: nanobot 风格 workspace markdown 文件（agent/soul/user/tools）
- **命令**: `/tg_id`、`/new`、`/model`、`/restart`、`/status`、`/help`、`/capabilities`
- **上下文**: 按聊天持久化 JSONL，重启不丢失
- **权限**: 用户级管理员访问控制
- **配置**: 多环境（dev/prod/local）支持，环境变量替换
- **存储**: JSONL 事件存储 + SQLite FTS5 全文检索
- **流式**: Token 级别 Telegram 消息编辑

## TODO

完整架构路线图见 [TODO.md](TODO.md)。

重点待办：
- [ ] Finance 能力（股票、黄金、外汇、加密货币）
- [ ] Search 能力（网页、新闻搜索）
- [ ] Render 能力（图表、流程图）
- [ ] Weather 能力（天气查询）
- [ ] Dream Engine — 定期记忆整理
- [ ] Memory Router — L1/L2/L3 记忆路由
- [ ] MCP Adapter — 外部工具兼容
- [ ] Web 管理后台
- [ ] 多 Bot / 多 Agent 支持

## Issues

- **GitHub Issues**: 创建仓库后在此添加链接
- **本地跟踪**: 见 `TODO.md` 设计决策与路线图
