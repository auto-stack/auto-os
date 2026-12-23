# OS-108 交付报告 · M3 D06 首发应用与两代发行候选冻结

2026-12-22 · PLAN-108 r2 · 冻结候选 **`d06-r03`**（Phase 1 `d06-r02` 后按路线图退出判断在计划内加 Phase 2 补齐两条跨应用流程并重走冻结）

**状态：已归档**　独立复审 Phase 1「通过附注记」→ 修正为 conditional / blocked（退出判断两条流程未完成）→ Phase 2「通过（附注记）」→ 归档前补记，见 [独立复审](../reviews/plan-108.md)。auto-os、auto-os-distro、auto-term、auto-man 已并入主线。**auto-explorer 未并入**：主线自 PLAN-013 起打不出 Aunix 包（rust-ui 发射器/A2R 运行时缺口），用户裁定候选以 r03 的源提交 `dc4605ad…`（标签 `os-108-explorer-r03-source`）为准、缺口在 auto-ui 另立计划，债务 `OS108-EXPLORER-A2R-EMITTER-GAPS`。

[计划](../plans/archive/108-m3-release-candidate-freeze.md) · [冻结记录](plan-108-freeze.json) · 债务 `docs/plans/DEBTS.md` 中 `OS108-*`

## 候选身份

| 项 | 值 |
|---|---|
| 冻结记录 | auto-os `4bc8ea2`：`docs/reports/plan-108-freeze.json`（blob `d259bb14…`，12,783 B），门禁 `scripts/check_d06_candidate.py`（blob `1a5bb39a…`）同提交 |
| 发行仓 | auto-os-distro `70bc845ec7328b89aeee55a910b119200d80a37c`（`flake.lock aef717f9…`） |
| ISO | `aunix-26.05-x86_64-linux.iso` 4,426,297,344 B，SHA-256 `c9e0ed0f69d259f09a676f0c9a39520b675c8cd709d070fee4f0e0f35a19d0b8` |
| D06 离线包 r03 | `os108-d06-r03.tar.zst` 139,114,203 B `810068eb…`；索引 `d06.json` `473ca797…`；35 个载荷文件、12 菜单、2 自启动 |
| 安装代（验证机） | 系统 `cz2g3lkh…-nixos-system-nixos-26.05.19800101.dirty`，发行输出 `jpbw72q9…-autonix-m35-release` |
| 六款 ELF | Counter `40786096…`、Notes `af43b87e…`、Explorer `fa4f8266…`、AutoTerm `f348fa36…`、Launcher `0aad83c9…`、设置 `5b55ccbc…` |
| 宿主与原生件 | `ui-desktop 30b7ed1c…`、`auto-ui-tool d5a2dc02…`、`libautoterm_core.so 75aa2f18…`、config 后端 `770aeabb…` |
| 软件管理（Phase 2 新增） | 宿主 `auto-install-ui-host ec1af303…`、CLI `autonix-install 9382ef83…`、目录 `install-catalog.json`（`os108-d06-software-1`）、`policy.json`、菜单「软件」 |
| 旧代 D04（回退输入） | 提交 `84f0adde…`；ISO `b0549a80…`；包 `os106-d04-r01.tar.zst c0ae7ebd…`；`hold/SHA256SUMS` 22 项门禁实测全符 |

## 两条退出流程（r03 安装机，普通用户 `d06test`，无 sudo）

| 流程 | 步骤 | 结果 |
|---|---|---|
| 1 · Launcher → Explorer → AutoTerm | 应用菜单启动 Launcher → 键入 `exp` 启动 Explorer → `/home/d06test/测试 目录` 右键「在终端打开」 → AutoTerm `--cwd` 传入该目录 → `pwd`、`cat proof.txt`、`cp` 后 SSH 核对 | 通过（GUI，截图 `r3-f1-01..08`） |
| 2 · 软件管理安装/更新/卸载 | `autonix-install install hello`（Nix 2.34.9 `nix profile add`，`hello` 输出 `Hello, world!`）→ `update hello` → detach 后 `run` 卸载；预装 `neovim-vim` `not_managed`；宿主桥读到同一批任务；只读主体/错 schema/未知 cred 拒绝 | 通过（命令行入口 + HTTP 宿主桥；图形点选未实现） |

## 冻结门禁与反控

- 原件全量核对 rc=0：`apps 6, payload_files 35, checked [stage, pack, iso, distro, rollback]`，`22 D04 inputs match SHA256SUMS`。
- 隔离反控 10/10 拒绝：缺自启动、声明服务、旧代包原样、旧代包自洽索引、错误架构、改 `flake.lock`、缺回退输入；新增缺 `autonix-install`、软件宿主错架构、软件菜单 Exec 改写。原件事后 rc=0。
- 发行仓本地测试 16 OK/1 skip；WSL 门禁 `check-config` PASS、`test-config.py` 40/40、`build-iso` rc=0。

## 验证结果（AC-01～AC-05）

| 验证 | 结果 |
|---|---|
| AC-01 · 前置与依赖核对 | 通过：十仓源提交、`apps.manifest` 28 产品、D04 回退输入 22 项 |
| AC-02 · 两代构建、包装、安装态身份与两条流程 | 通过：空盘重装后身份 36/36、12 格 rc=0、六款两模式存活、RQ 回位、流程 1/2 完成 |
| AC-03 · 冻结门禁与反控 | 通过：rc=0、10/10、两代记录混用被拒 |
| AC-04 · 交接 J01/OS-109 | 通过（附注记）：同一冻结记录分别交 [PLAN-1418](../../../auto-lang/docs/plans/1418-m3-language-candidate-acceptance.md) 与 [OS-109](../plans/archive/109-m3-installed-system-acceptance.md) |
| AC-05 · 报告、归档、清理 | 通过：报告、归档、专树守卫清理与材料对账完成；Explorer 提交按裁定不并入主线 |

## 首败与观察

1. r02 归档前核对路线图退出判断发现两条流程未完成 → 复审修正、用户裁定在计划内加 Phase 2。
2. Explorer 主线自 PLAN-013 起无法打出 Aunix 包（探针应用留在 `src/front/`、`json.stringify`、动态字段、`col` 的 `onfocus`、输入框事件绑定），「在终端打开」未并入主线；缺口在 auto-ui 另立计划（`OS108-EXPLORER-A2R-EMITTER-GAPS`）。主线上的 013 双窗格因此也不在发行候选内。
3. 软件管理图形界面为静态视图，流程 2 以命令行完成（`OS108-INSTALL-UI-STATIC-GUI`）。
4. 经 Launcher→Explorer 拉起的 AutoTerm 标题显示「启动器」（`OS108-TERM-TITLE-LAUNCHER`，低）。
5. D05-A 的 V-05、V-07 未执行；C05-A 其余项、C04/C06/C07-A、B09-A 归 OS-109（`OS108-HANDOFF-OS109-OPEN-ITEMS`）。
6. 既有、非本案引入：`auto-man-install-ui` lib `unused imports` 警告；`plan008_windows_winget` 3 例在本机基面即失败。
7. ISO 构建环境留在 WSL（`OS108-ISO-BUILD-ENV-WSL`，待用户裁定）。
