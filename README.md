<div align="center">
  <h1>Agent Skills Collection</h1>
  <p><strong>个人实战沉淀的 AI Agent Skills 收藏库</strong><br />遵循开放 Agent Skills 标准（Progressive Disclosure：<code>SKILL.md</code> + <code>references/</code> + <code>scripts/</code>）</p>
  <p>
    <img src="https://img.shields.io/badge/Standard-Agent%20Skills-0060DF?style=flat-square" alt="Agent Skills Standard" />
    <img src="https://img.shields.io/badge/Skills-5-00875A?style=flat-square" alt="5 Skills" />
    <img src="https://img.shields.io/badge/License-MIT-7C3AED?style=flat-square" alt="MIT License" />
  </p>
</div>

---

## 为什么建立这个仓库

记录在真实项目开发与上架实战中趟出来的**非显而易见的硬坑、合规红线与可复用工程流水线**，沉淀为模块化、可跨平台加载的 Agent Skills，让未来的新项目少踩重复的坑。

首批 Skills 提炼自 [SightFind](https://github.com/kashiwa0237/SightFind)（已上线 Firefox 官方商店的离线图文查找扩展）从立项到上架开源的全过程。

---

## 技能分类目录 / Skills Catalog

### 1. 产品规划与立项 (`skills/product-planning/`)

| Skill | 解决的核心痛点 | 附带资源 |
| :--- | :--- | :--- |
| **[project-feasibility-gate](./skills/product-planning/project-feasibility-gate/SKILL.md)** | 新项目动工前强制查竞品、评难度/可行性/必要性，避免重复造轮子与高成本踩坑 | — |

### 2. 浏览器扩展与本地 AI (`skills/browser-extensions/`)

| Skill | 解决的核心痛点 | 附带资源 |
| :--- | :--- | :--- |
| **[firefox-mv3-amo-ship](./skills/browser-extensions/firefox-mv3-amo-ship/SKILL.md)** | 规避 Firefox MV3 独有暗坑（`data_collection_permissions`、`activeTab+scripting` 注入、本地 WASM CSP、零警告编码）实现 AMO 一次过审 | `references/amo-mv3-checklist.md` |
| **[offline-wasm-ocr-web](./skills/browser-extensions/offline-wasm-ocr-web/SKILL.md)** | 解决离线 WASM OCR 在真实网页的 AVIF/防盗链 403、深色花哨封面漏检、汉字空格与高内存占用问题 | — |

### 3. 前端交互与中文体验 (`skills/frontend-ux/`)

| Skill | 解决的核心痛点 | 附带资源 |
| :--- | :--- | :--- |
| **[cjk-ime-safe-overlay-ui](./skills/frontend-ux/cjk-ime-safe-overlay-ui/SKILL.md)** | 根治中文拼音输入法被打断/截屏失焦、Shadow DOM 零侵入高亮与简繁双向等长异色标注 | — |

### 4. 发布打包与安全开源 (`skills/release-and-ops/`)

| Skill | 解决的核心痛点 | 附带资源 |
| :--- | :--- | :--- |
| **[safe-release-and-github-ship](./skills/release-and-ops/safe-release-and-github-ship/SKILL.md)** | 学习版/发布版隔离、词法级安全去注释、开源前隐私/路径扫描与 PowerShell 安全建库推送 | `scripts/strip_comments.ps1`<br />`scripts/privacy_audit.ps1` |

---

## 如何使用 / How to Use

每个 Skill 都是独立自包含的目录，直接将单个技能文件夹复制到对应 AI 工具的全局或项目级 `skills/` 目录即可自动发现：

- **Antigravity**：`~/.agents/skills/<skill-name>/` 或项目内 `.agents/skills/<skill-name>/`
- **Claude Code**：`~/.claude/skills/<skill-name>/`
- **Cursor**：`.cursor/skills/<skill-name>/`

---

## 设计原则（参考社区最佳实践）

1. **三层渐进式披露（Progressive Disclosure）**：仅在启动时注入 `name` 与 `description`，命中任务后加载精炼 `SKILL.md`，重型模板与脚本按需读取执行，节省上下文 Token。
2. **强触发描述（Pushy Descriptions）**：每个 `description` 均明确写入具体触发场景与关键词，避免模型漏触发。
3. **确定性逻辑脚本化**：将词法去注释、隐私正则审计等不允许出错的步骤封装在 `scripts/` 中直接执行。
4. **严格隐私脱敏**：所有技能与脚本均不含任何本机路径、用户名或敏感凭据。
