# Delivery Report — AutoOS PLAN-114 (ACS-16A · 版本目录与发行快照)

- **Plan**: [PLAN-114](../plans/archive/114-acs-release-catalog.md) (`ACS-16A`, `plan_revision: 1`, `status: archived`, 3/3 tasks)
- **Formal Review**: [docs/reviews/plan-114.md](../reviews/plan-114.md) (Final verdict: `pass`)
- **Landed Commits on `main`**:
  - `9436521` (rebased from `389f255`): `feat(acs): implement release catalog builder, fixtures, tests, and spec (PLAN-114)`
  - `dc50980` (rebased from `b13573d`): `fix(acs): close PLAN-114 review findings F-01, F-02, F-03`
  - `a344012` (rebased from `5294eec`): `docs(review): record PLAN-114 final pass verdict`
- **Canonical Spec Delivered**: [docs/specs/release/acs-catalog.md](../specs/release/acs-catalog.md) (SD-01)

## 1. Delivered Scope

- `scripts/build_acs_catalog.py`: deterministic release catalog builder (`acs.release-input/1` -> `acs.catalog.public/1` + `acs.catalog.internal/1`), 9-tuple uniqueness enforcement, same-version evidence reconciliation, privacy allowlist + local-path scanner, atomic temp-file replacement, strict public verifier, and data-driven consumer projections (`project_for_website`, `project_for_settings`, `project_for_studio`).
- `scripts/tests/fixtures/acs/`: two-version (`0.5.0`, `0.6.0-rc1`), multi-platform (`linux/arm64`, `windows/amd64`, `linux/amd64`) synthetic inputs, independent expected tables, and digest-verified distributable sample snapshots under `snapshots/` (`v0.5.0` file SHA-256 `6a649b4cfcd7be38...`; `v0.6.0-rc1` file SHA-256 `8f6974d912d53be6...`, `content_sha256` `5428ba50fa9d9523...`).
- `scripts/tests/test_acs_catalog.py` & `scripts/examples/read_acs_catalog.py`: V-01 (`parity`), V-02 (`reject`), V-03 (`consumers`) test suite and consumer reader example.

## 2. Verification Summary (Refreshed on Rebased Tip `a344012`)

| Test Scope | Executed / Excluded | Prep | Tests | Total Wall Time | Gate |
|---|---|---:|---:|---:|---|
| `python3 scripts/tests/test_acs_catalog.py --case all` | 10 passed, 0 failed, 0 skipped | 0.000s | 0.2653s | 0.2653s | PASS (max case `0.1171s` <= 10s) |

## 3. Downstream Handoff

Unblocks parallel work on:
- `auto-os/PLAN-115` (`ACS-16B` · 本机可用性、设置与启动定位)
- `auto-lang/PLAN-1465` (`ACS-16C` · 中英文官网能力目录)
- `auto-acs-studio/PLAN-001` (`ACS-17A` · 独立 AutoUI 应用与离线图鉴)

Official candidate release catalog generation from frozen production inputs remains owned by `auto-os/PLAN-116` (`ACS-RC`).

<a id="handoff"></a>

## 4. ACS-16A 三路交接

[SD-01 快照规范](../specs/release/acs-catalog.md) · [输入与独立预期](../../scripts/tests/fixtures/acs/) · [生成器](../../scripts/build_acs_catalog.py) · [读取示例](../../scripts/examples/read_acs_catalog.py) · [登记表](../plans/acs-studio/README.md)

仅将同一版本的 `acs-catalog.public.json` 和 `acs-catalog.public.sha256` 交给三端。`acs-catalog.internal.json` 只供内部核对构建来源，不能打入产品或网站。以下数据均为 `fixture`，两版均有 Linux ARM64 与 Windows AMD64 的 `ace-desktop`，第二版另含 Linux AMD64 的 `aunix-desktop`。平台是数据维度，本次脚本运行于 Spark Linux ARM64。

| 版本 | 能力 / 操作记录 | 公开文件 SHA-256 |
|---|---:|---|
| [0.5.0](../../scripts/tests/fixtures/acs/snapshots/v0.5.0/acs-catalog.public.json) | 8 / 10 | `6a649b4cfcd7be38dfd5c130a795e5984ccfe0cd52c66f6b6b0f7a23ed0c133d` |
| [0.6.0-rc1](../../scripts/tests/fixtures/acs/snapshots/v0.6.0-rc1/acs-catalog.public.json) | 11 / 17 | `8f6974d912d53be608380566a7707df0ae1610b3a89c78a7c5ba5efab7d13b17` |

从 AutoOS 仓根执行下列命令。把 `version` 改为 `0.5.0` 可复验历史版本。传入已确认的版本与摘要，比较三端的 `content_sha256` 和每条操作的九元组、状态、限制及原因。示例读取失败退出 2，保留上一次校验通过的同版副本，不自动切到官网最新版。

```bash
set -e
version=0.6.0-rc1
dir="scripts/tests/fixtures/acs/snapshots/v$version"
for consumer in settings website studio; do
  python3 -B scripts/examples/read_acs_catalog.py --consumer "$consumer" \
    --catalog "$dir/acs-catalog.public.json" --sha256-file "$dir/acs-catalog.public.sha256" \
    --expected-version "$version" --target-os linux --target-arch arm64 --host ace-desktop
done
```

| 接收方 | 首次对接与验收边界 |
|---|---|
| [auto-os/PLAN-115](../plans/115-acs-local-discovery.md) · ACS-16B | 设置按 OS、架构和宿主筛选。先核对截图在第二版 Linux ARM64 为支持、Windows AMD64 为待核。安装、权限及进程状态仅在本机叠加，与 17A 交换首次打开和已有窗口定位样本。 |
| [auto-lang/PLAN-1465](https://github.com/auto-stack/auto-lang/blob/42c6bbcdbb5618478c9d86666090f3f75cabee07/docs/plans/1465-acs-website.md) · ACS-16C | 中英文页逐版核对矩阵及限制。保留预览和宿主专用层级，按操作提供方区分 `auto-get` 与 `auto-scape`，安装入口需正式可用制品。 |
| [auto-acs-studio/PLAN-001](https://github.com/auto-stack/auto-acs-studio/blob/5bbbb993ff530edce21e0723adb90ab18d722965/docs/plans/001-acs-studio-app.md) · ACS-17A | 独立 AutoUI 应用离线读取，核对 `todo` 可命中 `work-items`，按操作显示提供方、接入方式、参数、事件与示例引用。与 16B 并行验证导航。 |

三路不互设启动前置。产品仓后续按 17A → 17B → 18A → 18B 交接。[PLAN-116](../plans/116-acs-studio-delivery.md) 收齐 16B、16C、18B 后，核对正式声明、同版证据和实际锁定组合，用 `data_class=release` 构建，禁止启用 `--allow-fixture`。升级和回滚均随安装版本切换整组快照，实际平台、窗口和安装物留给联合验收。

## 5. Spark 发布核验

原实现与归档 `998488d` 已在 Spark 本地落地。远端 `47448fe` 仍是批准稿 r1。发布分支 `fix-acs-114-publication` 以 `5d46114` 保留两侧历史，仅引入本案的四个既有提交，未带入本地六个后续提交。归档终态、三项验收与 SD-01 范围未变。

- **首次复现** 在 `5d46114` 向目录写内部清单报错时，旧公开文件已被替换。内外输出同路径时公开位置变成内部清单。带新内容摘要的错误层级与非公开字段通过读回，读取示例忽略缺失的摘要文件。操作投影漏掉提供方。发布修复覆盖以上输入、同版对照及正常替换。
- **发行输入** 实查 `apps.manifest` 有 30 个 active、6 个显式 daemon，夹具使用的 8 个 app ID 均在 active 集合。发布分支与上游的组合文件和 gitlink 一致。[既有组合验证缺口](../plans/DEBTS.md#ux-composition-inputs)仍开着。隔离树的 `bash scripts/check-app-submodules.sh` 返回 1，25 个子模块未初始化，使用 Python 3 计得 29 个 active repo、1 个顶层 pac.at。`python3 -B scripts/verify-app-links.py --metadata-only` 返回 1，25 个 pin 中计算器和文件管理器有差异。本案测试仅使用合成输入，未签收正式组合或启动桌面。
- **接收端只读核对** 本地 AutoLang `website/content/acs-catalog/`、ACS Studio `resources/catalog/` 的两版公开文件均与上表逐字节一致。只作为交接比对，未替下游执行、归档或推送。
