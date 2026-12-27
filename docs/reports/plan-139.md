# PLAN-139 结项报告：ACS-21A 抽取 Lens Cap（`acs.lens/1`）

- **状态**：已归档（AutoOS 仓侧完成并验收通过）
- **路线项**：`ACS-21A`（`docs/roadmaps/autoos-capability-system.md#acs-21`）
- **实现提交**：`155ded5`（初版实现）+ `41fcece`（Round-1 独立复审全量加固，Round-2 `pass`）
- **平台边界**：Spark Linux ARM64 已对编译后 `ui-desktop` 实测验收；AutoScape 仓改链共享实现与独立 `auto-lens` 产品仓接入待对应产品仓推进。

## 交付清单

1. **宿主共享能力实现**：[host/desktop/src/acs_lens.rs](../../host/desktop/src/acs_lens.rs)
   - 导出 `acs.lens/1` 能力发现（`offline_only=true`、`zero_ui=true`、`zero_index_write=true`、`live_ocr=false`、调用方白名单 `auto-scape`/`auto-lens`/`018-book-reader`/`desktop-host`）。
   - 纯离线提取 `extract_lens_context` / `extract_lens_context_pure` 与 `auto-scape/src/autolens.rs`（PLAN-044/048）及 `page_memory::tokenize_multilingual` 保持逐项一致（标题、多链接、围栏代码块、双语 Top-10 关键词、240 字符摘要、真实 SHA-256 `source_hash`）。
   - 旧区域 SVG 显式归类为 `derived_svg_card`（`is_raw_pixel_screenshot=false`、`pixel_screenshot_provider="acs.screenshot/1"`），内嵌 `<metadata>` 声明并做 XML 1.0 控制字符清洗与完整实体转义。
   - `in_private` 与敏感 URL 在创建任何目录或写入任何文件前即返回 `privacy_refused`（0 落盘），彻底关闭 AutoScape `8020c14` 先写后判隐患。
   - 无内容审计（非法 caller 脱敏为 `<invalid_caller>`）、内核 `File::try_lock()` + `(dev, ino)` TOCTOU 校验、`0o700`/`0o600` 私有权限与篡改/超限状态 `.corrupt.bak` 隔离。
2. **CLI 入口**：[host/desktop/src/main.rs](../../host/desktop/src/main.rs) 挂载 `--acs-lens-op` 与 `--acs-lens-verify`。
3. **规范与 E2E 验真**：[docs/specs/shell/acs-lens-cap.md](../specs/shell/acs-lens-cap.md)、[scripts/tests/verify_acs_lens.py](../../scripts/tests/verify_acs_lens.py)（V-01..V-06）、[docs/reviews/plan-139.md](../reviews/plan-139.md)。

## 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| Rust ACS 全量单测 | `cargo test -p os-desktop --offline -- acs` | `43 passed; 0 failed`（含全部 `acs_lens` 单测，0 warning） |
| E2E 验真套件 | `python3 scripts/tests/verify_acs_lens.py --binary <ui-desktop> --case all` | `6/6 PASS`（V-01..V-06，0 overrun） |
| 独立复审 Round-2 | 独立只读子代理审计 + 8 项对抗探测（FIFO / `u64::MAX` / 控制字符 XML / 越界文件 / 零建目录） | **`pass`**（0 P0 / 0 P1 / 0 P2） |
