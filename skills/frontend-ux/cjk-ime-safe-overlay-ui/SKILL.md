---
name: cjk-ime-safe-overlay-ui
description: >-
  中文网页注入浮层 UI、无侵入文本/图片高亮、中文输入法（IME）拼写保护以及简繁双向等长检索的实战设计模式。专门解决在第三方网页中注入搜索框/工具条时最易踩的坑：打拼音选词时输入法框被抢触发或失焦打断、修改宿主 DOM 导致 React/Vue 网页崩溃、网页 CSS 污染插件样式、以及简繁中文互通搜索后精准异色高亮。每当开发网页注入式插件 UI、页面查找高亮工具、中文搜索框或简繁对照检索功能时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: frontend-ux
  version: "1.0.0"
---

# 中文输入法保护、无侵入浮层与简繁双向高亮模式

适用于浏览器扩展 Content Script、用户脚本及一切需要挂载在第三方网页之上的交互工具。

## 一、 中文输入法（IME）完整保护（必做）

未处理 IME 合成事件的实时搜索框，在用户输入中文拼音（如 `p` → `pu`）时会立刻触发搜索、页面滚动甚至截屏，导致打不出汉字。

1. **三事件配合**：
   - `compositionstart`：标记 `isComposing = true`，立刻取消尚未执行的防抖定时器。
   - `compositionend`：标记 `isComposing = false`，用上屏后的最终汉字执行检索。
   - `input` 与 `keydown`：首行判断 `if (event.isComposing || isComposing) return;`——同时防止在拼音候选框里按 `Enter` / `Esc` 误触发跳转或关闭浮层。
2. **截屏避让严禁用 `visibility: hidden` 或 `display: none`**：
   - 将包含 `<input>` 的浮层设为 `visibility: hidden` 会让浏览器立刻使输入框失焦（blur），强行关闭中文输入法候选框！
   - **正确做法**：截屏前将浮层宿主改设为 `opacity: "0"`（等 `requestAnimationFrame` 两帧后截屏，再恢复 `opacity: "1"`）。画面透明无遮挡，同时 100% 保留光标焦点与输入法状态。

## 二、 零侵入网页高亮层与 Shadow DOM 隔离

- **样式隔离**：浮层 UI 与高亮覆盖层分别挂载独立自定义元素的 `attachShadow({ mode: "open" })`，自带 `@media (prefers-color-scheme: dark)` 自适应浅/深色主题，绝不被宿主网页 CSS 污染。
- **绝不改写原网页 DOM**：不要用 `<mark>` 强行包裹原网页文本节点（极易破坏 React/Vue/SPA 虚拟 DOM 导致页面报错）。
  - 使用 `TreeWalker(document.body, NodeFilter.SHOW_TEXT)` 查找匹配下标，渲染时用 `Range.getClientRects()` 实时读取屏幕矩形坐标，在顶层 `position: fixed; inset: 0; pointer-events: none` 覆盖层中用 `DocumentFragment` 一次性绘制高亮块。
  - 监听 `scroll`（`capture: true, passive: true`）与 `resize`，用 `requestAnimationFrame` 节流重绘，且只绘制当前视口内的矩形，保持 60 帧丝滑。
- **图文分层视觉反馈**：普通文本用柔和半透明底色高亮；命中图片使用**整图外围虚线高亮方框**（`border: dashed` + 外晕 `box-shadow`）定位整张图，同时在图内命中词句绘制精准词框并单独开放 `pointer-events: auto; cursor: copy` 支持点击一键复制。

## 三、 简繁双向对照与等长异色高亮

- **等长单码元映射原则**：从 OpenCC 标准 `TSCharacters.txt` 筛选仅位于 BMP 平面（`trad.length === 1 && simp.length === 1 && trad !== simp`，且排除候选集含自身的高频简体正字）的映射对，建立 `tradToSimpMap`。
- **为什么必须严格等长**：将搜索词和原文同步执行 `toSimplified()` 后再做 `indexOf` 匹配，由于每个字 1 对 1 映射，命中下标 `hitIndex` 与长度 `needle.length` **与原文 UTF-16 索引 100% 对齐**，不会产生任何高亮偏移。
- **异色标注**：匹配成功后切出对应区间的真实原文 `original.slice(hitIndex, hitIndex + needle.length)`，检测是否包含 `tradToSimpMap.has(ch)`；命中繁体则切换为专属配色（如紫色文字高亮 + 紫色发光虚线图片框），一眼区分简繁。
