# ACS Studio v0.6 RC 联合验收报告（PLAN-116 / ACS-RC）

- **计划**：[PLAN-116 · ACS-RC 系统预装与 v0.6 联合验收](../plans/archive/116-acs-studio-delivery.md)
- **规范增量（SD-01）**：[docs/specs/release/acs-studio-delivery.md](../specs/release/acs-studio-delivery.md)
- **冻结清单**：[release/acs/v0.6.0-rc1/rc-freeze.json](../../release/acs/v0.6.0-rc1/rc-freeze.json)
- **日期**：2026-12-26
- **交付阶段**：Spark Linux ARM64 候选装配与端到端复验完成，交 M13 后多平台联合验收

## 1. 冻结输入与跨仓提交台账

| 仓库 | 分支 | 冻结提交 | 归档计划 / 角色 |
|---|---|---|---|
| `auto-acs-studio` | `main` | `adf35b22e88e0c089993e149921f29b6f27fe146` | PLAN-001～004（独立应用、图鉴、五种指南、双包 Brick、三条流程与草稿往返） |
| `auto-os-config` | `main` | `b319f167fe962a2cb63fc6c7991ec1e4a4743fd9` | PLAN-115 系统设置 `System Capabilities` 只读面板与 `acs-route/1` 跳转 |
| `auto-launcher` | `main` | `0d445a27d76a470e8c98588b3db1ad29e5eb4d9c` | PLAN-115 Launcher 中英文能力别名检索与 `acs-route/1` 路由 |
| `auto-lang` | `master` | `54839e8d9af03ca496ff109d856edf5dbe7ed819` (`PLAN-1465`: `d23ececfd3`) | PLAN-1465 中英文官网能力目录（`website/os/capabilities.md`、`website/zh/os/capabilities.md`、`website/scripts/acs-catalog.mjs`） |
| `auto-get` | `main` | `0b49579e97f08d701b1271f3b40519bd17c5209c` | 锁定 `downloadsfp`（`fpack@0.1.0`, `ns:downloads`: `FpDownloadButton` / `FpDownloadProgress` / `FpDownloadList`） |
| `auto-lookup` | `main` | `536787cb1b5a82cd1d801b20361c61be415e33be` | 锁定 `lookupfp`（`fpack@0.1.0`, `ns:lookup`: `FpLookupPanel`） |
| `auto-os-distro` | `main` | `399564aa8991faee58d6c8735eb364ad5fb96597` | `software/acs-studio-v06.json`、`software/catalog.nix`、`scripts/check-acs-studio-v06.py`（保留 M3.5 D06 封包不变） |
| `auto-os` | `main` | `cb1c5c92e9617b0df3ab8905b8eb8732a3671d50`（归档见 [plan-116.md](plan-116.md)） | PLAN-114、PLAN-115、PLAN-116 注册/组合/冻结目录/联合验收脚本 |

> **远端推送说明**：上述协作仓交付均已落地在各自本地 `main`/`master` 并核对干净提交；按本轮授权边界，未执行 `git push` 推送远端，待统一发布窗口推送。

### 冻结目录与随包资源摘要

| 产物 | 版本 / 说明 | SHA-256 |
|---|---|---|
| `scripts/tests/fixtures/acs/v0.6.0-rc1/release-input.json` | 候选目录输入（`data_class: fixture`，跨平台实机齐备后晋级 `release`） | `01044ec40415892d0b4dc5d44ec15bbba86b10688992b226efec08f92d5a809c` |
| `release/acs/v0.6.0-rc1/acs-catalog.public.json` | 公开目录（11 项能力 / 17 条记录；`content_sha256: 5428ba50fa9d952370713622260c7318b24e0a8cbbb39361296499c3a8882373`） | `8f6974d912d53be608380566a7707df0ae1610b3a89c78a7c5ba5efab7d13b17` |
| `release/acs/v0.6.0-rc1/acs-catalog.internal.json` | 内部来源与证据清单（仅发行内部审计） | `7db095d832a7dac8fee8018015eeeb4a25648dfc34a167a82bcd6f8d98c32b60` |
| `scripts/tests/fixtures/acs/snapshots/v0.5.0/acs-catalog.public.json` | 回滚基线历史快照（8 项能力） | `6a649b4cfcd7be38dfd5c130a795e5984ccfe0cd52c66f6b6b0f7a23ed0c133d` |
| `resources/guides/guides-catalog.json` | 五种接入指南离线索引 | `348350840ff70a03ae25a0209815612ca14c78769edcd4ab453580fdf1990c74` |
| `resources/bricks/brick-locks.json` | 双包同源 Brick 依赖锁 | `1538d8c25cf89e94d57984ed51ae35e2ff27dc2a5e2efa375f8ede3453f3582e` |
| `resources/samples/flow-samples.json` | 三条内置模拟流程样本契约（`acs.samples/1@0.6.0-rc1`） | `0a25d3492b1afbda047a2bba221cbc0196a2177a4e4e1aff4c2b80c7adf89d74` |
| `resources/navigation-samples.json` | 与 PLAN-115 共用路由导航样本 | `c9ba82f155a5c21c4da180760d85f79fdde7b4b6fa5ee047981dcfab3749357d` |

## 2. 分平台签收矩阵（如实列账）

| 目标平台 | 架构 / 宿主 | 签收状态 | 实证路径与缺失说明 |
|---|---|---|---|
| **Spark Linux ARM64** | `linux/arm64` · `ace-desktop` | **已验证（本地 ACE + `os-desktop` CLI；上游 Vue 代码生成已核）** | 原生 ACE headless Weston 窗口（只读安装态包目录 `a-w`）、`ui-desktop --acs-eval-status`、`ui-desktop --acs-route-replay`、`ui-desktop --launch-installed acs-studio --render-mode independent\|rq --verify-only` 全部在 PLAN-116 实测通过（`verify_acs_release.py --case all` 14/14 PASS，0 overruns）；`auto-ui-tool gen-vue` 代码生成已在产品仓 `auto-acs-studio@adf35b22e8`（PLAN-001～004）复核通过 |
| **Windows AMD64** | `windows/amd64` · `ace-desktop` | **待目标平台实机签收（`platform_pending`）** | 须在 Windows AMD64 实机安装会话中复跑 Launcher/Settings 定位、只读包安装、五种指南、双包 Brick 与独立下载隔离，纳入 M13 后联合验收；本轮不以交叉构建替代签收 |
| **Aunix Linux AMD64** | `linux/amd64` · `aunix-desktop` | **待目标平台实机签收（`platform_pending`）** | 已在 `auto-os-distro` 登记 `software/acs-studio-v06.json`（保留 M3.5 D06 `os108-d06-r05.tar.zst` 原样不变）并通过 `ui-desktop --launch-installed --verify-only` 预检；真机 COSMIC/Wayland 安装态 A2R 会话（`independent` 与 `rq`）留待 M13 后联合验收 |
| **KVM ARM64** | `linux/arm64` · `kvm-arm64` | **待目标平台实机签收（`platform_pending`）** | 单列为独立平台验收项，待 KVM ARM64 实机目标环境到位后单独执行并回填 |

## 3. V-01～V-04 验收实测结果

在 Spark Linux ARM64（Python 3.12.3、headless Weston、`auto-ui-tool` debug、`os-desktop` `ui-desktop` debug）运行全部验证命令，单用例全部满足 `<= 10.000s`（0 overruns）：

| 验证项 | 命令 | 结果与耗时 | 关键断言 |
|---|---|---|---|
| **V-01 (AC-01)** | `python3 scripts/verify-app-links.py --metadata-only` + `bash scripts/check-app-submodules.sh --self-test` + `python3 scripts/tests/verify_acs_release.py --case assembly` | **2/2 PASS**（`0.43s`, max `0.32s`） | 26 个子模块 pin/gitlink/manifest 一致，`acs-studio` 无 daemon、端口 `[17858, 17859]`、`README.md` 与 `auto-os-distro` 清单一致；隔离夹具拦截端口冲突、错 pin、缺 `pac.at`、缺 `lookupfp` 依赖 |
| **V-02 (AC-02)** | `python3 scripts/tests/verify_acs_release.py --case installed` | **7/7 PASS**（`26.08s`, max `8.05s`） | `ui-desktop --launch-installed acs-studio --render-mode independent\|rq --verify-only` 与 `--render-desktop-entry` 通过且拦截非法渲染模式与篡改 ELF；`--acs-route-replay` 7 条路由全中；只读安装态 Studio 完成首启、同窗激活保草稿、重复序号去重（核验 `st_selected_key=notes` / `st_last_req_seq=3` / `Duplicate request ignored (seq=2)`）、未知键回退、五种指南离线查与复制、双包真实 Brick 键盘重排、三条模拟流程、`acs.studio.draft/1` 重启往返、以及以屏障同步证明独立下载在 Studio 两次关闭后仍保持在途并完整落盘校验通过 |
| **V-03 (AC-03)** | `python3 scripts/tests/verify_acs_release.py --case parity` | **3/3 PASS**（`2.61s`, max `2.34s`） | 独立目录重建与 `release/acs/v0.6.0-rc1/acs-catalog.public.json` 逐字节一致（`8f6974d9...`）；严格模式拒绝 `fixture` 且接受 `release`；AutoOS 快照、AutoLang 中英文官网（`acs-catalog.mjs`）、AutoOS 设置（`--acs-eval-status` 三目标）与安装态 Studio 四端公开字段逐项一致；向三端分别注入 `v0.5.0` 均具名检出 |
| **V-04 (AC-04)** | `python3 scripts/tests/verify_acs_release.py --case recovery` | **2/2 PASS**（`11.39s`, max `7.63s`） | `v0.5.0`（无 Studio、8 项能力）升级 `v0.6.0-rc1` → 断网重开保存草稿 → 回滚实际移除 `v0.6.0-rc1`（含 `acs-studio`）、经 `ui-desktop --acs-eval-status` 与 `--acs-route-replay` 核验 `v0.5.0` 目录、`receiver_missing_settings_fallback` 与旧 `launch/1` 链接可用，且用户草稿逐字节无损；损坏目录、篡改指南摘要、原型草稿 `acs-design-sample/1` 均封闭拒绝且不破坏现态与磁盘文件 |
| **回归（16A / 16B / Distro）** | `test_acs_catalog.py --case all` / `verify_acs_discovery.py --case all` / `auto-os-distro/scripts/test-m35-release.py` | **16/16 + 5/5 + 16/16 PASS** | 零回归，0 overruns |

## 4. 首个失败与排查记录

本轮 RC 装配与验证过程中实际触发并已闭环修复的问题：

1. **T-01 `verify-app-links.py --metadata-only` 首次失败（`Incorrect gitlink apps/auto-calc`）**：`auto-os/main` 基线此前通过 `ae1c0b9`（`auto-calc`）与 `c08acdf`（`auto-explorer`）前移了 gitlink，但未同步更新 `apps.pins.json`。本轮同步对齐两项 pin 与 gitlink，并新增 `auto-acs-studio` 与更新 `auto-get`/`auto-launcher`/`auto-os-config` 后 26/26 全通。
2. **T-02 `auto-os-distro/scripts/check-acs-studio-v06.py` 首次失败（`developer/absolute path leaked`）**：正则 `[A-Za-z]:[/\\]` 误匹配规范远端 URL 中的 `https://`。收紧为 `(?<![a-zA-Z0-9_])[A-Za-z]:[/\\]` 后精准拦截 Windows 盘符路径且放行 `https://`。
3. **T-03 `verify_acs_release.py --case parity` 首次失败（`FileNotFoundError: 'node'` 与 `pending_verification != unsupported`）**：
   - 补齐 `resolve_node()` 解析非默认 PATH 中的 `node` 二进制，直接驱动 `auto-lang/website/scripts/acs-catalog.mjs`。
   - 对照已归档的 PLAN-115 规范（`docs/specs/shell/acs-discovery.md` §1），当某能力在特定 `(target_os, target_arch, host)` 上无操作记录时，`os-desktop` 按规范返回 `pending_verification`（而非 `unsupported`）；调整 `v03b` 核对规则同时验证有记录目标的精确一致与无记录目标的 `pending_verification` 合同。
4. **范围边界确认**：`ACS-19`（工程生成、工程改写、真实业务执行）未实施，保留为后续独立候选。
