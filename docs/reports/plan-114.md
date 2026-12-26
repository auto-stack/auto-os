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

### 本次验证明细

测试环境为 Spark Linux ARM64、Python 3.12.3 标准库，未编译或打包。独立复审记录见 [§4](../reviews/plan-114.md)。发布修复 `106cde5`，终审通过 `ffc3fd907fc4f47060bd7651732bb3c580f2a161`，复审文档 `c808e35`。生成脚本 SHA-256 为 `65ff2b464e783a4e55ceb216785407cdfe401128d6fdfe123050b1432015a995`。在 `c808e35` 复跑，脚本、输入和规范与终审提交一致。

| 实际命令或检查 | 结果 | 测试秒数 | 整命令秒数 |
|---|---|---:|---:|
| `python3 -B scripts/tests/test_acs_catalog.py --case parity` | 1/1 | 0.0216 | 0.0937 |
| 同脚本 `--case reject`，发布初修 | 12/12 | 0.7267 | 0.8591 |
| 同脚本 `--case consumers` | 2/2 | 0.0718 | 0.1772 |
| 同脚本 `--case reject`，路径修复 | 13/13 | 0.8581 | 0.9844 |
| 同脚本 `--case all`，冻结版本 | 16/16，零排除、零超时 | 0.6009 | 0.6697 |
| `scripts/build_acs_catalog.py` CLI，拒绝默认使用夹具，显式构建及读回，两版三文件与接收端公开副本比较 | 2/2 | 0.1506、0.1518 | 0.3023 |
| 归档反链、登记表、状态、改动边界、`git diff --check` | 59 个本地文档链接及两表通过 | 未拆分 | 0.0349 |
| 子模块自测、隔离树健康、元数据检查与上游比对 | 自测通过，另两项既有缺口见上 | 0.0282、0.2410、0.1326 | 0.4156 |

所有脚本均无编译准备，发现及清理未单独计时。单例含所需子进程和临时目录清理。首次故障探针 0.0656 秒。统一运行前在机器上观察到 AutoUI、Jade、桌面等其他构建与测试，分段等候 6 × 49 + 20 = 314 秒，单列于测试时长之外。12:47:05 +08:00 复查进程空闲后运行。最长用例 0.1637 秒，新增及扩展的用例均通过 10 秒门槛。

| 用例（`scripts/tests/test_acs_catalog.py`） | 断言 | 冻结运行秒数 |
|---|---|---:|
| `TestAcsCatalogParity.test_v01_two_versions_parity_and_determinism` | 两版输入倒序重建，公开及内部文件与库内样本字节和独立预期一致 | 0.0229 |
| `TestAcsCatalogReject.test_v02_frozen_inventory_and_typed_fields` | 遗漏提供方或能力、重复身份和错误字段类型必须拒绝 | 0.0075 |
| `TestAcsCatalogReject.test_v02_independent_outputs_and_rollback` | 路径冲突、无效目标和最终替换失败保留旧三文件，正常更新可读 | 0.1054 |
| `TestAcsCatalogReject.test_v02_path_boundaries_on_build_and_read` | 中文标点、绝对根目录等 7 例构建和读回均拒绝，合法相对引用等通过 | 0.0188 |
| `TestAcsCatalogReject.test_v02_reader_requires_matching_file_digest` | 历史版自动匹配摘要，缺失、空、错误摘要退出 2 | 0.1637 |
| `TestAcsCatalogReject.test_v02_reject_semantic_errors_with_valid_checksum` | 即使更新内容摘要，仍拒绝非法字段、未知目标、错层级和待核带证据 | 0.0345 |
| `TestAcsCatalogConsumers.test_v03_all_target_provider_and_limitations_parity` | 遍历两版五组目标和全部操作，对照三端实际提供方、状态与限制 | 0.0164 |
| `TestAcsCatalogConsumers.test_v03_consumer_projections_and_extensibility` | 三端保留夹具标记、同版内容摘要和动态新增能力 | 0.0207 |

<a id="receipt"></a>

## 6. 远端交付与清理回执

2026-12-26，GitHub `auto-os/main` 从 `47448fe` 快进至 [4560a517cea280a0898ffce3e1a83d138b2c3e1d](https://github.com/auto-stack/auto-os/commit/4560a517cea280a0898ffce3e1a83d138b2c3e1d)。`git ls-remote` 与重新 fetch 均指向该提交。归档 r1、3/3，SD-01 SHA-256 为 `27275795ef78610b5b680d3f309437400ff74a560f88c814f3a3dc2e7a7737dd`。保留原归档 `998488d` 的历史。排除 Spark 本地后续的六个提交，未修改发行组合、取号簿或下游执行状态。

Spark 的 POSIX 安全检查核实路径、分支、远端祖先、无未提交文件、链接、子挂载、占用工作目录或已展开子模块。已正常移除 `~/autostack/.wt/os-114/auto-os`、空组目录及 `fix-acs-114-publication`。测试临时文件随用例清理，收尾时 `~/autostack/plan-artifacts/plan-114/auto-os` 剩余 0 文件、0 字节，已移除并登记，无保留项。
