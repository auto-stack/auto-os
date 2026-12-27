---
plan_id: PLAN-139
status: executing              # drafting → executing → execution_done → reviewed → archived
feature_name: acs-lens-cap-extraction
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-lens-cap]
touched_goals: []

affects: [docs/specs/shell/acs-lens-cap.md, docs/roadmaps/autoos-capability-system.md]
current_step: 1
total_steps: 5
---

# [PLAN-139] ACS-21A 抽取 Lens Cap（`acs.lens/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-21A 抽取 Lens Cap**（合同 `acs.lens/1`）：

1. 提供纯离线、无 UI、无索引写入的结构化提取核心 `acs_lens::extract_lens_context`，与 `auto-scape/src/autolens.rs`（PLAN-044 / PLAN-048）保持逐项可核对的输出语义（标题、Markdown 链接、围栏代码块、中英双语高频关键词 Top-10、240 字符摘要、真实 SHA-256 `source_hash`、`live_ocr: false` 诚实能力报告），同时支持浏览器右键菜单、MCP 桥、独立 AutoLens 与 Reader 共用同一实现。
2. 明确将旧 SVG 区域输出归类为派生卡片（`artifact_kind: "derived_svg_card"`，`is_raw_pixel_screenshot: false`），并在任何写盘/建目录之前先执行隐私与敏感 URL 拦截（彻底堵住 AutoScape `8020c14` 先写 SVG 再判隐私的缺陷）。
3. 固化 AutoOS 能力发现与最小权限调用方白名单（`acs.lens/1`），提供无内容审计日志与防符号链接/防 TOCTOU 文件落盘；通过 `--acs-lens-op` / `--acs-lens-verify` 与 `scripts/tests/verify_acs_lens.py`（V-01..V-06）在 Spark Linux ARM64 上独立验收。

## 目标

1. 同一输入经浏览器菜单、MCP 通道或独立 Lens 通道调用 `acs.lens/1`，产出与 AutoScape 044/048 完全可核对的结构、关键词、摘要与 `source_hash`。
2. 纯提取默认完全离线、零 UI、零索引写入、零文件系统写入。
3. 旧 SVG 明确标记为 `derived_svg_card`（绝不冒充真实像素截图），且 `in_private` 与敏感 URL（`/login`、`/oauth`、`/bank`、`/checkout` 等）在建目录/写文件之前即拒绝，确保零落盘。
4. 未授权调用方、非法参数、符号链接路径与篡改状态全部 fail-closed 拒绝，审计日志不泄露任何正文/URL/标题/宿主路径。

## 架构方案

- **新增模块**：`host/desktop/src/acs_lens.rs`（合同常量 `ACS_LENS_CONTRACT = "acs.lens/1"`）。
- **核心接口**：
  - `LensService::discover_capability()`：只读返回 `acs.lens/1` 能力描述（`offline_only=true`、`zero_ui=true`、`zero_index_write=true`、`live_ocr=false`、调用方白名单）。
  - `extract_lens_context(url, title, body)` / `LensService::extract(req)`：纯结构化提取，复刻 `auto-scape/src/autolens.rs` + `page_memory::tokenize_multilingual`；当 `persist_requested=true` 且处于隐私/敏感场景时拒绝持久化（`privacy_refused`）；否则纯内存提取并标记 `persistence_allowed=false, index_written=false`。
  - `LensService::render_derived_svg_card(req)`：先做授权与隐私/敏感 URL 检查（0 写盘）再校验区域参数与输出目录（逐级防符号链接与 `..`），原子写出 `0o600` XML 转义且内含 `<metadata>artifact_kind=derived_svg_card;is_raw_pixel_screenshot=false</metadata>` 的派生 SVG 卡片。
  - `LensAuditStore`：可选 `--state-dir` 下的内核锁（`File::try_lock` + `(dev, ino)` TOCTOU 校验 + `0o600`）无内容审计日志，损坏态隔离至 `.corrupt.bak`。
- **CLI 入口**：`host/desktop/src/main.rs` 新增 `--acs-lens-op` 与 `--acs-lens-verify` 早分流（零 GUI/daemon 副作用）。

## 需求分析与背景调查

- 依据 `docs/design/14-autolens.md`（截图能力 / Lens Cap / AutoLens App 三层分层）、`docs/roadmaps/autoos-capability-system.md#acs-21` 与 `docs/plans/DEBTS.md#acs-lens-notes`。
- 参照 `auto-scape/src/autolens.rs`（285 行）与 `auto-scape/src/page_memory.rs`（`tokenize_multilingual`、`SENSITIVE_URL_MARKERS`）固定 044/048 提取兼容契约。
- 明确边界：本计划完成 AutoOS 仓侧 `acs.lens/1` 共享能力实现、授权发现与 Spark Linux ARM64 端到端验收；AutoScape 仓改链共享实现与独立 `auto-lens` 产品仓接入按跨仓分工后续推进。

## 详细设计

1. **提取兼容算法**：
   - 标题：`#`..`######` 提取 `(level, text)` 并记入 `plain_lines`。
   - 围栏代码块：` ```lang ... ``` ` 提取 `(lang, body)`，围栏内不计入 `plain_lines` / `headings` / `links`。
   - 链接：同行为多个 `[label](target)` 循环解析，过滤空 label 或空 target。
   - 关键词：对 `format!("{title} {}", plain_lines.join(" "))` 做 `tokenize_multilingual`（ASCII 字母数字连续 >=2 字符小写词 + CJK 单字与双字 bigram），过滤 `chars().count() >= 2`，按频次降序、词典序升序取前 10。
   - 摘要：`plain_lines.join(" ")` 取前 240 Unicode 字符。
   - 哈希：对 `body.as_bytes()` 计算真实 SHA-256 小写十六进制字符串。
2. **隐私与敏感 URL 门禁**：
   - `SENSITIVE_URL_MARKERS` 覆盖 `login`、`signin`、`sign-in`、`oauth`、`checkout`、`payment`、`password`、`passwd`、`token`、`bank`、`billing`、`2fa`、`mfa`、`vault`、`secret`。
   - `render_derived_svg_card` 与 `extract(persist_requested=true)` 在访问文件系统前先判 `in_private || is_sensitive_url(url)`，命中即返回 `LensError::PrivacyRefused`。
3. **安全与健壮性**：
   - 严格 `validate_id`、严格 `parse_cli_flags` + per-op `reject_extra_flags`、逐级祖先防符号链接与 `..` 检查、`0o700` 目录与 `0o600` 临时文件原子替换、有界输入长度与有界审计环（1024 条）。

## 测试设计

- Rust 单元测试（`cargo test -p os-desktop --offline -- acs_lens`）：覆盖 044/048 提取对齐、双语关键词、未闭合围栏与多链接、隐私零落盘、SVG XML 转义与派生标记、调用方白名单、CLI 严检、损坏审计隔离。
- Python E2E 验真脚本 `scripts/tests/verify_acs_lens.py`（V-01..V-06）：调用真实编译的 `ui-desktop` 产物验证：
  - `V-01`：044/048 双语结构化提取一致性（菜单 / MCP / Lens App 三通道完全一致）
  - `V-02`：离线、无 UI、无索引写入、零文件系统写入
  - `V-03`：旧 SVG 明确标记为 `derived_svg_card` + XML XSS 转义 + `0o600` 权限
  - `V-04`：InPrivate 与敏感 URL 写前拦截（0 目录/0 文件落盘）
  - `V-05`：能力发现、调用方白名单、无内容审计与 `.corrupt.bak` 损坏隔离
  - `V-06`：严格 CLI 参数校验与符号链接/越界区域拒绝

## 验收标准

1. `cargo test -p os-desktop --offline -- acs_lens` 全绿，且现有 `acs` 全量单测无回归。
2. `python3 scripts/tests/verify_acs_lens.py --binary <ui-desktop> --case all` 6/6 PASS（0 overrun）。
3. 独立只读复审通过（`verdict: pass`，0 未解 P0/P1/P2）。
4. 规范文档 `docs/specs/shell/acs-lens-cap.md`、复审记录、结项报告与路线图 `ACS-21A` 条目同步落盘且诚实标明 Spark / 跨仓边界。

## 执行步骤

- [ ] Step 1：编写 `docs/specs/shell/acs-lens-cap.md` 规范。
- [ ] Step 2：实现 `host/desktop/src/acs_lens.rs` 并在 `host/desktop/src/main.rs` 挂载 `--acs-lens-op` 与 `--acs-lens-verify`。
- [ ] Step 3：编写 `scripts/tests/verify_acs_lens.py`（V-01..V-06）并执行构建、单测、E2E 与既有 ACS 回归。
- [ ] Step 4：提交并完成独立只读复审，修复全部发现直至 `pass`。
- [ ] Step 5：落盘复审记录、结项报告、更新路线图、归档计划并推送 `origin/main`。

## 复审记录

（待独立复审完成后填写）

## 待澄清事项

无。
