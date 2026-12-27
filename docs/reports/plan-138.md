# Delivery Report: PLAN-138 (`ACS-15` Brick 命名迁移：AutoOS 仓盘点、兼容别名与残余门禁)

- **Plan**: [PLAN-138](../plans/archive/138-acs-brick-naming-migration.md)
- **Spec**: [Shell 规范：ACS-15 Brick 命名迁移与兼容盘点](../specs/shell/acs-brick-migration.md)
- **Review**: [Independent Review (Round-2 `pass`)](../reviews/plan-138.md)
- **Implementation Commits**: `d6c8148` (initial delivery), `b0e65f1` (Round-1 review hardening)

## 1. Delivered Capabilities (AutoOS Repository Side)

1. **Canonical 6-Brick Registry & Dual-Name Alias Resolver (`host/desktop/src/acs_brick_migration.rs`, `acs.brick-migration/1`)**:
   - Registers `notes-brick` (`notesfp`), `download-brick` (`downloadsfp`), `todo-brick` (`workitemsfp`, consumers `015-notes` & `016-calendar`), `install-brick` (`installfp`), `lookup-brick` (`lookupfp`), and pre-release unified `sticker-brick`.
   - `resolve_brick_name` resolves both new Brick names and legacy `fp` package names to identical canonical descriptors with `resolved_via_legacy_alias`.
   - Enforces zero `.brick/*` wire protocols (`validate_wire_protocol_compat`), preserving `notes.fpack/1`, `downloads.fpack/1`, `work-items.fpack/1`, `quick-lookup.fpack/1`, `auto.install/1`, and `acs.stickers/1`.
2. **Automated AutoOS Repo Compatibility & Residual Auditor (`audit_autoos_repo`)**:
   - Scans root `apps.manifest` plus `scripts/`, `host/`, `shell/`, and `apps/` (`wire_protocol_compat_refs = 227` on `auto-os`, `forbidden_brick_v1_violations = 0`).
   - Verifies all 6 legacy `scripts/fp_provision_*.{ps1,py,sh}` scripts, 4 legacy communication compat specs, and `scripts/brick_provision_downloads_policy.py` remain intact; fails closed on any `.brick/<ver>` protocol introduction or legacy script removal.
3. **Portable Brick-Named Forwarding Wrapper (`scripts/brick_provision_downloads_policy.py`)**:
   - Uses `subprocess.call` (Linux & Windows safe) to forward identically to `scripts/fp_provision_downloads_policy.py` while keeping all 6 legacy scripts preserved.

## 2. Verification Results (Spark Linux ARM64)

| Suite | Result | Overruns | Notes |
|---|---|---|---|
| `cargo test --offline -p os-desktop -- acs` | **38/38 PASS** | 0 | All ACS unit tests (including ACS-08/09/10/11/15) |
| `scripts/tests/verify_acs_brick_migration.py --case all` | **6/6 PASS** | 0 | Catalog, alias resolution, `.brick/*` rejection, live repo audit, negative mutations (`apps.manifest`/`host`/`shell`/`scripts`), real provisioning & `--check` parity |
| Full ACS Regressions (`media_print` 8/8, `search_ai` 6/6, `stickers` 6/6, `ape_sample` 6/6, `fileshare` 7/7, `settings` 7/7, `discovery_multidep` 6/6, `discovery` 5/5, `clipboard` 3/3, `screenshot` 3/3, `syslog` 2/2, `release` 14/14) | **73/73 PASS** | 0 | Verified against compiled `ui-desktop` |

## 3. Honest Cross-Repo Closure Boundary

- **AutoOS Repository (`PLAN-138`)**: Complete & archived — catalog, dual-name alias resolver, portable Brick script forwarding, spec inventory, and automated residual/protocol gate are live on `main`.
- **External Product Repositories (`auto-notes`, `auto-get`, `auto-todo`, `auto-man`, `auto-lookup`)**: Still export legacy `notesfp` / `downloadsfp` / `workitemsfp` / `installfp` / `lookupfp` UI packages and remain explicitly tracked as `auto_os_bridge_ready_product_repo_pending`. `ACS-15` closes globally only after each product repo completes its own independent clone migration and `auto-os` pins the updated commits.
