# ACS-21A：Lens Cap 结构化提取服务规范（`acs.lens/1`）

- 状态：生效（Spark Linux ARM64 已验证；AutoScape 仓改链共享实现与独立 `auto-lens` 产品仓集成待对应产品仓推进）
- 合同版本：`acs.lens/1`
- 提供方：`os-desktop:acs-lens`（`host/desktop/src/acs_lens.rs`）
- 依据：[Design 14 AutoLens](../../design/14-autolens.md)、[ACS 路线图 ACS-21A](../../roadmaps/autoos-capability-system.md#acs-21)、[DEBTS#acs-lens-notes](../../plans/DEBTS.md#acs-lens-notes)

## 1. 定位与边界

`acs.lens/1` 是 AutoOS 会话内提供的**纯结构化信息提取能力**（Lens Cap）：

- **离线优先（`offline_only = true`）**：不发起任何网络请求，不上传任何正文或摘要。
- **无 UI（`zero_ui = true`）**：不弹窗、不拉起独立窗口或常驻守护进程。
- **无索引写入（`zero_index_write = true`、`hybrid_memory_index = false`）**：纯提取不向页面记忆、搜索索引或 Notes 写入任何数据；跨应用文字交接归 `ACS-21B`，截图与 OCR 归 `ACS-21C`。
- **诚实能力报告（`live_ocr = false`）**：未挂载离线 OCR 引擎时明确声明 `live_ocr: false`，绝不将结构化摘要冒充 OCR 文本。
- **派生 SVG 明示分离**：兼容 AutoScape 044/048 的区域 SVG 卡片显式标记为 `artifact_kind = "derived_svg_card"` 与 `is_raw_pixel_screenshot = false`，绝不冒充 `acs.screenshot/1` 真实像素截图。

## 2. 发现与最小权限授权

| 字段 | 约束 |
|---|---|
| `contract` | `"acs.lens/1"` |
| `provider_id` | `"os-desktop:acs-lens"` |
| 允许调用方白名单 | `auto-scape`、`auto-lens`、`018-book-reader`、`desktop-host` |
| 来源通道 | `browser_context_menu`、`browser_mcp`、`lens_app`、`reader_app`、`host_verify` |

- 调用方标识必须满足严格 ID 规范（`[A-Za-z0-9._-]`，长度 1..=64，禁止 `.` / `..` / 连续 `..` / 前后空白 / 控制字符）。
- 不在白名单内的调用方一律 fail-closed 返回 `unauthorized_caller`。

## 3. AutoScape 044/048 结构化提取兼容契约

`extract_lens_context(url, title, body)` 对同一输入在浏览器菜单、MCP 与独立 Lens 通道产出确定性结构：

1. **标题（`headings`）**：解析 `#`..`######` Markdown 标题为 `(level, text)`，并将标题文本计入 `plain_lines`。
2. **围栏代码块（`code_blocks`）**：解析 ` ```lang ... ``` ` 为 `(lang, code)`；围栏内文本不计入标题、链接与 `plain_lines`。
3. **链接（`links`）**：同行循环解析所有 `[label](target)`（忽略空 label 或空 target）。
4. **双语关键词（`keywords`）**：对 `"{title} {plain_lines.join(' ')}"` 执行 `tokenize_multilingual`（小写 ASCII 词 `len >= 2` + CJK 单字与双字 bigram），过滤 `chars().count() >= 2`，按频次降序、词典序升序取前 10 项。
5. **摘要（`summary`）**：取 `plain_lines.join(" ")` 前 240 个 Unicode 字符。
6. **来源哈希（`source_hash`）**：对原始 `body` 字节计算真实 SHA-256 小写十六进制摘要。
7. **输入上限**：`url <= 4096` 字节（禁止 NUL/CR/LF）、`title <= 1024` 字节、`body <= 256 KiB`、`note <= 4096` 字节。

## 4. 隐私与敏感页面写前门禁

以下场景视为受保护隐私上下文（`persistence_allowed = false`）：

- `in_private == true`（无痕/隐私会话）。
- `url` 小写后包含敏感标记：`login`、`signin`、`sign-in`、`oauth`、`checkout`、`payment`、`password`、`passwd`、`token`、`bank`、`billing`、`2fa`、`mfa`、`vault`、`secret`。

门禁行为：
- 纯内存提取（`persist_requested = false`）：允许返回结构化视图，同时明确标记 `privacy.persistence_allowed = false`、`privacy.index_written = false`，且零落盘。
- 请求持久化（`persist_requested = true`）或调用 `render_derived_svg_card`：**在创建任何目录或写入任何文件之前**立即返回 `privacy_refused`，确保输出目录 0 新建目录、0 写入文件。

## 5. 派生 SVG 卡片安全契约

- 输出文件位于 `<out_dir>/lens/<capture_id>.svg`，`<out_dir>` 及所有祖先路径均须通过防符号链接与防 `..` 校验；目录权限 `0o700`，文件采用同目录临时文件 + `0o600` + 原子重命名落盘。
- SVG 所有用户文本字段（标题、URL、坐标系统、摘要、备注）均做完整 XML 实体转义（`&`、`<`、`>`、`"`、`'`）。
- SVG 内嵌 `<metadata>artifact_kind=derived_svg_card;is_raw_pixel_screenshot=false;pixel_provider=acs.screenshot/1</metadata>`。

## 6. 无内容审计与 CLI 入口

- 审计日志（`MAX_LENS_AUDIT_EVENTS = 1024`）仅记录计数、通道、结果码与布尔门禁，绝不记录 URL、标题、正文、摘要、关键词、备注或宿主路径。
- `--state-dir` 审计存储使用内核 `File::try_lock()`、Unix `(dev, ino)` TOCTOU 校验、`0o600` 权限与损坏文件 `.corrupt.bak` 隔离。
- CLI 入口：`ui-desktop --acs-lens-op <discover|extract|render-svg-card|audit-tail>` 与 `ui-desktop --acs-lens-verify --work-dir <dir>`。
- 验真脚本：`scripts/tests/verify_acs_lens.py`（V-01..V-06）。
