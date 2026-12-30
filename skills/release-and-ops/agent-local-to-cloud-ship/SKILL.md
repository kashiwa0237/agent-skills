---
name: agent-local-to-cloud-ship
description: >-
  AI Agent 项目从 Jupyter Notebook 本地原型验证到模块化生产工程、安全打包与 Ubuntu 轻量云服务器 7×24 上线的全流程交付指南，同时包含本机 PowerShell 直连 GitHub 同步项目与 Skill 库的协作规范。覆盖：Notebook 转 src/<pkg>/ 清晰分层（configuration/state/tools/nodes/graph/logger + 顶层入口 + langgraph.json）、弃用跨线程易崩的 AsyncSqliteSaver 改用轻量 SQLite 会话表 + 单一常驻异步循环、Windows 免代理直连与 UTF-8 冒烟验收、代码与密钥物理分离打包、Ubuntu /tmp 上传 + chmod 600 .env + systemd 守护部署、单端唯一在线铁律，以及经由 Windows PowerShell Git Credential Manager 直接推送 GitHub 仓库与双向同步本地/云端 Skill 库。每当用户要把本地/Notebook Agent 项目工程化、部署到轻量云服务器、或在 PowerShell 中同步新项目与新 Skill 到 GitHub 时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: release-and-ops
  version: "1.0.0"
---

# AI Agent 本地验证到云端 7×24 上线与 PowerShell-GitHub 同步工作流

将本地（尤其是 Jupyter Notebook）跑通的 Multi-Agent 原型，零失误地转化为模块化生产工程并部署到 2核2G 轻量云服务器，同时通过本机 PowerShell 直连 GitHub 完成代码与 Skill 的双向同步。

## 一、 标准化工程转化（Notebook → 生产目录）

本地 Notebook 跑通核心逻辑后，不要把几百上千行代码塞进单个脚本，按以下清晰分层拆解（与 `book-finder-agent` 同源范式）：

```text
<project-root>/
├── feishu_bot.py            # 前端长连接入口 + Card 2.0 卡片 + 0-Token 快捷指令（/日志 /历史 /帮助）
├── langgraph.json           # LangGraph 标准图配置
├── requirements.txt         # 精简生产依赖
├── .env.example             # 环境变量模板（全留空，可安全入库/打包）
├── .gitignore               # 严格排除 .env / .venv/ / data/ / logs/ / tmp_*/ / *.zip / *.ipynb
└── src/<agent_pkg>/
    ├── configuration.py     # .env 加载、免国内代理设置、外部客户端初始化、LLM 与结构化 JSON 封装
    ├── state.py             # LangGraph 全局共享 State（带并发安全归约器）与 Pydantic Schema
    ├── tools.py             # 确定性 0-Token 工具层 + SQLite 缓存/历史/会话记忆
    ├── nodes.py             # 全部多智能体节点函数
    ├── graph.py             # StateGraph 条件分流 + dispatch 并行扇出/汇聚 + 统一调用入口
    └── logger.py            # JSONL AgentOps 运行日志与移动端 `/日志` 统计看板
```

## 二、 本地到云端 5 大必避工程坑

1. **会话记忆去脆弱化（防 `threads can only be started once`）**：生产环境中慎用跨线程复用的 `AsyncSqliteSaver`；改用独立的同步 `sqlite3` `session_memory` 表按 `thread_id` 存取每轮上下文，重启服务不丢记忆且零线程报错。
2. **单一常驻异步循环（防 `Event loop is closed`）**：当依赖 `curl_cffi` / `bilibili-api` 等绑定事件循环的异步客户端时，在主进程内启动唯一常驻后台 `AGENT_LOOP`，所有回调线程通过 `asyncio.run_coroutine_threadsafe(...)` 投递协程；不要每次请求反复 `asyncio.run()`。
3. **本机代理与 Windows 编码防坑**：若依赖全为国内直连接口（飞书、DeepSeek、B站、博查等），在 `configuration.py` 最顶部清理 `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` 并设 `NO_PROXY='*'`，防止本机代理导致 WebSocket 握手空 `TimeoutError`；Windows 试跑统一加 `-X utf8 -u` 防 GBK 编码崩溃。
4. **代码与密钥物理分离**：打包部署压缩包（`<project>-deploy.zip`）时**只打包** `feishu_bot.py`、`src/`、`langgraph.json`、`requirements.txt`、`.env.example`、`.gitignore`；严禁包含 `.env`、`.venv/`、`data/`、`logs/`、`*.ipynb`。云端通过 `/tmp` 上传（规避 Workbench 普通用户无 `/root` 权限坑），解压到 `~/<project>` 后单独写入 `.env` 并执行 `chmod 600 .env`。
5. **单端唯一在线铁律**：云端 `systemd` 启动并确认 `active (running)` 后，**必须立即关闭本机 Jupyter 内核和本地终端进程**，防止同一机器人 App ID 双端在线导致消息随机分流。

## 三、 本机 PowerShell 直连 GitHub 与 Skill 双端同步规范

本机 Windows PowerShell 环境已与 GitHub 账号建立凭据连接（Git Credential Manager），涉及开源发布或沉淀新 Skill 时遵循以下约定：

1. **Skill 双端同步位置**：
   - 本地运行加载目录：`~/.agents/skills/<skill-name>/`
   - 本地 GitHub 同步仓库：`<workspace>/agent-skills/skills/<category>/<skill-name>/`（并同步更新仓库根 `README.md` 索引表与 `marketplace.json`）
2. **PowerShell 推送流程**：
   - 先执行隐私自检（确保仓库文件不含本机盘符绝对路径、用户名、API Key、Cookie 或 `.env`）；
   - 在 PowerShell 中执行 `git status` → `git add` → `git commit` → `git push origin main` 完成云端同步，绝不将 Token 写入脚本或打印到日志。

## 四、 可复用打包与部署模板

需要复制即用的安全打包脚本、本机冒烟验证清单、Ubuntu 初始化与 `systemd` 7×24 守护配置模板时，读取 [references/deploy-checklist-and-templates.md](./references/deploy-checklist-and-templates.md)。
