---
name: firefox-mv3-amo-ship
description: >-
  Firefox Manifest V3 (MV3) 浏览器扩展工程规范与 Mozilla Add-ons (AMO) 商店一次过审实战指南。覆盖 Firefox MV3 独有坑点：data_collection_permissions 必填声明、strict_min_version 兼容、无远程代码 CSP 与本地 WASM 合规配置、activeTab + scripting 动态兜底注入、零 innerHTML 安全编码、以及避免复杂源码复现审核的原生发布策略。每当用户开发、调试、打包或准备上架 Firefox 扩展（AMO / addons-linter）时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: browser-extensions
  version: "1.0.0"
---

# Firefox MV3 扩展开发与 AMO 一次过审指南

本技能沉淀自真实 Firefox 扩展从零开发并一次通过 AMO 审核上线的工程实践，专门规避 `addons-linter` 报错与人工审核驳回。

完整 `manifest.json` 模板与审核员备注模板见 [references/amo-mv3-checklist.md](./references/amo-mv3-checklist.md)。

## 一、 AMO 审核必过红线（2025/2026 现行规范）

1. **必须声明 `data_collection_permissions`**（否则 `addons-linter` 直接报 Error 拦截）：
   - 不收集任何用户数据时，在 `browser_specific_settings.gecko` 中显式写明：
     ```json
     "strict_min_version": "140.0",
     "data_collection_permissions": {
       "required": ["none"]
     }
     ```
   - `strict_min_version` 需设为 `140.0` 及以上（Firefox Desktop 140 起原生支持该字段）；桌面端扩展上传时取消勾选 Firefox for Android 即可消除 Android 142 警告。
2. **严禁任何远程代码加载与危险 CSP**：
   - 所有第三方库（`.js`、`.wasm`、模型数据）必须全量本地打包，通过 `browser.runtime.getURL(...)` 加载，并列入 `web_accessible_resources`。
   - 仅当使用本地 WebAssembly 时才配置 CSP，**不要写 `unsafe-eval`，也不要多余添加 `worker-src blob:`**（会触发 `allows remote code execution` 敏感警告）：
     ```json
     "content_security_policy": {
       "extension_pages": "script-src 'self' 'wasm-unsafe-eval'; object-src 'self';"
     }
     ```
3. **自研代码必须 0 安全警告**：
   - 禁止使用 `innerHTML`、`outerHTML`、`document.write`、`eval`、`new Function`。
   - 所有界面节点一律用 `document.createElement`、`document.createElementNS`（SVG 图标）与 `textContent` / `replaceChildren()` 安全构建。

## 二、 Firefox MV3 独有架构坑点与解法

1. **点击图标无反应（MV3 默认不自动注入已打开/未授权标签页）**：
   - 仅靠 `manifest.json` 的 `content_scripts` 在 Firefox MV3 中对“安装前已打开的标签页”或“尚未手动授权 `<all_urls>` 的页面”不会生效。
   - **标准解法**：在 `permissions` 中申请 `activeTab` + `scripting`。点击图标时先 `tabs.sendMessage`；若捕获接收端不存在异常，立刻用 `browser.scripting.executeScript({ target: { tabId }, files: [...] })` 动态注入后再重试发消息。
   - 若在受保护系统页（如 `about:debugging`、`addons.mozilla.org`）注入失败，用 `browser.action.setBadgeText` 短暂闪现 `!` 提示，避免无反馈。
2. **后台运行重任务（如 WASM Worker）**：
   - Firefox MV3 原生支持 `background.scripts`（Event Page 模式），比纯 Service Worker 更容易运行本地 Web Worker 与离屏 `<canvas>`，且完全不受宿主网页 CSP 限制。

## 三、 极速过审策略（零基础/轻量扩展强烈推荐）

- **纯原生未混淆 JS 架构**：对于中小体量扩展，直接用干净的原生 JS 编写（无 Webpack/Vite 打包混淆），提交 AMO 时在“是否需要提交源代码”可直接选 **否（No）**，无需准备二次构建脚本，大幅降低驳回风险。
- **第三方库保持原版一字不改**：若引用官方发布版压缩库（如 `tesseract.min.js`）触发少量 `Function` 警告，**绝不要魔改该库**，而是在 AMO 的 **Notes to Reviewer** 中写明精确版本号、官方来源与无远程执行说明。
- **ZIP 打包规范**：压缩包内所有路径必须使用正斜杠 `/`（Windows PowerShell 打包时务必显式替换 `\` 为 `/`），根目录直接是 `manifest.json`，排除测试页与开发文档。
