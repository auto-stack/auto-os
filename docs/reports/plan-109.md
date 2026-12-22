# OS-109 交付报告 · M3 J02 空盘安装、系统更新与恢复验收

2026-12-23 · PLAN-109 r2 · 安装/恢复键取自 **`d06-r03`**（发行提交 `70bc845ec…`）；C07-A 修复后重冻为 **`d06-r05`**（发行提交 `936e5b7b…`，[冻结记录](plan-109-freeze.json)，门禁 rc=0）——r05 相对 r03 只有配置后端一个文件不同

**状态：首败已修复并同版重验，归档待复审**　11 个安装/恢复键在 `d06-r03` 上通过并经[独立复审](../reviews/plan-109.md)独立复算。C07-A 首败（`OS109-CONFIG-FRESH-USER-NO-DEFAULTS`）由 auto-os-config PLAN-020 修复，重冻为 `d06-r05`，在新空盘安装机上以普通用户重验：保存、切页编辑、重开与重启后文件/接口复读均通过。重验中发现界面复读缺陷 `OS109-CONFIG-THEME-READBACK`（开放）。

[计划](../plans/109-m3-installed-system-acceptance.md) · [复审](../reviews/plan-109.md) · [冻结记录](plan-108-freeze.json) · 债务 `docs/plans/DEBTS.md` 中 `OS109-*`

## 候选身份

| 项 | 值 |
|---|---|
| 发行提交 | auto-os-distro `70bc845ec…`（`flake.lock aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`） |
| ISO | `aunix-26.05-x86_64-linux.iso` 4,426,297,344 B，SHA-256 `c9e0ed0f69d259f09a676f0c9a39520b675c8cd709d070fee4f0e0f35a19d0b8`（主机与 VM 内各算一次相同） |
| 门禁 | `scripts/check_d06_candidate.py docs/reports/plan-108-freeze.json` rc=0（执行期与复审期各重跑一次） |
| 安装态 | G0 `/nix/store/2q385iq07w21ckpfpqz6rjhxscnmcviw-nixos-system-nixos-26.05.19800101.dirty`（gen 1）；载荷 36/36 逐文件与 r03 stage 字节相等，六款 ELF 摘要等于冻结记录 |
| 测试机 | VMware Workstation 21，UEFI，4 vCPU / 8 GiB / 新建 61 GiB 空盘，NAT；VNC 驱动 Calamares，SSH 取证。证据在 `D:/autostack/plan-artifacts/plan-109/`（不入库） |

## 结论一览

| 键 | 结果 | 要点 |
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

应用业务键（按计划 §6 分工）：D05-A（软件管理 V-04/05/07/08）通过；C03-A Notes 输入法预编辑/提交/保存/搜索与两窗重开通过；C05-A Launcher→Explorer→AutoTerm 目录链通过（含中文目录）；Counter 独立窗与 RQ 窗指针/键盘通过。**C07-A 设置应用首败**：空白安装的普通用户点主题即 `Save failed`，后端 `/api/config/{desktop,autoterm,ai-daemon,ai-client,auto-musk}` 404（用户目录无 `config.at`，发行包也不带默认值），集合模块 400——新用户无法读写任何设置模块。

## 未执行项（待验，未记通过）

AV 开发配置运行；Notes 附件/冲突拒写/写失败重试；C04-A 的逐项比对、同名取消、符号链接删除保护、受控下载与缺守护进程、目录移交；C06-A 的二次聚焦、空目录/冲突 ID、迟到回执、双用户重登、卸载失效；C07-A 的双根与多 Store 隔离、备份与主写故障、系统生效与重启持久化、Config 内 PTY；B08-A 的 PTY 测试套全套（仅核到同版 `libautoterm_core.so` 随包与 AutoTerm 实开 PTY——同版库复用口径，非测试套通过）；B09-A 的缩放、媒体设备与 `libmpv`；Explorer/Term/Launcher/设置的 RQ 窗业务。逐项见 `OS109-HANDOFF-OPEN-ITEMS`。

## 复审注记（均不改变结论）

- **F-2** F02 作废的首轮（非登录 shell 下 `nix: command not found`）原始输出未留档，被后续完整运行覆写；现存 `f02-wsl.txt`、`f02-wsl-run2.txt` 各为一轮完整的对照→故障→修复序列。
- **F-3** F01 的脚本收据 `f01-offline.json` 中 `getent` 记 `resolve-rc=0`（无地址）、`curl-rc=0` 伴 `http=000`，与截图 `resolve-rc=1` 返回码口径不一致；离线事实由截图、`nmcli disabled`、`http=000` 与安装器报错互证。
- **F-4** F02 注入是在 `profiles/target.nix` 闭括号之后追加一行，失败形态为语法错误（求值点定位成立），非未定义包求值错误。
- **F-5** `probe-identity.txt` 尾行 `rc=1` 是远程 shell 末尾 `ls` 的退出码，与 36/36 身份判定无关。
- **F-6** 更正 OS-108 的祖先表述：`6151fbd` 不是发行仓 `main` 的祖先（合并基 `1097f41`，在侧支 `origin/codex/plan-100-windows-h1`）；仅文档事实更正，不动冻结候选。

## 观察与债务

| 条目 | 状态 | 说明 |
|---|---|---|
| `OS109-CONFIG-FRESH-USER-NO-DEFAULTS` | closed 2026-12-23 | auto-os-config PLAN-020：缺文件回落默认模板 + 不要求 `Content-Type`（首败第二层）；`d06-r05` 同版重验通过 |
| `OS109-CONFIG-THEME-READBACK` | open | 设置应用重开后主题高亮仍为深色，与保存值不一致 |
| `OS109-BARE-ROLLBACK-HOSTNAME` | open · 低 | 裸 `nixos-rebuild switch --rollback` 按主机名找不到配置，需带 `--flake` |
| `OS109-HANDOFF-OPEN-ITEMS` | open | 上节未执行项，不得抵扣 |
| `OS109-OBS` | open · 观察 | 安装器 Unfree 页 “Loading failed”；经 Launcher 拉起的 Explorer 窗口标题显示「启动器」；F01 失败后分区与挂载点不自动还原 |

## 待用户裁定

1. C07-A 首败的修复归属（auto-os-config）及是否据此重冻 D06；修复前本计划不归档。
2. `OS109-HANDOFF-OPEN-ITEMS` 由本案继续补做，还是由 PLAN-1419 具名范围裁定。
3. auto-lang 排期文件（`v06-m3-m35-execution.md`、1418 计划）的更新时机——两处当前有他人未提交修改，本案未改写。

## 交 PLAN-1419 的指针

本案已具备 1419 联签所需的「同版系统结论」：`d06-r03` 的 11 个安装/恢复键可复算通过；应用侧有 1 个未修复首败与一组未执行项。1419 应以本报告与计划 §9 T-04 表为准，不得将未执行项写为通过。

## 归档前须闭合

1. ~~auto-os-config 具名修复 C07-A 并重冻 D06~~（已完成：`d06-r05`，门禁 rc=0）。
2. ~~同版空盘机普通用户重验 C07-A~~（保存/切页/重开/重启持久化已通过；界面主题复读缺陷 `OS109-CONFIG-THEME-READBACK` 开放）。
3. 未执行项补做，或由 1419 具名裁定并同步交接表。
4. 复核新候选身份、C07-A 重验证据与门禁后归档（AC-05），再做守卫清理（`plan-artifacts/plan-109` 折叠、`wt-guard`）。
