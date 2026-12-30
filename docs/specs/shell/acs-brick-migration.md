# Shell 规范：ACS-15 Brick 命名迁移与兼容盘点（`acs.brick-migration/1`）

- **状态**：**已关闭** — AutoOS 仓侧桥接与门禁已交付（`PLAN-138`），全部 5/5 组既有产品仓完成 Brick 命名迁移并同步更新 AutoOS 组合 pin 与宿主适配（`notes-brick` `PLAN-152`、`download-brick` `PLAN-154`、`todo-brick` `PLAN-155`、`install-brick` + `lookup-brick` `PLAN-156`），叠加首版即统一的 `sticker-brick`（`PLAN-135`），6/6 Brick 体系收口完成（Spark Linux ARM64 端到端验真通过；Windows AMD64 实机 TSF/WinGet/WebView2 与 Aunix 纯 Wayland 实窗保持目标主机签收边界）
- **责任仓**：`auto-os`（`host/desktop/src/acs_brick_migration.rs`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-15](../../roadmaps/autoos-capability-system.md#acs-15)
- **关联设计**：[Design 11 Brick 命名决定](../../design/11-autoos-capability-system.md#brick)

---

## 1. Brick 规范名与旧 UI 包兼容映射

| 规范 Brick 包名 | 对外名称 | 旧 UI 包别名 | 提供方 → 消费方 | 必须保住的兼容协议（禁止引入 `.brick/1`） | 跨仓迁移状态 |
|---|---|---|---|---|---|
| `notes-brick` | Notes Brick | `notesfp` | AutoNotes → Reader | `notes.fpack/1`、`/api/fp/` | **已迁移**（`PLAN-152`：`auto-notes@88289d9` 提供 `notes-brick` + `fp_editor`/`fp_host` 零破坏兼容别名，`auto-reader@1618841` 完成切换；Spark Linux ARM64 前后向 `gen-vue` + 无头 ACE 验真通过） |
| `download-brick` | Download Brick | `downloadsfp` | AutoGet → Explorer、AutoScape、ACS Studio | `downloads.fpack/1`、`/api/fp/` | **已迁移**（`PLAN-154`：`auto-get@8159d54` 提供 `download-brick@0.2.0` + `FpDownload*` 薄包装别名，`auto-explorer@4980c46` 与 `auto-acs-studio@0b82521` 完成切换，`auto-scape` 原生客户端保持零改动兼容；Spark Linux ARM64 `gen-vue` + 无头 ACE 全通过） |
| `todo-brick` | Todo Brick | `workitemsfp` | AutoTodo → Notes、Calendar | `work-items.fpack/1`、`/api/fp/` | **已迁移**（`PLAN-155`：`auto-todo@962805e` 提供 `todo-brick@0.3.0` + `FpWorkItemsPanel`/`FpScheduleTasksPanel` 薄包装别名，`auto-notes@bba32d0` 与 `auto-calendar@2baf180` 完成切换；Spark Linux ARM64 前后向 `gen-vue` + 无头 ACE 全通过） |
| `install-brick` | Install Brick | `installfp` | AutoMan → 嵌入宿主（AutoOS `acs_install`） | `auto.install/1` | **已迁移**（`PLAN-156`：`auto-man@f7d7108` 提供 `install-brick@0.2.0` + `InstallSearch` 与零重复 `FpInstallSearch` 薄包装别名并更新 Windows 清单契约，AutoOS `acs_install.rs` 并行接受 `install-brick` 与旧调用方 `installfp`；Spark Linux ARM64 `IB-01..IB-04` + Rust 契约测试全通过） |
| `lookup-brick` | Lookup Brick | `lookupfp` | AutoLookup → Reader、AutoInput、ACS Studio、AutoOS `lookup-panel` | `quick-lookup.fpack/1`、`/api/fp/` | **已迁移**（`PLAN-156`：`auto-lookup@50607ab` 提供 `lookup-brick@0.2.0` + `LookupPanel`/`LookupPanelKnowledge` 与零重复 `FpLookupPanel*` 薄包装别名，`auto-acs-studio@712780b` 与 AutoOS `host/lookup-panel` + `host/quick-lookup/src/panelhost.rs` 完成切换，`auto-reader` 确认仅消费 `quick-lookup.fpack/1` 服务协议无旧 UI 导入；Spark Linux ARM64 前后向 `gen-vue` + 无头 ACE + Studio 53/53 全通过） |
| `sticker-brick` | Sticker Brick | *（无，首版即统一）* | AutoOS Sticker Service → AutoInput、AutoChat | `acs.stickers/1` + `acs.fileshare/1` | 首版即按 Brick 统一交付（`PLAN-135`） |

---

## 2. 兼容协议与旧入口盘点（ACS-15 §3）

1. **线缆协议与端点（永久兼容，不引入 `.brick/1`）**：
   - `notes.fpack/1`、`downloads.fpack/1`、`work-items.fpack/1`、`quick-lookup.fpack/1`、`auto.install/1`、`acs.stickers/1`
   - 既有 HTTP 端点 `/api/fp/`、安装清单键（`lookupfp_dir`、`lookupfp_panel_sha256`）与 `apps.manifest` 中的既有环境键（`NOTES_FP_CRED`、`WORK_ITEMS_FP_CRED`、`TODO_FP_POLICY`、`DOWNLOADS_FP_CRED`、`DOWNLOADS_POLICY`、`AUTOGET_HANDOFF_CRED`、`AUTO_LOOKUP_FP_POLICY`、`AUTO_LOOKUP_FP_CRED`）继续受认。
   - 既有通信规格（`docs/specs/communication/featurepack-v0.md`、`downloads-featurepack-hosting.md`、`quick-lookup-featurepack.md`、`work-items-featurepack-hosting.md`）保留为协议兼容基准。
2. **签发与运维脚本（新入口转发 + 旧入口保留）**：
   - 既有 6 份脚本原样保留：`scripts/fp_provision_downloads_policy.py`、`scripts/fp_provision_downloads_policy.ps1`、`scripts/fp_provision_policy.sh`、`scripts/fp_provision_policy.ps1`、`scripts/fp_provision_work_items_policy.sh`、`scripts/fp_provision_work_items_policy.ps1`。
   - 新增 Brick 命名转发入口：`scripts/brick_provision_downloads_policy.py`（零重复逻辑，直接转发至 `scripts/fp_provision_downloads_policy.py`）。

---

## 3. CLI、门禁与退场结论

- CLI 入口：`ui-desktop --acs-brick-audit --op <catalog|resolve|check_protocol|audit|verify> [--name <id>] [--protocol <proto>] [--repo-root <dir>]`
- 端到端门禁：`scripts/tests/verify_acs_brick_migration.py`（V-01..V-06，`migrated_product_repos == ["auto-notes", "auto-get", "auto-todo", "auto-man", "auto-lookup"]`，`pending_external_product_repos == []`）
- **ACS-15 关闭结论**：`PLAN-138`（AutoOS 盘点、别名桥接与禁 `.brick/*` 门禁）、`PLAN-152`（`notes-brick`）、`PLAN-154`（`download-brick`）、`PLAN-155`（`todo-brick`）与 `PLAN-156`（`install-brick`、`lookup-brick`、ACS Studio pin `712780b` 与 AutoOS 宿主适配）已全部验收归档；全部活跃 UI 包名、组件导出与示例已迁至 Brick 体系，所有残留旧词均已明确归入永久兼容协议/旧脚本/旧别名包装层或历史归档，**ACS-15 正式关闭**。
