---
name: safe-release-and-github-ship
description: >-
  从本地开发版到干净发布包与 GitHub 开源上线的标准化工程交付流水线。包含：开发学习版（带详细注释）与零注释发布版双目录隔离、词法状态机安全剥离代码注释（不破坏 URL/正则/模板字符串）、开源前强制隐私与本机路径脱敏审查、真实无头浏览器端到端验收、以及 Windows PowerShell 经 Git Credential Manager 安全建库与推送（零 Token 泄漏）。每当用户要把项目去注释打包、做开源前隐私检查、或直接通过终端将项目开源推送到 GitHub 时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: release-and-ops
  version: "1.0.0"
---

# 安全发布、隐私脱敏与 GitHub 一键开源工作流

用于把本地开发中的项目，零失误、零隐私泄漏地转化为可直接上架或公开开源的最终版本。

## 一、 双目录隔离原则（保护学习资料，发布保持干净）

当开发源码保留了大量教学/逐行注释、本地测试页或 AI 交接笔记时，**不要直接破坏原开发目录**：
- 保留原开发目录作为本地备份与学习版；
- 另建干净的发布目录（如 `<project>-release` 或 `<project>-GitHub`），仅拷贝最终产物并执行去注释与脱敏，打包生成 `.zip` 或初始化 Git 仓库。

## 二、 词法级安全去注释（严禁粗暴正则替换）

直接用简单正则 `//.*` 删注释会误伤代码中的 `"https://..."`、`startsWith("//")` 和正则表达式字面量。
- 优先使用本技能附带的确定性词法状态机脚本 [scripts/strip_comments.ps1](./scripts/strip_comments.ps1) 处理 `.js` / `.svg` / `.html` 文件：
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts/strip_comments.ps1 -InputFile src/app.js -OutputFile dist/app.js
  ```
- **不要压缩混淆**：保持清晰缩进与换行，便于开源社区阅读和商店人工代码审核。
- 去注释后务必重新执行真实语法与功能测试验证等价性。

## 三、 开源前强制隐私与冗余文件审查

上传 GitHub 或商店前，必须运行 [scripts/privacy_audit.ps1](./scripts/privacy_audit.ps1) 或执行全面扫描：
```powershell
powershell -ExecutionPolicy Bypass -File scripts/privacy_audit.ps1 -TargetDir ./release-repo
```
必须确认以下 **5 类风险全部归零**：
1. **本机身份与路径**：Windows/macOS 用户名、`C:\Users\...`、`/Users/...`、本地盘符路径（`D:\...`、`Desktop`）。
2. **机密凭据**：API Key、Token、密码、私钥、真实个人邮箱。
3. **内部开发垃圾**：AI 交接记忆文档（如 `PROJECT_MEMORY.md`）、内部草稿、打包产物（`*.zip`、`*.xpi`）、未使用的大体积二进制文件。
4. **Git 提交身份隐私**：检查 `git config user.email`，优先使用 GitHub 官方匿名保护邮箱（`<user>@users.noreply.github.com`）。
5. **标准开源三件套齐全**：精炼美观的 `README.md`（写清痛点、核心作用、快速使用）、`LICENSE`（如 MIT）、`.gitignore`（以及面向终端用户产品时的 `PRIVACY.md`）。

## 四、 PowerShell 安全连接 GitHub 建库并推送

当本机已安装 `git` 并启用 `credential.helper=manager`（Windows Git Credential Manager）时：
1. 在本地完成 `git init -b main`、`git add .`、`git commit`。
2. 如无 `gh` CLI，可在内存中调用 `git credential fill`（输入 `protocol=https`、`host=github.com`）安全读取本机已授权凭据，通过 GitHub REST API `POST https://api.github.com/user/repos` 建库并 `git push -u origin main`。
3. **绝对安全铁律**：脚本中严禁将 Token/Password 写入临时文件或打印到任何控制台日志，操作结束后只输出公开仓库 URL。
