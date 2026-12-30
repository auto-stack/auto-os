# Shell 规范：ACS-15 Brick 命名迁移与兼容盘点（`acs.brick-migration/1`）

- **状态**：AutoOS 仓侧已交付（`PLAN-138`）+ 3/5 组产品仓已迁移并更新组合 pin（`notes-brick` `PLAN-152`、`download-brick` `PLAN-154`、`todo-brick` `PLAN-155`，Spark Linux ARM64 验真通过；其余 2 组产品仓 UI 包待独立仓迁移后最终关闭 `ACS-15`）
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
| `install-brick` | Install Brick | `installfp` | AutoMan → 嵌入宿主 | `auto.install/1` | AutoOS 兼容桥已就绪；`auto-man` 产品仓待独立迁移 |
| `lookup-brick` | Lookup Brick | `lookupfp` | AutoLookup → Reader、AutoInput | `quick-lookup.fpack/1` | AutoOS 兼容桥已就绪；`auto-lookup` 产品仓待独立迁移 |
| `sticker-brick` | Sticker Brick | *（无，首版即统一）* | AutoOS Sticker Service → AutoInput、AutoChat | `acs.stickers/1` + `acs.fileshare/1` | 首版即按 Brick 统一交付（`PLAN-135`） |

---

## 2. 兼容协议与旧入口盘点（ACS-15 §3）

1. **线缆协议与端点（永久兼容，不引入 `.brick/1`）**：
   - `notes.fpack/1`、`downloads.fpack/1`、`work-items.fpack/1`、`quick-lookup.fpack/1`、`auto.install/1`、`acs.stickers/1`
   - 既有 HTTP 端点 `/api/fp/` 与 `apps.manifest` 中的既有环境键（`NOTES_FP_CRED`、`WORK_ITEMS_FP_CRED`、`TODO_FP_POLICY`、`DOWNLOADS_FP_CRED`、`DOWNLOADS_POLICY`、`AUTOGET_HANDOFF_CRED`、`AUTO_LOOKUP_FP_POLICY`、`AUTO_LOOKUP_FP_CRED`）继续受认。
   - 既有通信规格（`docs/specs/communication/featurepack-v0.md`、`downloads-featurepack-hosting.md`、`quick-lookup-featurepack.md`、`work-items-featurepack-hosting.md`）保留为协议兼容基准。
2. **签发与运维脚本（新入口转发 + 旧入口保留）**：
   - 既有 6 份脚本原样保留：`scripts/fp_provision_downloads_policy.py`、`scripts/fp_provision_downloads_policy.ps1`、`scripts/fp_provision_policy.sh`、`scripts/fp_provision_policy.ps1`、`scripts/fp_provision_work_items_policy.sh`、`scripts/fp_provision_work_items_policy.ps1`。
   - 新增 Brick 命名转发入口：`scripts/brick_provision_downloads_policy.py`（零重复逻辑，直接转发至 `scripts/fp_provision_downloads_policy.py`）。

---

## 3. CLI、门禁与退场条件

- CLI 入口：`ui-desktop --acs-brick-audit --op <catalog|resolve|check_protocol|audit|verify> [--name <id>] [--protocol <proto>] [--repo-root <dir>]`
- 端到端门禁：`scripts/tests/verify_acs_brick_migration.py`（V-01..V-06）
- **ACS-15 最终关闭条件**：本仓（`auto-os`）盘点、别名桥接、脚本转发与残余门禁由 `PLAN-138` 交付归档；`notes-brick`（`PLAN-152`：`auto-notes` → `auto-reader`）、`download-brick`（`PLAN-154`：`auto-get` → `auto-explorer`/`auto-acs-studio`）与 `todo-brick`（`PLAN-155`：`auto-todo` → `auto-notes`/`auto-calendar`）已完成跨仓迁移与 pin 更新；其余 2 个产品仓（`auto-man`、`auto-lookup`）按独立 clone 流程完成 UI 包改名与兼容复核、且 `auto-os` 更新组合 pin 后，再在路线表中将 `ACS-15` 整体标记关闭。
