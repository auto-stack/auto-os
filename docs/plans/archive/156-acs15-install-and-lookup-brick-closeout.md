# PLAN-156：ACS-15 第四/五组 `install-brick` + `lookup-brick` 跨仓迁移与 ACS-15 正式关闭

- **状态**：`archived`
- **日期**：2026-12-30
- **关联路线**：[ACS-15 Brick 命名迁移](../../roadmaps/autoos-capability-system.md#acs-15)
- **关联规范**：[ACS-15 Brick 命名迁移规范](../../specs/shell/acs-brick-migration.md)
- **前置计划**：`PLAN-138`（AutoOS 桥接）、`PLAN-152`（`notes-brick`）、`PLAN-154`（`download-brick`）、`PLAN-155`（`todo-brick`）

---

## 1. 目标与范围

完成 ACS-15 剩余两组（第 4 组 `install-brick`、第 5 组 `lookup-brick`）产品仓零破坏迁移、消费者切换、AutoOS 宿主适配与组合 pin 同步，实现全部 **5/5 既有产品仓 + `sticker-brick` 首版统一 = 6/6 Brick 体系** 收口，正式关闭 `ACS-15`。

1. **第 4 组 `install-brick`（`installfp` → `install-brick`）**：
   - 提供方 `auto-man`（`f7d7108`）：`apps/install-ui/src/front/components/` 迁至 `install-brick@0.2.0`，提供规范组件 `install_search.at`（`InstallSearch`）与零重复薄包装旧别名 `install_search_pack.at`（`FpInstallSearch`，无本地 `on` 块），更新 `packaging/windows/autonix-install-windows.json` 与 `plan008_windows_winget.rs` 契约校验，保持 `auto.install/1` 原样不变。
   - 宿主适配 `auto-os`：`host/desktop/src/acs_install.rs` 允许 `"install-brick"` 与旧 `"installfp"` 并行作为 `EntryPoint::EmbeddedEntry` 调用方，保持写确认与禁驱动约束一致。
2. **第 5 组 `lookup-brick`（`lookupfp` → `lookup-brick`）**：
   - 提供方 `auto-lookup`（`50607ab`）：`src/front/components/` 迁至 `lookup-brick@0.2.0`，提供规范组件 `lookup_panel.at`（`LookupPanel`、`LookupPanelKnowledge`）与零重复薄包装旧别名 `fp_lookup_panel.at`（`FpLookupPanel`、`FpLookupPanelKnowledge`，无本地 `on` 块），更新 `src/front/app.at` 挂载 `LookupPanelKnowledge`，保持 `quick-lookup.fpack/1` 与 `/api/fp/` 100% 兼容。
   - 消费方 `auto-acs-studio`（`712780b`）：`pac.at` 迁至 `dep lookup_brick`，更新 `brick-locks.json`、`brick_preview.at`、`registry.at`（扩展 `canonical_brick_id` 兼容旧 `"FpLookupPanel"` 草稿与实时指针回调）、`composer.at`、`app.at`、`api.at`、`guides-catalog.json`（重算摘要）与 `tests/studio_bricks.py`（新增 `test_v03g` 实测旧 `"FpLookupPanel"` 兼容）。
   - 消费方 `auto-os`：`host/lookup-panel/{pac.at,src/front/app.at}` 迁至 `dep lookup_brick` + `LookupPanel`，同步更新 `host/quick-lookup/src/panelhost.rs` 动态生成 `dep lookup_brick` 且保留 `lookupfp_dir` / `lookupfp_panel_sha256` 兼容校验；更新 `scripts/tests/verify_acs_release.py` 对齐 `download_brick` + `lookup_brick`。
   - 消费方核验：`auto-reader` 仅走 `quick-lookup.fpack/1` 服务协议（零 UI `lookupfp` 导入），无需修改；`auto-input` 走 Windows TSF `ql-broker` 服务协议（保留目标主机签收边界）。
3. **AutoOS 收口与关闭**：
   - 更新 `apps.pins.json` 与 `apps/auto-acs-studio` gitlink 至 `712780beb3d00bc95c6649fdb3d9dc478c536498`。
   - 在 `host/desktop/src/acs_brick_migration.rs` 将 `install-brick` 与 `lookup-brick` 均升为 `ProductRepoMigrated`（`migrated_product_repos == 5/5`，`pending_external_product_repos == []`），同步更新 `verify_acs_brick_migration.py`、`verify_acs_install.py`、`docs/specs/shell/acs-brick-migration.md` 与 `docs/roadmaps/autoos-capability-system.md`。

---

## 2. 验收标准

- `auto-man` `IB-01..IB-04`（含 `gen-vue` + 无头 Weston ACE）、`auto-man-install`（38/38）、`plan007_install_ui`（8/8）与 `windows_packaging_contract_matches_install_ui_and_featurepack` 全部通过。
- `auto-lookup` `LB-01..LB-04`（含 `gen-vue` + 无头 Weston ACE）全部通过；未迁移 `auto-acs-studio@0b82521` 对新版 `auto-lookup@50607ab` 执行 `gen-vue` 零破坏通过。
- `auto-acs-studio@712780b` 全部 5 组测试套件（`verify_guides.py` 21×5 + `studio_bricks.py` 17/17 含旧 `FpLookupPanel` 实时回调 + `studio_guides.py` 8/8 + `studio_window.py` 13/13 + `studio_flows.py --case exchange` 10/10 + `studio_project_gen.py` 5/5，0 超时）全部通过。
- `auto-os` `host/lookup-panel` 对新版 `auto-lookup` 执行 `gen-vue` 通过；`cargo test --manifest-path host/desktop/Cargo.toml acs15`、`acs_install`、`verify_acs_brick_migration.py --case all`（6/6，`pending_external_product_repos == []`）、`verify_acs_install.py --case all`（6/6）与 `verify-app-links.py --metadata-only`（26/26）全部通过。
- 独立跨仓审查结论 `PASS`（0 P0 / 0 P1），无 `.brick/*` 协议泄露。
