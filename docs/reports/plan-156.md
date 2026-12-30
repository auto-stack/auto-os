# 交付报告：PLAN-156（ACS-15 `install-brick` + `lookup-brick` 收口与正式关闭）

- **日期**：2026-12-30
- **平台**：Spark Linux ARM64（`aarch64`，无头 Weston Wayland + release `auto-ui-tool` + Rust `ui-desktop`）
- **状态**：已验收归档 · **ACS-15 正式关闭（5/5 产品仓 + `sticker-brick` 首版统一 = 6/6 完成）**

---

## 1. 跨仓交付清单

| 仓库 | 分支 | 提交 | 变更摘要 |
|---|---|---|---|
| `auto-man` | `master` | `f7d7108` (`f7d7108896681785bc20ea969a45c15dbdaf09d8`) | `installfp` → `install-brick@0.2.0`（规范组件 `install_search.at:InstallSearch` + 零重复薄包装 `install_search_pack.at:FpInstallSearch`），更新 `autonix-install-windows.json` 与 `plan008_windows_winget.rs`，新增 `apps/install-ui/tests/verify_install_brick_migration.py`（`IB-01..IB-04`），保留 `auto.install/1` |
| `auto-lookup` | `main` | `50607ab` (`50607ab217e94f1a86e9b7720fd893c1f22a2bec`) | `lookupfp` → `lookup-brick@0.2.0`（规范组件 `lookup_panel.at:LookupPanel`/`LookupPanelKnowledge` + 零重复薄包装 `fp_lookup_panel.at:FpLookupPanel`/`FpLookupPanelKnowledge`），更新 `src/front/app.at` 挂载 `LookupPanelKnowledge`，新增 `tests/verify_lookup_brick_migration.py`（`LB-01..LB-04`），保留 `quick-lookup.fpack/1` 与 `/api/fp/` |
| `auto-acs-studio` | `main` | `712780b` (`712780beb3d00bc95c6649fdb3d9dc478c536498`) | `pac.at`、`brick-locks.json`、`brick_preview.at`、`registry.at`、`composer.at`、`app.at`、`api.at`、`guides-catalog.json`、`tests/studio_bricks.py` 迁至 `lookup_brick` / `LookupPanel`（`auto-lookup@50607ab`），扩展 `canonical_brick_id` 保持旧 `FpLookupPanel` 草稿与实时指针回调兼容（`test_v03g`） |
| `auto-os` | `main` | `PLAN-156`（本提交） | `acs_install.rs` 支持 `install-brick` + `installfp` 双调用方；`host/lookup-panel` 与 `host/quick-lookup/src/panelhost.rs` 同步迁至 `dep lookup_brick` + `LookupPanel`（保留 `lookupfp_dir`/`lookupfp_panel_sha256` 兼容）；更新 `apps.pins.json` & `apps/auto-acs-studio` gitlink → `712780b`；`acs_brick_migration.rs` 5/5 标绿（`pending_external_product_repos == []`）；更新 `verify_acs_brick_migration.py`、`verify_acs_install.py`、`verify_acs_release.py`、规范与路线图正式关闭 ACS-15 |

> 注：`auto-reader` 全仓检索确认零 UI `lookupfp` 导入（仅消费 `quick-lookup.fpack/1` 服务协议 `ql_bridge`），保持零改动兼容。`auto-man` 与 `auto-lookup` 为独立产品仓（非 `apps.pins.json` 子模块）。

---

## 2. 实测验证矩阵（Spark Linux ARM64）

| 验证项 | 覆盖范围 | 结果 |
|---|---|---|
| `auto-man` `verify_install_brick_migration.py` | `IB-01` 清单/薄包装/零 `.brick/*`、`IB-02` 自编译 `gen-vue`、`IB-03` `dep install_brick` `gen-vue`+无头 Weston ACE、`IB-04` `dep installfp` `gen-vue`+无头 Weston ACE | **4/4 PASS** |
| `auto-man` Rust 测试 | `auto-man-install`（38/38）、`plan007_install_ui`（8/8）、`windows_packaging_contract_matches_install_ui_and_featurepack` | **PASS** |
| `auto-lookup` `verify_lookup_brick_migration.py` | `LB-01` 清单/薄包装/零 `.brick/*`、`LB-02` 自编译 `gen-vue`、`LB-03` `dep lookup_brick` `gen-vue`+无头 Weston ACE、`LB-04` `dep lookupfp` `gen-vue`+无头 Weston ACE | **4/4 PASS** |
| 前向兼容实测 | 未修改 `auto-acs-studio@0b82521`（旧 `dep lookupfp` + `FpLookupPanel`）对接新版 `auto-lookup@50607ab` 执行 `gen-vue` | **PASS** |
| `auto-acs-studio` 全量 5 组套件 | `verify_guides.py`（21×5）、`studio_bricks.py`（17/17 含 `test_v03g` 旧 `FpLookupPanel` 实点回调）、`studio_guides.py`（8/8）、`studio_window.py`（13/13）、`studio_flows.py --case exchange`（10/10）、`studio_project_gen.py`（5/5） | **53/53 PASS（0 overruns）** |
| `auto-os` `host/lookup-panel` 宿主编译 | `host/lookup-panel`（`dep lookup_brick` + `LookupPanel`）对接 `auto-lookup@50607ab` 执行 `gen-vue` | **PASS** |
| `auto-os` Rust 单元测试 | `cargo test --manifest-path host/desktop/Cargo.toml acs15` + `acs_install` | **PASS** |
| `auto-os` E2E 门禁 | `verify_acs_brick_migration.py --case all`（6/6，`migrated=5/5`，`pending=[]`）、`verify_acs_install.py --case all`（6/6，含 `install-brick` + `installfp` 双调用方）、`verify-app-links.py --metadata-only`（26/26） | **PASS** |

---

## 3. 诚实平台边界

- **Spark Linux ARM64 已实测**：全部 5 组产品仓组件库 `gen-vue` 与无头 Weston ACE 编译启动、ACS Studio 全量 53/53 测试、`auto-man` 安装契约测试、`host/lookup-panel` `gen-vue` 以及 `ui-desktop` ACS-15/ACS-04 E2E 门禁均已实机通过。
- **目标主机签收边界**：Windows AMD64 实机 `ql-broker` + `auto-input` TSF 选区浮窗、WinGet 实装 GUI 与 Aunix 纯 Wayland 实窗交互保持既有目标主机签收边界，未在 Spark 模拟替代。
