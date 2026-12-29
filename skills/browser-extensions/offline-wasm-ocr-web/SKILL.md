---
name: offline-wasm-ocr-web
description: >-
  浏览器端纯本地离线 WebAssembly OCR（以 Tesseract.js v5 为例）的工程落地与复杂网页图片（如视频封面、AVIF/WebP、防盗链图床、深色亮字海报）识别优化指南。涵盖全离线打包瘦身、captureVisibleTab 截屏精准裁剪绕过防盗链与 AVIF 解码限制、PSM 11 稀疏文本与亮字抽离双通道预处理、中文空格合并与归一化坐标对齐、以及轻量内存按需回收策略。每当需要在浏览器或扩展中实现离线图片文字识别、截图 OCR、视频封面识别或解决本地 OCR 卡顿/占内存/识别不到问题时触发本技能。
license: MIT
metadata:
  author: kashiwa0237
  category: browser-extensions
  version: "1.0.0"
---

# 浏览器端离线 WASM OCR 与复杂网页图片识别实战

本技能总结了在浏览器扩展中稳定运行离线 Tesseract.js v5、攻克复杂图床（如 B 站 `.avif` 封面与防盗链）并将待机内存压至接近零的完整工程方案。

## 一、 全离线初始化与体积瘦身

1. **必备离线配置**：严禁走默认 CDN，必须全部指向本地打包路径并关闭 Blob Worker 与重复缓存：
   ```javascript
   const worker = await Tesseract.createWorker("chi_sim+chi_tra+eng", 1, {
     workerPath: browser.runtime.getURL("vendor/tesseract/worker.min.js"),
     corePath: browser.runtime.getURL("vendor/tesseract/core"),
     langPath: browser.runtime.getURL("vendor/tesseract/lang"),
     workerBlobURL: false,
     cacheMethod: "none"
   });
   ```
2. **安装包体积直接减半**：当固定使用 `OEM = 1`（LSTM 模式）配合 `tessdata_fast` 4.0.0 语言包时，`core/` 目录只需保留 `tesseract-core-lstm.wasm*` 与 `tesseract-core-simd-lstm.wasm*` 4 个文件，移除非 LSTM 变体可直接省去约 16 MB 体积。

## 二、 破局真实网页抓图：截屏精准裁剪 + Fetch 兜底

真实网站（如视频站、社区瀑布流）常导致直接 `fetch()` + OCR 失败，原因包括：① `.avif` / 新版 `.webp` 无法被 Tesseract 内置解码器直接读取；② 图床防盗链返回 403；③ `<picture>` 或 CSS 背景图地址复杂。

- **优先方案（降维打击）**：借助浏览器原生 `tabs.captureVisibleTab(windowId, { format: "png" })` 一次性抓取当前屏幕高清画面，结合前端上报的可见图片矩形 `rect` 与 `devicePixelRatio`，在后台直接从截屏位图中裁剪出各张可见图——**100% 免疫 AVIF、防盗链 403、登录态限制与 CSS 背景图**。
- **兜底方案**：若截屏不可用，回退到 `fetch(url, { referrerPolicy: "no-referrer" })`（失败再试 `credentials: "include"`）并用 `createImageBitmap(blob)` + `<canvas>` 统一转码成标准 PNG。

## 三、 提升海报/视频封面识别率的双通道预处理

默认文档模式（PSM 3）假设整图是白纸黑字 Word 文档，在花哨视频封面上极易漏检：
1. **切换稀疏文本模式**：`await worker.setParameters({ tessedit_pageseg_mode: "11" })`（`SPARSE_TEXT`）。
2. **合理缩放画布**：小封面图放大至最长边约 `820~960px`（既清晰又比 1600px 快 2~3 倍、省一半内存）。
3. **双通道互补（专治深色花哨封面亮白/亮黄大字）**：
   - 通道 1：原色适度缩放图（处理白底黑字、文档截图极快）；
   - 通道 2：当第一轮有效字数偏少（`< 5`），或图像平均亮度偏暗（`avgLum < 135`）且检出汉字 `< 6` 时，提取高亮度白色/亮黄色像素涂成纯黑字、暗色杂乱背景刷白，补识第二轮并按垂直位置去重合并。

## 四、 中文匹配与坐标精准对齐

- **去汉字间多余空格**：Tesseract 识别中文常在字间插空格（如 `"人 工 智 能"`）。按行构建紧凑字符串：相邻字符任一为 CJK 汉字时不插空格，英文词间保留空格，同时维护 `charToWordIndex[]` 数组反查命中区间覆盖的所有 `word.bbox`。
- **返回 0~1 归一化比例坐标（`nbbox`）**：后台把词框除以识别画布宽高（裁剪子图则映射回整图比例），前端直接乘以图片实时 `getBoundingClientRect()` 宽高，彻底解决缩放与响应式布局漂移。

## 五、 轻量内存管理铁律

- **绝不启动即全页狂扫**：仅在用户输入关键词（防抖 `500ms`）或主动点击扫描时，只扫当前视口内可见图片（设单批上限如 12~14 张），并严格串行队列执行。
- **即用即毁**：每次用完 `ImageBitmap` 立刻 `.close()`、临时 `<canvas>` 宽高归零；识别空闲 **45 秒**或关闭界面 **15 秒**后主动调用 `worker.terminate()`，让待机内存回落至几 MB。
