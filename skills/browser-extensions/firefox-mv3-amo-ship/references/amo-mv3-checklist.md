# Firefox MV3 AMO 上架参考模板

## 1. 标准 `manifest.json` 合规骨架（含本地 WASM）

```json
{
  "manifest_version": 3,
  "name": "Your Extension Name",
  "version": "1.0.0",
  "description": "Concise description of what the extension does.",
  "icons": {
    "48": "icons/icon.svg",
    "96": "icons/icon.svg"
  },
  "browser_specific_settings": {
    "gecko": {
      "id": "your-extension@example.addon",
      "strict_min_version": "140.0",
      "data_collection_permissions": {
        "required": ["none"]
      }
    }
  },
  "permissions": ["activeTab", "scripting", "storage"],
  "host_permissions": ["<all_urls>"],
  "content_security_policy": {
    "extension_pages": "script-src 'self' 'wasm-unsafe-eval'; object-src 'self';"
  },
  "background": {
    "scripts": ["vendor/lib.min.js", "src/background.js"]
  },
  "action": {
    "default_title": "Open Extension"
  },
  "content_scripts": [
    {
      "matches": ["<all_urls>"],
      "js": ["src/content.js"],
      "run_at": "document_idle"
    }
  ]
}
```

## 2. 给 AMO 审核员的备注模板（Notes to Reviewer）

```text
1. Source Code: This extension is written in plain, unminified vanilla JavaScript with no build step, bundler, or obfuscation.
2. Third-party Libraries: The vendor/ directory contains unmodified official release files from <library>@<version>. All processing runs 100% locally offline with zero remote code execution.
3. How to Test: Open any regular webpage, click the toolbar icon (or press the shortcut), and verify the main workflow.
```

## 3. 提交前 6 项自检表

- [ ] `manifest.json` 包含 `data_collection_permissions` 且 `strict_min_version >= 140.0`。
- [ ] 自研代码零 `innerHTML` / `outerHTML` / `eval` / `new Function`。
- [ ] ZIP 压缩包根目录就是 `manifest.json`（不是多包了一层文件夹），路径全用 `/` 正斜杠。
- [ ] 已剔除测试页、开发笔记、`*.zip` 及未使用的冗余 `.wasm` 变体。
- [ ] 已备齐 128×128 PNG 商店图标（AMO 商店详情页表单常要求 PNG/JPG）。
- [ ] 填写清晰隐私政策，且与 `data_collection_permissions` 声明保持一致。
