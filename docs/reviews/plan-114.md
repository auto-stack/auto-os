# Formal Final Review — AutoOS PLAN-114 (ACS-16A · 版本目录与发行快照)

- **Plan**: [PLAN-114](../plans/archive/114-acs-release-catalog.md) (`ACS-16A`, `plan_revision: 1`)
- **Review Scope**: `final`
- **Reviewer**: Independent Review Subagent (`70f827bc-0fa7-4f7a-ab6e-e9846a39d126`)
- **Worktree / Branch**: `/home/zpm/autostack/.wt/os-114/auto-os` (`plan-114-dev`)
- **Base Commit**: `b6c54d8fc1151ff0983f016166dc941df7e7085a`
- **Reviewed Commit**: `b13573de23727dc1b51dc5bd4c7584807a92a565` (after Round-1 `needs_fix` on `389f255f599cbfa2dd9ccc3a8165666d3b27dab4`)
- **Final Verdict**: `pass`

## 1. Round-1 Findings & Round-2 Closure

Round 1 (`389f255f59`) returned `needs_fix` with three reproducible defects:
1. **F-01**: `acceptance_evidence` with `verdict: "pending"` retained a non-null `evidence_digest`, violating `docs/specs/release/acs-catalog.md` §3. Fixed in `b13573de23` (`evidence_digest = None` for `pending`) and verified via replay + regression test.
2. **F-02**: `PRIVATE_PATH_PATTERNS` only matched whitespace/quote prefixes, missing `=`, `(`, `[`, `:`, `,`-delimited local paths (`path=/home/...`, `(/Users/...)`, `dir=D:/...`). Fixed in `b13573de23` and verified against 6 attack strings + 5 benign controls (0 false positives).
3. **F-03**: `load_and_verify_public_catalog` did not wrap `JSONDecodeError` / `UnicodeDecodeError` in `CatalogValidationError`. Fixed in `b13573de23` and verified via API + CLI (`rc=2`).

## 2. Acceptance Criteria Evidence Map

| AC | Verification | Measured Result | Verdict |
|---|---|---|---|
| **AC-01** | `python3 scripts/tests/test_acs_catalog.py --case parity` + fresh byte comparison vs committed snapshots | 1/1 PASS (`0.0176s`); reverse-order rebuild byte-identical (`v0.5.0`: `6a649b4cfcd7...`, `v0.6.0-rc1`: `8f6974d912d5...`) | PASS |
| **AC-02** | `python3 scripts/tests/test_acs_catalog.py --case reject` + adversarial probes (tampering, duplicate keys, symlinks, private paths/fields, malformed JSON/UTF-8, orphan evidence) | 8/8 PASS (max case `0.0841s`); atomic write preserves prior readable output on failure; normal missing/pending evidence -> `pending_verification` | PASS |
| **AC-03** | `python3 scripts/tests/test_acs_catalog.py --case consumers` + `scripts/examples/read_acs_catalog.py` | 1/1 PASS (`0.0145s`); Website/Settings/Studio share `content_sha256 = 5428ba50fa9d...`; adding `print-preview` requires zero consumer constant edits | PASS |

## 3. Test Discipline & Frozen Spec Delta

- **Timing Gate (`<= 10.000s`)**: 10/10 PASS, total `0.1699s`, max case `0.0841s`, 0 overruns, 0 implicit builds, 0 release builds (Python 3.12.3 stdlib on Linux ARM64).
- **Frozen Spec Delta (SD-01)**:
  - `new_spec_components: ["docs/specs/release/acs-catalog.md"]`
  - `supersedes_spec_components: []`
  - `touched_goals: ["ACS-16A"]`
- **Pending Closeout Gates (owned by `merge`)**: Fast-forward land on `main`, publish delivery report, update roadmap/register rows, archive Plan, and run guarded worktree/scratch cleanup.

## 4. 首次远端发布独立终审 · 2026-12-26

- `review_scope: final` · `plan_id: PLAN-114` · `plan_revision: 1` · `outcome: pass` · `reviewed_commit: ffc3fd907fc4f47060bd7651732bb3c580f2a161`。
- 独立复审者为 Codex 的独立上下文 `/root/review114`，复审者只读核验并返回结论，主执行者代记。复核前后 HEAD 和工作区均未改变。原评审记录保留，历史评审的代码与 `dc50980` 在 scripts、SD-01 路径上无差异。
- 工作树 `~/autostack/.wt/os-114/auto-os`，分支 `fix-acs-114-publication`。批准稿取 `47448fe:docs/plans/114-acs-release-catalog.md`，SHA-256 `ddb24069ecd68bcf1b353c41d41295db619c59d747d63036699d0466576003ac`。无前置。基面 `5d46114` 双亲为 `47448fe`、`998488d`。输入树 `13889ab90a410acb0d1f96e19301b7e81475325b` 不变。
- 对 `106cde5e576beb3c0f6a42bd2691dca932c6daa5` 的初审为 `needs_fix`。向第二版 `declarations[0].limitations` 追加 `路径：/home/alice/build.log`、`路径：C:\Users\Alice\build.log` 或 `/build/local/runner.log`，三项均通过生成和带摘要读回，违反 AC-02。探针 0.0590 秒，含准备 0.0417 秒。原规则枚举部分根目录和 ASCII 分隔符，修复改为识别路径边界，在生成器与读回端共用。新增回归用例同时验证重算摘要的错误输入和合法对照。

| 验收 | 独立检查与结果 | 计时（秒） |
|---|---|---|
| AC-01 | 在终审提交正反序重建两版，核对公开、内部、摘要字节。初审逐条比对独立清单 10 + 17 项 | 复验 0.0060、0.0093 |
| AC-02 | 终审 10 组私有路径在写入及带正确摘要读回时均拒绝，错误定位到具体字段，7 项合法对照通过。新增 `test_v02_path_boundaries_on_build_and_read` 通过 | 独立探针含 AC-01 共 0.0793，准备 0.0302。新增用例 0.0280，准备 0.0687、发现 0.00002、合计 0.0967 |
| AC-02 | 复用初审 10/10 通过的文件探针。内部、摘要、公开替换及 fsync 故障保留三份旧文件和可读性，缺证待核，拒绝跨版、重复、伪造、孤立和输出同路径。写入逻辑未变 | 0.9056，含准备 0.1223。四类写入故障分别 0.1968、0.0852、0.1202、0.0466 |
| AC-03 | 复用初审九次真实读取 CLI，遍历五组版本目标。三端身份、交付、层级、状态、原因、限制及摘要一致，旧名 todo 命中 work-items。投影逻辑及文件未变 | 两版 0.4247、0.4920。含初审 AC-01 共 0.9956，准备 0.0432 |

使用 Spark Linux ARM64、Python 3.12.3 `-B`，无编译。未单列的发现与清理耗时计入对应总时长，临时目录清理计入用例。独立复审仅做定向重放，未启动桌面和其他计划。

[SD-01](../specs/release/acs-catalog.md) 的元数据沿用 §3，终审文件 SHA-256 `27275795ef78610b5b680d3f309437400ff74a560f88c814f3a3dc2e7a7737dd`。设计、路线和[三路交接](../reports/plan-114.md#handoff)与样本范围一致。既有[装配缺口](../plans/DEBTS.md#ux-composition-inputs)须在真实候选前核定。合入阶段复核最终内容、提交范围、远端祖先、归档与清理。
