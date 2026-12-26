---
plan_id: PLAN-128
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-screenshot-service
author: [antigravity]
created_at: 2026-12-26
updated_at: 2026-12-26

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-screenshot]
touched_goals: [ACS-13]

affects: [docs/specs/shell/acs-screenshot.md, host/desktop/src/acs_screenshot.rs, host/desktop/src/main.rs]
current_step: 5
total_steps: 5
---

# [PLAN-128] ACS-13 截图与区域捕获服务（acs-screenshot-service）

## 变更摘要

落实 [ACS 设计 11 §8.2](../design/11-autoos-capability-system.md#82-截图-screenshot) 与 [ACS 路线 §4 P0](../roadmaps/autoos-capability-system.md) 的 **ACS-13 截图与区域捕获**：

1. **宿主会话级截图服务（`host/desktop/src/acs_screenshot.rs`，`acs.screenshot/1`）**：
   - 随 `os-desktop` 桌面会话提供，无新增常驻 daemon，无 APE 插件、管理窗或网络时仍可用。
   - **统一选择流程与模式**：快捷键（`Shortcut`）与应用命令（`AppCommand`）进入同一流程；支持框选区域（`Region`）、窗口（`Window`）、单屏（`SingleDisplay`）与多屏（`MultiDisplay`），并将系统级捕获（`SystemScreen`）与应用内画布导出（`AppCanvas`）明确区分。
   - **最小一次性像素授权**：单次截图仅交付用户确认像素（`CaptureGrant` 显式声明 `one_shot_pixels_only=true`，不授予持续录屏、窗口语义树读取、后台 OCR 识别或上传权限）。
   - **混合 DPI、负坐标与拓扑变更处理**：支持多屏混合缩放（如 100% + 200%）与负逻辑坐标（如左侧副屏 `x < 0`）的精确物理像素投影与合成；拓扑变更（`topology_epoch` 不匹配）返回 `TopologyChanged`；不可捕获或拒绝授权时明确返回原因，**绝不自动回退全屏，绝不落盘任何文件**。
   - **预览编辑与不可逆遮盖合成**：支持裁剪（`Crop`）、箭头（`Arrow`）、文字标注（`TextBadge`）与遮盖（`Redact`）；确认交付时仅合成不透明最终像素为纯 `IHDR/IDAT/IEND` PNG，不附带任何可还原原图的图层、辅助块或撤销栈。
   - **四类出口、取消恢复与目标失败重选**：
     - `CopyToClipboard`：直接接入 **ACS-12** `ClipboardService::write_entry`，复跑剪贴板接管与清空后附件存留。
     - `SaveAs` / `SendToNotes` / `AddToChatDraft`：直接落盘或收存，**绝不改写当前剪贴板**；`SendToNotes` 传播同一无内容 `correlation_id`（衔接 ACS-14）；`AddToChatDraft` 仅写入待确认草稿（`sent=false`），绝不自动发送。
     - `Cancel`：保持原剪贴板不变、清理全部截图临时预览文件、恢复先前窗口焦点。
     - 目标失败（目标应用退出或磁盘写入失败）：保留活动预览会话供用户重选其他去向，绝不自动转发。
   - **有界无内容诊断审计（衔接 ACS-14）**：全路径产出固定白名单结构化审计事件，严禁包含像素、标记、标题或完整路径。
2. **宿主 CLI 验真与端到端脚本**：
   - `host/desktop/src/main.rs` 接入 `--acs-screenshot-verify --work-dir <dir>`；
   - `scripts/tests/verify_acs_screenshot.py` 覆盖 V-01..V-08，并通过真实 `ui-desktop` 二进制落盘与解码验证每像素边界、遮盖不可逆性与 ACS-12 联动。
3. **平台签收边界**：
   - Spark Linux ARM64 完成全量 Rust 单测与真实 `ui-desktop` 二进制端到端验证（合成双屏混合 DPI 帧缓冲 + 真实 PNG 编码/解码 + 真实 ACS-12 剪贴板与磁盘收存）；
   - Windows AMD64 原生桌面快捷键/GDI+DXGI 抓屏与 Aunix Wayland `xdg-desktop-portal` 实机抓屏明确标注为目标主机待签收。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_screenshot.rs` 捕获模型、混合 DPI/负坐标多屏投影、拓扑变更与拒绝无落盘守卫。
- [x] **T-02**: 实现预览编辑（裁剪/箭头/文字标注/不可逆遮盖合成）、四类出口（含 ACS-12 复制接线与 Notes 关联 ID 传播）、取消焦点恢复与目标失败重选。
- [x] **T-03**: 在 `host/desktop/src/main.rs` 接入 `--acs-screenshot-verify` 验真入口，并补充纯 Rust PNG 解码核像素测试。
- [x] **T-04**: 落盘规范 `docs/specs/shell/acs-screenshot.md` 与端到端验收脚本 `scripts/tests/verify_acs_screenshot.py`（V-01..V-08），执行全量单测与回归。
- [x] **T-05**: 独立只读 Review、修复全部发现、合并归档、更新路线与报告并推送。

## 验证矩阵

| 编号 | 场景 | 断言 |
|---|---|---|
| V-01 | 混合 DPI + 负坐标双屏框选与像素方向核对 | 左侧 100% 负坐标屏 + 右侧 200% 主屏跨屏框选，解码 PNG 核对精确物理宽高、边缘红框与左右分界像素 |
| V-02 | 不可捕获、拒绝捕获与显示器拓扑变更 | 拒绝权限/受保护窗口/越界选区/拓扑变更返回显式错误，输出目录 0 文件，绝不自动回退全屏 |
| V-03 | 遮盖确认不可逆像素合成 | 原图内含高对比敏感标记；施加 `Redact` 后交付 PNG 仅含 `IHDR`/`IDAT`/`IEND` 三块，遮盖区域 100% 像素等于遮盖色且不可还原 |
| V-04 | 复制出口联动 ACS-12 与 Notes/Paint 接管 | `CopyToClipboard` 写入 `ACS-12`；Notes/Paint 接管后清空剪贴板，重开 Notes 附件像素与 SHA-256 100% 一致 |
| V-05 | 直接另存、收存 Notes 与聊天草稿不改剪贴板 | `SaveAs`、`SendToNotes`（共享 `correlation_id`）、`AddToChatDraft`（`sent=false`）均不改变 `ACS-12` 原有 revision 与文本 |
| V-06 | 取消不改剪贴板、清临时文件与恢复焦点 | `cancel()` 后 `ACS-12` 剪贴板 revision/内容不变、暂存目录 0 残留、焦点恢复至原窗口 |
| V-07 | 目标失败可重选去向且不自动发送 | 目标退出/磁盘不可写导致 `SendToNotes` 失败后，预览会话保持活跃，用户重选 `SaveAs` 或 `CopyToClipboard` 成功 |
| V-08 | 非提权授权边界、跨会话拒绝与无内容审计 | `CaptureGrant` 禁止持续录屏/语义树/后台 OCR/上传；跨会话拒绝；审计日志 0 标题/路径/标记泄露 |
