# OS-109 交付报告 · M3 J02 空盘安装、系统更新与恢复验收

2026-12-23 · PLAN-109 r2 · 11 个安装/恢复键基线取自 **`d06-r03`**（发行提交 `70bc845ec…`）；C07-A 原首败修复后重冻为 **`d06-r05`**（发行提交 `936e5b7b…`，[冻结记录](plan-109-freeze.json)，门禁 `rc=0`）——`d06-r05` 相对 `d06-r03` 仅更换配置后端 `auto-os-config-back-server` 一个载荷文件。

**状态：已归档（`d06-r05` 冻结复验与八批补做收口，剩余项按 2026-12-23 用户裁定具名转交 PLAN-1419）**　11 个安装/恢复键在 `d06-r03` 上通过并经[独立复审](../reviews/plan-109.md)独立复算；C07-A 原首败（`OS109-CONFIG-FRESH-USER-NO-DEFAULTS`）由 `auto-os-config` PLAN-020（`36ca54f` + `a94390e` / `8ddd4d0`）修复，重冻为 `d06-r05`，在新空盘安装机上以普通用户完成保存、切页编辑、重开与重启持久化重验。按 2026-12-23 用户裁定，新暴露的两项设置缺陷维持记债不出 `d06-r06`，其余本机不可测、契约/缺陷阻断与未执行项停止补批并具名转交 PLAN-1419（均保持未验/受阻/开放，未记通过）。

[计划](../plans/archive/109-m3-installed-system-acceptance.md) · [复审](../reviews/plan-109.md) · [r03 冻结记录](plan-108-freeze.json) · [r05 冻结记录](plan-109-freeze.json) · 债务 `docs/plans/DEBTS.md` 中 `OS109-*`

## 候选身份

| 项 | `d06-r03`（T-01～T-04 基线） | `d06-r05`（终版冻结候选，C07-A 修复后） |
|---|---|---|
| 冻结记录 | `docs/reports/plan-108-freeze.json`（`fd84932b…`） | `docs/reports/plan-109-freeze.json`（`9bc0fa22193648f87f1c5117815795b5092bd807114ddc352898bea338f55c16`，与 `auto-os-distro/r05/d06-r05-freeze.json` 字节一致） |
| 发行仓提交 | `auto-os-distro` `70bc845ec…`（`flake.lock aef717f9…`） | `auto-os-distro` `936e5b7b3d06ae8a3b53a287fc6b273a8e1b9a77`（`flake.lock aef717f9…`） |
| ISO | `aunix-26.05-x86_64-linux.iso` 4,426,297,344 B，`c9e0ed0f…`（主机与 VM 内一致） | `aunix-26.05-x86_64-linux.iso` 4,426,297,344 B，`3f950260e5820319f4b93f5e42e3b962a91a1044614efed812e3a7daa498898d` |
| 离线包 / 索引 | `os108-d06-r03.tar.zst`（`810068eb…`）；`d06.json` `473ca797…`（35 载荷 / 12 菜单 / 2 自启动） | `os108-d06-r05.tar.zst` 139,063,520 B（`5d9f8343…`）；`d06.json` `bbbede5c0438f08bf8a4363a260bd2b4491126478793b3fcd70ff8792776db50`（35 载荷 / 12 菜单 / 2 自启动） |
| 载荷差异 | — | 仅 `payload/libexec/autoos/bin/auto-os-config-back-server`：`770aeabb…` → `4f3eb662…`（Zig 0.15.1、`x86_64-linux-gnu.2.42`、sysroot `plan-153/sysroot-openssl`）；其余 34 个载荷与六款应用 ELF 不变 |
| 门禁 | `scripts/check_d06_candidate.py` `rc=0`（执行期与 T-05 复审期各重跑） | `scripts/check_d06_candidate.py` `rc=0`（r05 冻结期及本次归档清理前后各重跑；`22 D04 inputs match SHA256SUMS`） |
| 安装态 | G0 `2q385iq0…`（gen 1，gen 3 同路径）；36/36 身份一致 | 新空盘安装（系统 `d6x0bcax…`，用户 `j02r05`）；36/36 身份一致 |
| 测试机 | VMware Workstation，UEFI，4 vCPU / 8 GiB / 61 GiB 空盘，NAT；VNC + SSH | 新建隔离 61 GiB 空盘 VM `PLAN-109-R05`（已于归档收尾软关机并按守卫清理）；具名持有证据与 r05 制品见下节 |

注：中途 `d06-r04`（`42582d2b…`，仅含缺文件默认模板层修复）装机复验仍因原生轨 `http.put` 缺少 `Content-Type` 被后端以 415 拒绝，据此补齐第②层修复（`a94390e`）后重冻为 `d06-r05`；`r04` 不作候选且已清理。

## 结论一览

| 键 | 结果 | 要点（`d06-r03` 基线；`d06-r05` 仅换配置后端） |
|---|---|---|
| I01 取消不写盘 | 通过 | Summary 页取消，盘仍无分区表，首 512 B 摘要不变 |
| I02 空盘安装 | 通过 | `All done.` 272 s；GPT + systemd-boot；gen 1 |
| I03 断介质启动与登录 | 通过 | 无光驱冷启，Greeter→COSMIC，不自动登录 |
| I04 配置与权限隔离 | 通过 | 锁与冻结记录一致；autoLogin 关；root SSH 拒；sudo 需口令；无工具链 |
| I05 基本功能 | 通过 | 键鼠/显示/网络/音频/锁屏/failed 0；Fcitx5 拼音在 Notes 内实测 |
| U01 更新跨重启 | 通过 | `nixos-rebuild switch --flake` rc=0 55 s → G1 `2wg6m8i5…`，重启后生效 |
| R01 运行中回退 | 通过（附债） | `--rollback --flake` rc=0 回 G0；裸 `--rollback` rc=1（`OS109-BARE-ROLLBACK-HOSTNAME`） |
| R02 启动菜单回退 | 通过 | systemd-boot 选 Generation 1；运行系统与默认 profile 分别核对 |
| R03 配置源恢复 | 通过 | 恢复备份后重建回 G0 路径；用户哨兵/Notes 库/终端写出文件摘要不变 |
| F01 安装下载失败 | 通过 | 离线 105 s 报 `Could not resolve host`；分区未自动还原（如实记录）；恢复后重装 740 s 并脱盘启动 |
| F02 构建失败保护 | 通过 | 坏配置 rc=1 定位到 `target.nix:30:30`；三件套与锁不变；修复后通过 |

**应用业务键（按计划 §6 分工，含八批补做结果）**：
- **D05-A（软件管理）**：V-04/05/07/08 通过（profile 安装/更新/卸载、分离任务、`interrupted` 崩溃记录与重试、菜单/命令同入口、宿主桥同 `task_id`、只读主体与错 schema 拒绝）。
- **C03-A（Notes）**：中文预编辑/取消/提交、保存、搜索、两窗重开回读通过（`r03`）；RQ 窗业务（新建/编辑/保存/置顶/软删除/重开一致）通过（`r05` 第五批）。
- **C04-A（Explorer）**：中文目录列出与「在终端打开」、符号链接删除保护、同名拒绝、空目录粘贴对照、关窗清退通过（`r03`）；重命名、受控下载与缺 `AUTO_GET_DAEMON`、205 项逐个比对（`sha256sum -c` 205/205）与自身嵌套粘贴拒绝通过（`r05` 第二/三/五批）。
- **C05-A（目录链 / AutoTerm）**：Launcher→Explorer→AutoTerm 目录参数链（含中文目录、`pwd`/`stty`/写出文件/Ctrl-C/`exit 37`/无残留）通过（`r03`）；AutoTerm RQ 窗业务与关窗清退通过（`r05` 第二批）。
- **C06-A（Launcher）**：目录链入口覆盖（`r03`）；RQ 窗搜索启动 Counter 并关窗退出通过（`r05` 第六批，附观察 `OS109-OBS` ⑫）。
- **C07-A（系统设置）**：原首败 `OS109-CONFIG-FRESH-USER-NO-DEFAULTS` 已由 `auto-os-config` PLAN-020 修复并关闭；`d06-r05` 新空盘普通用户保存、切页编辑（Dock 顶部）、`.bak` 生成、关闭重开与重启（boot id `b17b889e…`）后文件与接口复读均通过；RQ 窗切页业务通过（`r05` 第六批）。重验中发现主题高亮复读与系统信息空值两项新缺陷，已记债转交 1419。
- **B09-A（图形/缩放）**：Counter 独立窗与 RQ 窗指针命中/键盘通过；200% 与 150% 两档缩放下 Counter/AutoTerm 重排与命中通过（`r03` 证据沿用，r05 未改前端/宿主）。

## 转交 PLAN-1419 的未验/受阻与记债项（按 2026-12-23 用户裁定，均未记通过）

1. **记债转交（不在 OS-109 重出 `d06-r06`）**：`OS109-CONFIG-THEME-READBACK`（设置重开/重启后主题高亮仍为深色，与保存值 `dark_theme : "false"` 不符）、`OS109-CONFIG-SYSTEM-INFO-EMPTY`（`/api/system-info` 在 NixOS 最小安装下多数项为 `n/a` 或 `0`）；另含 `OS109-RQ-EXPAND-CLOSES-WINDOW`、`OS109-BARE-ROLLBACK-HOSTNAME` 与 `OS109-OBS` ①–⑬。
2. **本机不可测转交（安装机无 SDK/工具链/视频设备/`libmpv`）**：B08-A 三套 PTY 测试套（`linux_pty`/`pty_lifecycle`/`autoterm-engine-ffi-tests`；安装机仅核同版 `libautoterm_core.so` 22 导出与 AutoTerm 实开 PTY——**同版库复用口径，非测试套通过**）；AV 开发配置运行；B09-A 视频设备与 `libmpv`。
3. **契约待确认或产品缺陷阻断转交**：Explorer 指定目录移交 `--cwd`（`OS109-EXPLORER-CWD-IGNORED`）；Launcher 空目录与重复 ID（`OS109-LAUNCHER-LIST-IGNORES-PACKAGES-ROOT`）；二次激活聚焦（`OS109-SECOND-ACTIVATION-NEW-INSTANCE`，实测为开新实例）。
4. **其余本机未执行或被现象阻断项转交（停止在 OS-109 补批）**：C03-A 的 Notes 两窗冲突拒写（第八批受 `OS109-OBS` ⑬ 独立窗内容区空白阻断）、附件读回、写失败重试与服务缺失恢复；C06-A 的迟到回执、拒绝不入历史、双用户重登与卸载失效；C07-A 的双根/多 Store 隔离、备份与主写故障、系统生效其余子项与 Config 内 PTY（受 `OS109-OBS` ⑥ 控件重叠阻断）；C04-A 的 Explorer RQ 窗内业务；C05-A 的 AutoTerm 缺库拒绝。

逐项汇总见 `docs/plans/DEBTS.md` 的 `OS109-HANDOFF-OPEN-ITEMS`。

## 复审注记（均不改变结论）

- **F-2** F02 作废的首轮（非登录 shell 下 `nix: command not found`）原始输出未留档，被后续完整运行覆写；现存 `f02-wsl.txt`、`f02-wsl-run2.txt` 各为一轮完整的对照→故障→修复序列。
- **F-3** F01 的脚本收据 `f01-offline.json` 中 `getent` 记 `resolve-rc=0`（无地址）、`curl-rc=0` 伴 `http=000`，与截图 `resolve-rc=1` 返回码口径不一致；离线事实由截图、`nmcli disabled`、`http=000` 与安装器报错互证。
- **F-4** F02 注入是在 `profiles/target.nix` 闭括号之后追加一行，失败形态为语法错误（求值点定位成立），非未定义包求值错误。
- **F-5** `probe-identity.txt` 尾行 `rc=1` 是远程 shell 末尾 `ls` 的退出码，与 36/36 身份判定无关。
- **F-6** 更正 OS-108 的祖先表述：`6151fbd` 不是发行仓 `main` 的祖先（合并基 `1097f41`，在侧支 `origin/codex/plan-100-windows-h1`）；仅文档事实更正，不动冻结候选。

## 观察与债务

| 条目 | 状态 | 说明 |
|---|---|---|
| `OS109-CONFIG-FRESH-USER-NO-DEFAULTS` | closed 2026-12-23 | `auto-os-config` PLAN-020：缺文件回落默认模板 + 不要求 `Content-Type`（首败第二层）；`d06-r05` 同版重验通过 |
| `OS109-CONFIG-THEME-READBACK` | open（转 1419） | 设置应用重开/重启后主题高亮仍为深色，与保存值 `dark_theme : "false"` 不一致；不出 `r06` |
| `OS109-CONFIG-SYSTEM-INFO-EMPTY` | open（转 1419） | 安装机 `/api/system-info` 大多为 `n/a`/`0`/空数组；不出 `r06` |
| `OS109-RQ-EXPAND-CLOSES-WINDOW` | open | RQ 窗标题栏展开按钮点击即关窗并触发 `HostLost`（Notes 复现两次） |
| `OS109-EXPLORER-CWD-IGNORED` | open（待确认契约） | `autonix-explorer --cwd <dir>` 忽略参数落在主目录 |
| `OS109-LAUNCHER-LIST-IGNORES-PACKAGES-ROOT` | open（待确认契约） | 启动器应用清单不随 `--packages-root` 变化，空目录/重复 ID 无法构造不同列表 |
| `OS109-SECOND-ACTIVATION-NEW-INSTANCE` | open（待确认契约） | 已运行的 Counter/Launcher 再次启动均开新进程/新窗，未聚焦已有窗口 |
| `OS109-BARE-ROLLBACK-HOSTNAME` | open · 低 | 裸 `nixos-rebuild switch --rollback` 按主机名找不到配置，需带 `--flake` |
| `OS109-HANDOFF-OPEN-ITEMS` | open（转 1419） | 按 2026-12-23 裁定具名转交的全部未验/受阻项，不得抵扣 |
| `OS109-OBS` | open · 观察 | ①–⑬ 安装机与界面观察项（含 ⑬ Notes 独立窗内容区空白阻断两窗冲突试验） |

## 用户裁定与归档清理收据（2026-12-23）

1. **裁定摘要**：①主题复读与系统信息空值记债转交 PLAN-1419，不重出 `d06-r06`；②本机不可测与契约/缺陷阻断项具名转交 PLAN-1419 并写明原因/债务 ID；③其余本机待验项停止在 OS-109 补批并具名转交 PLAN-1419；④`auto-lang` 排期文件（`v06-m3-m35-execution.md`、`1418-m3-language-candidate-acceptance.md`）暂不改动，留待 PLAN-1419 统一更新；本轮归档提交留本地，暂不 push。
2. **AC-05 归档复审**：见 [独立复审](../reviews/plan-109.md) 文末「归档复审（AC-05）」，结论 **pass with notes（归档放行）**。
3. **VM 与暂存材料清理**：发现 `PLAN-109-R05/Aunix-R05.vmx` 仍在运行（先软关机 `soft_stop_rc=0`，确认 `vmrun list` 仅余无关的 `AutoOS-COSMIC.vmx` 且无 `*.lck`）；对 6 个待删目录逐个跑 `wt-guard.ps1` 全 `clean`（`rc=0`）后删除：**9,528 文件 / 54,772,399,043 B（约 51.0 GiB）**（含 `vm/PLAN-109`、`vm/PLAN-109-R04`、`vm/PLAN-109-R05`、`auto-os-distro/iso/42582d2b…`、`auto-os-distro/r04`、`c07a`）。
4. **具名持有（待 PLAN-1418 / PLAN-1419 签收后释放）**：`D:/autostack/plan-artifacts/plan-109/` 保留 **559 文件 / 5,335,529,280 B（约 5.0 GiB）**：`auto-os-distro/iso/936e5b7b…`（`d06-r05` ISO 三件套）、`auto-os-distro/r05`（离线包、`stage/`、`d06-r05-freeze.json`、日志）、`auto-os`（T-01～T-03 与 `c07a` 收据及库快照）、`tools`、`vm/shots`。清理后重跑 `scripts/check_d06_candidate.py docs/reports/plan-109-freeze.json` → `rc=0`。
5. **专树与分支**：`D:/autostack/.wt/os-109` 不存在；已合并分支 `codex/os-109`（`fc7c510`）已 `git branch -d` 删除。

## 交 PLAN-1419 的指针

PLAN-109（J02）已归档。PLAN-1419 应以本报告、[r05 冻结记录](plan-109-freeze.json)（以及 `d06-r03` 基线 [r03 冻结记录](plan-108-freeze.json)）、[归档计划 §9](../plans/archive/109-m3-installed-system-acceptance.md) 和 `OS109-HANDOFF-OPEN-ITEMS` 为准：
- 11 个安装/恢复键在 `d06-r03` 上可复算通过（`d06-r05` 仅换配置后端）。
- C07-A 原首败已在 `d06-r05` 闭环并完成空盘重启持久化复验。
- 上述四类转交项均保持未验/受阻/开放，联签时不得写为通过。
