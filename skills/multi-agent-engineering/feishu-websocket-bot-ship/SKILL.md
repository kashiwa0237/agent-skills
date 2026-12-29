---
name: feishu-websocket-bot-ship
description: >-
  基于飞书官方 lark-oapi WebSocket 长连接构建零公网端口移动端 AI 机器人，并完成 Ubuntu 轻量云服务器 systemd 7×24 小时守护部署。涵盖：免域名免备案长连接接入、3 秒回调超时异步线程解耦、message_id 幂等去重、原生位置消息（GCJ-02）持久化记忆、Card Schema 2.0 移动端窄屏卡片渲染、Windows UTF-8 编码防崩溃、0-Token 快捷指令分流，以及代码与 .env 物理分离的云端运维。每当用户要接入飞书机器人、渲染飞书交互卡片、或将 Python Bot 部署到阿里云/Ubuntu 7×24 运行时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: multi-agent-engineering
  version: "1.0.0"
---

# 飞书 WebSocket 长连接机器人开发与云端 7×24 部署指南

使用飞书官方长连接模式（服务器主动出站连接飞书），无需公网域名、无需 ICP 备案、无需开放服务器入站端口，极适合个人与团队快速上线移动端 AI Agent。

## 一、 飞书回调层 5 个必避工程坑

1. **严防 3 秒回调超时重推**：飞书事件回调超过 3 秒未返回会自动重推消息，导致 Agent 重复执行。回调入口必须立即完成 `message_id` 幂等去重（内存集合记录已处理 ID），并立刻通过 `threading.Thread(..., daemon=True).start()` 把耗时工作流丢入后台线程，主回调瞬间返回。
2. **原生手机定位直接对齐国内坐标**：接收 `msg_type == "location"` 时，飞书返回的 `longitude,latitude` 天然是国内 `GCJ-02` 坐标系，可直接喂给高德地图，无需额外坐标纠偏；按用户 `open_id` 持久化到本地 JSON，实现“发一次位置永久记忆”。
3. **0-Token 快捷指令前置拦截**：在唤醒 LLM 工作流之前，先拦截 `/日志`、`/书单`、`收藏 xxx`、`删除 xxx` 等确定性指令并直接返回文本，零延迟且零费用。
4. **Card Schema 2.0 移动端窄屏规范**：使用 `"schema": "2.0"` + `<text_tag color='green|turquoise|blue|neutral'>` 状态标签，正文精简排版避免手机端横向溢出或折叠。
5. **Windows 本地调试防 GBK 崩溃**：Windows 终端默认 GBK 编码，打印 Emoji 或生僻字会直接触发 `UnicodeEncodeError` 退出；本地启动务必加 `-X utf8 -u` 参数。

## 二、 阿里云 / Ubuntu 7×24 小时安全部署规范

1. **代码与密钥物理分离**：上传打包或 Git 推送时严格排除 `.env`、`.venv/`、`data/`、`logs/`；登录独享云服务器后，在项目根目录单独写入 `.env` 并执行 `chmod 600 .env` 锁死权限。
2. **Workbench 上传权限避坑**：部分云厂商网页终端默认以普通用户（如 `admin`/`ubuntu`）登录，上传文件到 `/root` 会报 `Permission denied`；统一先传到 `/tmp`，再解压至 `~/项目目录`。
3. **systemd 守护进程**：使用 `User=$(whoami)` 和 `$HOME` 动态生成 `.service` 配置，配合 `Restart=always`、`RestartSec=5` 与 `Environment="PYTHONUTF8=1"`，实现开机自启与异常 5 秒自动拉起。
4. **单端唯一在线铁律**：云端服务启动后，**必须立即停止本地电脑上同一 `App ID` 的机器人进程**，防止飞书将消息在双端间随机分流。

## 三、 参考配置模板

需要复制即用的 `systemd` 服务配置、常用运维命令及 Card Schema 2.0 卡片骨架时，读取 [references/systemd-and-card-v2.md](./references/systemd-and-card-v2.md)。
