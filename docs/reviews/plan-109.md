# OS-109 M3 J02 · 空盘安装、系统更新与恢复验收 独立复审

2026-12-23 · PLAN-109 r2 · stage: review · review_scope: final（T-05 · AC-01～AC-05） · outcome: **blocked**（11 个安装/恢复键与已验业务键全部成立；C07-A 首败未修复，修复归属 auto-os-config 且可能触发 D06 重冻——按 §7「首败需具名修复和重验」与「独立复审确认无漏项后方可归档或签收」，本案在修复与重验前不得归档）

复审对象：专树 `D:/autostack/.wt/os-109/auto-os`，分支 `codex/os-109`，基面 `0f869dd`（OS-108 归档提交），`reviewed_commit: 9ca6505`（HEAD，工作树 `status --short` 干净，`0f869dd` 经 `merge-base --is-ancestor` 实证为 HEAD 祖先）。计划文件 `docs/plans/109-m3-installed-system-acceptance.md`（r2，`status: execution_done`，`current_step: 4`，T-01～T-04 已勾选，T-05/T-06 未勾选——与实际进度一致）。

复审人身份与限制：本复审由**独立 agent 会话**在独立上下文完成，未参与本案执行；对计划 §9 的断言按原始证据重读/重算，不转抄实施记录。限制：①对安装机（VM `Aunix-D06`，SSH 192.168.29.146）只做**只读**核验（readlink、代际列表、摘要、`bootctl`、`curl`），不改系统、不重装、不重走 GUI；②未重放任何截图业务操作（GUI 业务以截图与收据对读为准）；③未重跑 ISO 构建与 F01 的两次安装（以收据与截图为据）。

## 基线身份（复审现场实算）

| 身份 | 值 | 复核方式 |
|---|---|---|
| ISO | `aunix-26.05-x86_64-linux.iso`，4,426,297,344 B，SHA-256 `c9e0ed0f69d259f09a676f0c9a39520b675c8cd709d070fee4f0e0f35a19d0b8` | 冻结记录字段读出；门禁对 ISO 全量重算（rc=0）；VM 内 `/dev/sr0` 摘要收据 `i01-iso-digest-in-vm.json` 同值 |
| 发行仓提交 | `70bc845ec7328b89aeee55a910b119200d80a37c`（即冻结提交，`main` HEAD 实测一致） | `git -C auto-os-distro rev-parse --short main` = `70bc845` |
| flake.lock | `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba` | 冻结记录字段 + 安装机实测（含 Live 重装态 `i02-target-after-install.json` 与当前 SSH 回读） |
| 冻结记录 | `docs/reports/plan-108-freeze.json`，候选 `d06-r03`，SHA-256 `fd84932b861571e3eba5f6aec18ff245a25914f32bc6e44500f00a2749320292`（专树与主检出一字节相同） | 复审现场 `sha256sum` 两份实算 |
| D06 索引 | `473ca797476ec85ec9f825fe6c850c1825a0f88713bbd0786eab794b39f2d715`，payload 35 文件，六款应用 | 复审现场门禁重跑输出 |
| 系统代 | G0 `2q385iq07w21ckpfpqz6rjhxscnmcviw-nixos-system-nixos-26.05.19800101.dirty`（gen 1，gen 3 同路径）；G1 `2wg6m8i51vfgcw0ps9037n7iw6ids3x0-…`（gen 2） | T-03 收据 + 当前 SSH 回读一致 |

## 门禁重跑（复审现场执行）

```
python -B scripts/check_d06_candidate.py docs/reports/plan-108-freeze.json \
  --stage <r03 stage> --iso <r03 ISO> --pack os108-d06-r03.tar.zst \
  --distro D:/autostack/auto-os-distro --rollback D:/autostack/plan-artifacts/plan-106
→ rollback: 22 D04 inputs match SHA256SUMS
→ {"apps": 6, "candidate": "d06-r03", "checked": ["stage","pack","iso","distro","rollback"],
    "generation": "D06", "index_sha256": "473ca797…", "payload_files": 35}
→ rc=0
```

与 `t01/gate-r03-rerun.txt`（实施方留档）逐字段一致。

## 逐项核验（对照 §6 V-01～V-04 / §7 AC-01～AC-05 / §8 T-01～T-04）

| 验证 | 观察（证据 → 关键读数） | verdict |
|---|---|---|
| V-01 · AC-01 · T-01 前置 | 门禁重跑 rc=0（上表）；ISO 尺寸/摘要与冻结记录、`SHA256SUMS`、`manifest.json` 一致；VM 内介质摘要同值；Live 基线（UEFI、61 GiB 空盘无分区表、首扇区 `076a27c7…`）见 `i01-live-baseline.json`；新 VM 布局未触碰既有盘（§10 已落实）。**祖先结论更正复核**：`git -C auto-os-distro merge-base --is-ancestor 6151fbd main` → **rc=1**，`merge-base` = `1097f41`，`6151fbd` 仅在 `origin/codex/plan-100-windows-h1`；进一步实测 `6151fbd` 对 OS-108 自己的基面 `655f4163` 也 rc=1（`rev-list --count 6151fbd..655f4163` = 6——OS-108 的「计数 6」是真实数字但**不构成祖先关系**）。OS-109 §9 T-01 对 OS-108 表述的更正**成立**。 | pass |
| V-02 · AC-02 · T-02 安装与业务 | I01：取消后 `i01-post-cancel.json` 无分区表、首扇区 `076a27c7…` 不变、`calamares` 退出。I02：`i02-install-{start,end}.txt` 时间戳差 = **272 s**，`t02-inst-46.png` 显示 `All done.`；`i02-target-after-install.json`：GPT `2bbd17c3…`、ESP 三件、G0 gen 1、锁 `aef717f9…`、仅 root/j02test。I03：`t02-i03-boot-01.png` Greeter 列 `j02 test`；`i03-i05-battery.txt`：`/`=`sda2`、`/boot`=`sda1`、`/dev/sr0` 不存在、`bootctl` 唯一条目 gen 1、UEFI 2.70/SB disabled。I04：`target.nix:25` `autoLogin mkForce false`、盘 UUID 引用、leak-grep rc=0、root SSH 拒、`sudo -n` 拒、catalog `live-only`/`not-installed-catalog-only` 标注。I05：`i05-user-battery.txt` PipeWire 1.6.6 + ES1371、`speaker-test` rc=0、wayland/COSMIC/greetd、failed 0/0。安装态身份 `probe-identity.txt`：**36/36 match**（35 载荷 + `d06.json` 逐文件与 r03 stage 字节相等），`probe-verify.txt` 12 格 rc=0，六款 ELF 摘要逐一等于冻结记录。 | pass |
| V-02 · AC-02 · T-02 应用业务键 | Counter 独立窗 0→+→+→2→↑/↓（`t02-app-counter-ind-01..06.png`）与 RQ 窗 0→2→3（`t02-app-counter-rq-01/02.png`）；Notes 独立窗拼音预编辑（`t02-app-notes-ime-02.png`：正文 `os109 ime` + 候选 `1.测试 2.侧室…`）、保存/搜索/重开，RQ 窗续写保存后库 `188c95f5…`（复审现场本地重算 `inbox-rq-01.db` 同值）；C05-A 目录链 `t02-app-term-06.png`：提示符 `~/测 试 目录`、`pwd`/`stty size`=25 82、proof.txt=`proof os109`、`cp` 后双文件 `db84fd35…`、`^C` 中断、`[AutoTerm exit: 37]`；`t02-app-explorer-02.png` 中文目录列出（标题「启动器」与 `OS109-OBS` 观察一致）；D05-A `flow2-software.txt`：`neovim-vim` `not_managed`、`job_c588335f…`/`job_7d7c54f0…` succeeded 且宿主桥同 task_id；13 个 `autonix-*.desktop`。**首败**：`t02-app-config-ind-02.png` 设置应用 Desktop 面板变空显示 `Save failed`；`config-first-failure.txt`：`GET /api/config/{desktop,autoterm,ai-daemon,ai-client,auto-musk}` 全部 404 `could not read apps/…/config.at … No such file or directory`，四个集合模块 400，包内 `share/autoos/packages/config` 无默认 `config.at`。**未执行项如实列于 §9 T-02「本轮未执行」与 `OS109-HANDOFF-OPEN-ITEMS`，未充通过**。 | pass（C07-A 首败开放） |
| V-03 · AC-03 · T-03 更新/回退/恢复 | U01：`u01-switch.txt` rc=0 **55 s** → G1 gen 2，`hello` 可用；`u01-after-reboot.txt` boot id `10debbc2…`、默认 gen 2、锁与六款 ELF 不变。R01：裸 `--rollback` rc=1（`nixosConfigurations."nixos"` 不存在，`OS109-BARE-ROLLBACK-HOSTNAME` 具名保留）；`--rollback --flake /etc/nixos#autoos` rc=0 **16 s** → G0，新终端无 `hello`、`/etc/nixos` 仍含 `pkgs.hello`（第 86 行）。R02：`r02-reswitch.txt` rc=0 **24 s** 同路径未新增代际；`r02-bootmenu.png`（Generation 2 高亮 `Boot in 5s.`）→ `r02-bootmenu-gen1-selected.png`（高亮移至 Generation 1）；`r02-after.txt` boot id `d0fc8028…`、运行系统 G0 / profile 仍 gen 2，二者分列。R03：`r03-restore-switch.txt` `R03_DIFF_CLEAN=OK`、`pkgs.hello` 计数 0、rc=0 **35 s** → gen 3 = G0 路径；`r03-after.txt` boot id `d3186fd4…`、`R03_CONFIG_CLEAN=OK`、用户哨兵/Notes 库/`proof*.txt` `sha256sum -c` 全 OK、权限 644/700。数据边界四类状态分列核对成立。 | pass |
| V-03 · AC-03 · T-03 F01/F02 | F01：联网对照 `f01-before-offline.txt`（`cache.nixos.org` HTTP 200）；离线后截图 `t03-f01-offline-proof.png`：`disabled`、`resolve-rc=1`、`ens160:unmanaged`；`t03-f01-inst-end2.png`：`Installation Failed · nixos-install failed · unable to download 'https://cache.nixos.org/nix-cache-info': Could not resolve host`，时间戳差 = **105 s**；`f01-failed-state.txt`：GPT 与两分区已建、`calamares-root-6uwvj5cu` 下 **8 个挂载点仍在**——分区未自动还原（如实记录）；恢复清理（`f01-recovery-cleanup.json/.txt`）后重装时间戳差 = **740 s** 到 `All done.`（`t03-f01-reinstall-end2.png`），冷启 Greeter（`t03-f01-coldboot.png`）。F02：`f02-wsl-run2.txt` + `f02-logs/fault-build.log`：对照 `check-config`/`flake check` rc=0 → 注入后 `build-iso` **rc=1，1 s**，错误定位 `…-source/profiles/target.nix:30:30`（逐行核对 fault log 第 19 行）→ 失败后三件套 `sha256sum -c` 全 OK、导出目录仍只有原三件、锁不变 → 恢复夹具后 rc=0 → 原交付目录三件摘要不变。 | pass |
| V-04 · AC-03 · T-04 键全集与交 1419 | §9 T-04 表 11 键逐一与上述原始收据对读一致（时间 272/55/16/24/35/105/740 s 全部由时间戳或收据 `seconds` 复算）；`交 1419 的结论`段明确「不具备归档条件」，与 §7 通过条件一致。 | pass |
| AC-04 · 独立复核（本文件） | 复审现场：门禁重跑 rc=0；冻结记录两份哈希实算一致；**装机只读回读全部命中**（见下节）；负控 F01/F02 佐证；诚实性审计通过（见发现 F-3）。 | 见结论 |
| AC-05 · merge/归档 | T-06 未执行（未勾选），`docs/reports/plan-109.md` 尚未生成，属预期状态。 | pending（挂起，见结论） |

## 安装机只读回读（复审现场，2026-12-23）

经 `tools/guest.py`（SSH 192.168.29.146，未做任何写操作）：

```
readlink -f /run/current-system
→ /nix/store/2q385iq07w21ckpfpqz6rjhxscnmcviw-nixos-system-nixos-26.05.19800101.dirty   (= G0)
ls -l /nix/var/nix/profiles/system* → system-3-link；gen1→2q385iq0、gen2→2wg6m8i5、gen3→2q385iq0，gen 3 (current)
nix-env --list-generations -p /nix/var/nix/profiles/system → 1 / 2 / 3 (current)
sha256sum /etc/nixos/flake.lock → aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba
cat /proc/sys/kernel/random/boot_id → d3186fd4-020e-4514-a4ee-989ae863b2e9   (= r03-after.txt)
sha256sum 用户四件 → 哨兵 95b0c4af…、inbox.db 188c95f5…、proof.txt/proof2.txt 均 db84fd35…（与 t03/r03-after.txt 及 plan 一致）
六款 ELF sha256 → counter 40786096… / notes af43b87e… / explorer fa4f8266… / term f348fa36… / launcher 0aad83c9… / config 5b55ccbc…（全 64 位与冻结索引一致）
ls /run/current-system/sw/share/applications | grep -c autonix → 13
curl http://127.0.0.1:17701/api/health → {"ok":true}
curl http://127.0.0.1:17701/api/config/desktop → http=404
  {"error":"could not read apps/desktop/config.at (/home/j02test/.config/autoos/apps/desktop/config.at): No such file or directory (os error 2)"}
```

即：装机当前仍处于 R03 后状态（gen 3 = G0 集合），且**首败在装机上至今仍复现**。

## 11 个安装/恢复键与应用业务键

| 键 | verdict | 复审证据 |
|---|---|---|
| I01 取消不写盘 | pass | `i01-post-cancel.json`（无分区表、`076a27c7…` 不变） |
| I02 空盘安装 | pass | 272 s 时间戳复算；`t02-inst-46.png`；`i02-target-after-install.json` |
| I03 断介质启动与登录 | pass | `t02-i03-boot-01.png`；`i03-i05-battery.txt`（无 `/dev/sr0`、gen 1 唯一条目） |
| I04 配置与权限隔离 | pass | `target.nix:25` autologin off、盘 UUID、root SSH 拒、`sudo -n` 拒、catalog 角色标注 |
| I05 基本功能 | pass | `i05-user-battery.txt`（PipeWire/speaker-test/显示/会话/failed 0）；IME 见 Notes 截图 |
| U01 更新跨重启 | pass | 55 s；G1 gen 2；boot id `10debbc2…`；锁与六款 ELF 不变 |
| R01 运行中回退 | pass（裸命令首败具名保留） | 16 s 回 G0；裸 `--rollback` rc=1 → `OS109-BARE-ROLLBACK-HOSTNAME` |
| R02 菜单回退 | pass | 两张 bootmenu 截图；`r02-after.txt` 运行系统/profile 分列 |
| R03 配置源恢复 | pass | 35 s；gen 3 = G0 路径；`R03_DIFF_CLEAN/CONFIG_CLEAN=OK`；四文件 `sha256sum -c` OK |
| F01 安装下载失败 | pass | 105 s 失败对话框截图；`f01-failed-state.txt` 分区未还原；740 s 重装；冷启 Greeter |
| F02 构建失败保护 | pass | `f02-wsl-run2.txt` + `fault-build.log`（`target.nix:30:30`）；三件套与锁不变；修复后 rc=0 |

| 应用业务键 | verdict |
|---|---|
| D05-A V-04/05/07/08 | pass（`flow2-software/ro/v05.txt`；V-05 分离任务、`interrupted` 与重试在 `flow2-v05.txt`） |
| C03-A（Notes） | pass（预编辑/取消/提交/保存/搜索/两窗重开）；附件/冲突拒写/写失败重试 **unverified**（如实列待验） |
| C05-A（目录链） | pass（`t02-app-term-0*.png`：pwd/stty/proof/Ctrl-C/exit 37/无残留）；缺库拒绝与 Term RQ 窗 **unverified** |
| C06-A | open（仅经目录链间接覆盖；专项二次聚焦/迟到回执/双用户重登/卸载失效 unverified） |
| C04-A | open（仅中文目录列出与「在终端打开」；205 项比对/冲突取消/链接保护/下载与缺服务/目录移交 unverified） |
| C07-A（设置） | **open · 首败**（`OS109-CONFIG-FRESH-USER-NO-DEFAULTS`；装机上至今 404 复现，本复审实测） |
| B08-A | open（仅同版 `libautoterm_core.so` 随包 + AutoTerm 实开 PTY；三套测试套 unverified） |
| B09-A | open（仅 Counter 两窗口指针命中与键盘；两档缩放/视频/音频/`libmpv` unverified） |
| OS-107 四格（Counter/Notes A2R 两模式） | pass（同版复核，截图 + 收据） |

## 发现

1. **F-1（高 · 阻断归档）· C07-A 首败未修复**　判据：§7「首败需具名修复和重验」「独立复审确认无漏项后方可归档或签收」。证据：`config-first-failure.txt`（5 个单文件模块 404、4 个集合模块 400）、`t02-app-config-ind-02.png`（`Save failed`）、包内无默认 `config.at`；本复审装机只读回读同错误 404 仍复现。预期：新用户可读写设置模块；实际：空白安装的普通用户无法读写任何模块。归属 `auto-os-config`（债务 `OS109-CONFIG-FRESH-USER-NO-DEFAULTS`，open，关闭条件含「D06 同版空盘安装机复验 C07-A」），修复会改 `share/autoos/packages/config` 身份 → **大概率触发 D06 重冻**。处置：T-06 归档挂起正确；修复 + 重冻 + 同版重验 C07-A 后方可归档或由 1419 具名裁定。
2. **F-2（低）· F02「首跑作废」的引证不可见**　计划 §9 T-03 称首轮夹具 `nix: command not found` 作废、`f02-wsl.txt` 保留对照。实读 `t03/f02-wsl.txt`（mtime 2026-12-23 03:10）：内容是**一轮完整有效的对照序列**（对照 rc=0 → 故障 rc=1 → 三件套 OK → 修复 rc=0），与 `f02-wsl-run2.txt` 结构相同；`t03/` 全目录 grep 无 `command not found`。预期：引证文件应含作废原因；实际：作废首轮的原始输出不在材料中（疑被后续完整运行覆写）。影响：不影响 F02 结论（run2 自身完整成立，且现存两份完整收据），属证据卫生问题；建议报告 `docs/reports/plan-109.md` 注记「作废首轮的原始输出未留档」。
3. **F-3（低）· F01 脚本收据与引用截图的 `getent` 返回码不一致**　计划称离线后 `getent hosts cache.nixos.org` 无结果并引 `t03-f01-offline-proof.png`（图中 `resolve-rc=1`，支持「无结果」）；但脚本收据 `f01-offline.json`（seconds=837.85，疑似 DNS 长挂起）同命令记录 `resolve-rc=0` 且无地址输出（另有 `curl-rc=0` 伴 `http=000` 的异常组合）。预期：两处一致；实际：脚本收据返回码反常（疑 stub resolver 缓存所致），但截图、`nmcli disabled`、`http=000` 与安装器自身 `Could not resolve host` 相互印证，离线事实成立。属记录口径注记，不改变 F01 结论。
4. **F-4（信息）· F02 注入形态**　注入按 `f02.sh` 为向 `profiles/target.nix` **末尾（模块闭包 `}` 之后）追加**一行，产生的是 `target.nix:30:30` 语法错误（`fault-build.log` 逐行核对一致），而非「未定义包」求值错误。计划「在配置求值点失败并定位到 `…-source/profiles/target.nix:30:30`」表述准确，「内加入」措辞略松。负控效力（坏配置 → rc=1 1 s → 产物与锁不变 → 修复后 rc=0）成立。
5. **F-5（信息）· 探针收据尾部 rc=1**　`probe-identity.txt` 末行 `rc=1` 是远程 shell 末尾命令（`ls /boot/EFI/OS` 等不存在路径）的退出码；身份判定 36/36 由本地逐文件比对得出，与该 rc 无关。计划引用的「36/36 match」准确。
6. **F-6（信息）· OS-108 祖先表述更正成立**　复审现场：`merge-base --is-ancestor 6151fbd main` rc=1、merge-base `1097f41`；且对 OS-108 原表述的基面 `655f4163` 亦 rc=1——OS-108 archive 文本「`655f4163` 是 `6151fbd` 的严格后代（`merge-base --is-ancestor` 成立，计数 6）」中计数为真、祖先断言为伪（两线在 `1097f41` 分叉）。OS-109 的更正只改文档事实、不动冻结候选，处理得当。

## 诚实性审计

- 计划 §9 T-02「本轮未执行（保持待验，不得记通过）」与 T-04 的业务键小结逐项对照：AV 开发配置、C04-A 205 项比对、C06-A 专项、C07-A 除首败外各项、B08-A 测试套、B09-A 缩放/媒体、Notes 附件/冲突/写失败、各应用 RQ 窗业务——**均标注待验/开放，无一处记为通过**（grep 复核：`C06-A 仅经目录链间接覆盖，专项待验`、`B08-A 仅同版库随包…测试套未跑` 等）。
- DEBTS.md：`OS109-CONFIG-FRESH-USER-NO-DEFAULTS`（open，阻断 C07-A）、`OS109-BARE-ROLLBACK-HOSTNAME`（open，低）、`OS109-HANDOFF-OPEN-ITEMS`（open，零执行项不得抵扣）、`OS109-OBS`（open，观察）与计划记载一致；`OS108-HANDOFF-OS109-OPEN-ITEMS` 的签收进度段与 §9 T-02 一致，且「仍开放」清单齐全——未发现任何未执行项被写成已通过。
- 首败（设置应用）在计划、债务台账中均为「开放」，与本复审装机实测（404 仍复现）一致。
- `status: execution_done`、`current_step: 4`、T-01～T-04 勾选、T-05/T-06 未勾选，与证据状态吻合；计划自记「不具备归档条件」的结论**正确**。

## 剩余限制

- 未重放 GUI 业务操作（Counter/Notes/目录链/设置首败以截图 + 收据 + 装机只读回读为准）；未重跑 F01 两次安装与 F02 WSL 构建（以收据为准）；未重算 Live 侧 ISO 全量摘要之外的写盘过程。
- `docs/reports/plan-109.md`（T-06）与 auto-lang 侧排期文件更新未发生，本复审不覆盖其内容。
- 1419 联签所需的「同版系统结论」本案已具备；但 1418 侧结论与 1419 具名裁定不在本复审范围。

## 归档前必须闭合的门禁（T-06 前置，按 §7）

1. **C07-A 首败具名修复**（owner auto-os-config）：发行包提供默认 `config.at` 或后端默认应答 + 集合模块可读空集合；修复改变包身份 → 按 OS-108 冻结流程**重冻 D06**（新候选），门禁 rc=0。
2. 在重冻后的同版空盘安装机上以普通用户**重验 C07-A**（切页编辑、复读、重开、重启持久化），更新 `OS109-CONFIG-FRESH-USER-NO-DEFAULTS` 关闭记录。
3. `OS109-HANDOFF-OPEN-ITEMS` 的未执行项：在本案补做，或由 1419 具名范围裁定并同步交接表（§10 待用户裁定 ②）。
4. `docs/reports/plan-109.md` 明列：F-2～F-5 注记、未执行项与 B08-A 同版复用口径；不得将未执行项写成通过。
5. 报告与归档后守卫清理按 §8 T-06 执行（`plan-artifacts/plan-109` 折叠、`wt-guard` 检查 `.wt/os-109/`）。

## 结论

**blocked。** 依据 auto-plan-review 判表：不存在可判 `pass` 的条件——§7 明文要求「首败需具名修复和重验」且「独立复审确认无漏项后方可归档或签收」，而 C07-A 首败（`OS109-CONFIG-FRESH-USER-NO-DEFAULTS`）未修复，本复审在装机上实测其仍复现（`/api/config/desktop` 404）；下一步（归档/联签）取决于 **auto-os-config 的具名修复与可能的 D06 重冻**及用户对未执行项的裁定（§10 ①②），属「后续步骤依赖具名责任方/用户决策」的情形，故判 `blocked` 而非 `needs_fix`（本案 auto-os 侧工作本身无可本仓修复的缺陷；F-2～F-5 均为记录口径注记）。已验部分的质量陈述：11 个安装/恢复键在 `d06-r03` 上的证据全部可复算并经本复审独立重算（门禁 rc=0、时间戳/摘要逐项复核、装机只读回读全命中）；已验应用业务键证据成立；诚实性审计通过——未执行项与首败无一被充作通过。修复 + 重冻 + 同版重验 C07-A（或 1419 具名裁定范围）完成前，T-06 保持挂起；届时本计划可径行归档复审（AC-05），无需重新走本 T-05 的全部实测——仅需复核新候选身份、C07-A 重验证据与门禁。

---

## 归档复审（AC-05，2026-12-23 · `d06-r05` 与范围裁定闭合）

复审对象：`d06-r05` 冻结记录（`docs/reports/plan-109-freeze.json`）、C07-A 修复与同版重验、第二至八批补做收据、2026-12-23 用户具名范围裁定、刷新的交付报告 `docs/reports/plan-109.md` 及守卫清理结果。原 T-05 `blocked` 记录完整保留作历史依据。

### 1. F-1（`OS109-CONFIG-FRESH-USER-NO-DEFAULTS`）闭环核验

- **修复提交**：`auto-os-config` PLAN-020（`36ca54f` 缺文件回落默认模板 + `a94390e` 不要求 `Content-Type` / `8ddd4d0` 复审收尾；当前 HEAD `efda71e` 交接注记）。发行仓 `auto-os-distro` HEAD `936e5b7b3d06ae8a3b53a287fc6b273a8e1b9a77`（`r05`，干净）。
- **冻结身份一致**：`docs/reports/plan-109-freeze.json` 与 `D:/autostack/plan-artifacts/plan-109/auto-os-distro/r05/d06-r05-freeze.json` 实算 SHA-256 同为 `9bc0fa22193648f87f1c5117815795b5092bd807114ddc352898bea338f55c16`；相对 `d06-r03` 仅更换 `payload/libexec/autoos/bin/auto-os-config-back-server`（`770aeabb…` → `4f3eb662…`）。
- **门禁复跑（清理前与清理后各一次）**：
  ```
  python -B scripts/check_d06_candidate.py docs/reports/plan-109-freeze.json \
    --stage D:/autostack/plan-artifacts/plan-109/auto-os-distro/r05/d06-pack/stage \
    --iso D:/autostack/plan-artifacts/plan-109/auto-os-distro/iso/936e5b7b3d06ae8a3b53a287fc6b273a8e1b9a77/aunix-26.05-x86_64-linux.iso \
    --pack D:/autostack/plan-artifacts/plan-109/auto-os-distro/r05/d06-pack/os108-d06-r05.tar.zst \
    --distro D:/autostack/auto-os-distro \
    --rollback D:/autostack/plan-artifacts/plan-106
  → rollback: 22 D04 inputs match SHA256SUMS
  → {"apps": 6, "candidate": "d06-r05", "checked": ["stage", "pack", "iso", "distro", "rollback"],
      "generation": "D06", "index_sha256": "bbbede5c0438f08bf8a4363a260bd2b4491126478793b3fcd70ff8792776db50", "payload_files": 35}
  → rc=0（清理前、清理后均通过）
  ```
- **重验回读**：`auto-os/c07a/r05-probe-identity.txt` 示 `identity 36/36 match`（尾行 `rc=1` 与 F-5 同源，系远程末尾命令退出码）；`r05-save-1.txt` 实证 `apps/desktop/config.at` 首次保存连父目录建立、`dock_position : "top"` 合并保存与 `.bak` 生成、HTTP 接口回读一致；`r05-reboot.txt` 实证重启（boot id `b17b889e-b7eb-4210-8d64-003121afadc7`）后文件与接口一致。原阻塞项 `OS109-CONFIG-FRESH-USER-NO-DEFAULTS` 闭环成立。

### 2. 诚实性与范围裁定核验

- 按 2026-12-23 用户具名裁定：① `OS109-CONFIG-THEME-READBACK` 与 `OS109-CONFIG-SYSTEM-INFO-EMPTY` 维持开放记债，不出 `d06-r06`，转交 PLAN-1419 裁定；② 本机不可测（B08-A PTY 测试套、AV 开发配置、B09-A 视频与 `libmpv`）与契约/缺陷阻断（`OS109-EXPLORER-CWD-IGNORED`、`OS109-LAUNCHER-LIST-IGNORES-PACKAGES-ROOT`、`OS109-SECOND-ACTIVATION-NEW-INSTANCE`）具名转交 PLAN-1419；③ 其余未执行/受阻项（含第八批 `OS109-OBS` ⑬ 阻断的 Notes 两窗冲突拒写、附件/写失败重试/服务缺失恢复、C06-A 迟到回执/拒绝不入历史/双用户重登/卸载失效、C07-A 其余子项与 Config 内 PTY、Explorer RQ 窗内业务、AutoTerm 缺库拒绝）停止补批并具名转交 PLAN-1419。
- 核对 `docs/reports/plan-109.md`、`docs/plans/DEBTS.md`（`OS108-HANDOFF-OS109-OPEN-ITEMS` closed 归口、`OS109-HANDOFF-OPEN-ITEMS` 完整列账）与计划 §9：所有旧的 `d06-r03` / 首败开放 / 挂起残留表述已清除，无任何未验或受阻项被写成通过。
- `auto-lang` 侧排期文件（`v06-m3-m35-execution.md`、`1418-m3-language-candidate-acceptance.md`）按裁定未改动，留待 PLAN-1419 统一更新；本轮提交留本地，未推送。

### 3. 清理与守卫核验

- **运行中 VM 处置**：清理前实查 `vmrun list` 发现 `PLAN-109-R05/Aunix-R05.vmx` 仍在运行，已先执行 `vmrun stop ... soft`（`rc=0`），复查 `vmrun list` 仅余无关的 `E:\AutoOS\vms\PLAN-001\AutoOS-COSMIC.vmx` 且无 `*.lck` 目录后才开始删除。
- **reparse point 守卫**：对 6 个待删目录（`vm/PLAN-109`、`vm/PLAN-109-R04`、`vm/PLAN-109-R05`、`auto-os-distro/iso/42582d2b…`、`auto-os-distro/r04`、`c07a`）逐个执行 `pwsh -NoProfile -File D:/autostack/wt-guard.ps1`，全部 `clean`（`rc=0`）。
- **释放与持有**：删除 9,528 文件 / 54,772,399,043 B（约 51.0 GiB）；具名持有 559 文件 / 5,335,529,280 B（约 5.0 GiB：`auto-os-distro/iso/936e5b7b…`、`auto-os-distro/r05`、`auto-os`、`tools`、`vm/shots`）供 PLAN-1418 / PLAN-1419 核验，清理后门禁复跑 `rc=0`。
- **专树与分支**：`D:/autostack/.wt/os-109` 不存在；已合并分支 `codex/os-109`（`fc7c510`）已安全删除（`git branch -d`）。

### 4. 归档复审结论

**pass with notes（归档放行）。** T-05 的 `blocked` 判定已由 `d06-r05` 闭环修复与 2026-12-23 用户具名范围裁定解除；AC-01～AC-05 均满足。注记：`OS109-CONFIG-THEME-READBACK`、`OS109-CONFIG-SYSTEM-INFO-EMPTY`、`OS109-RQ-EXPAND-CLOSES-WINDOW`、`OS109-BARE-ROLLBACK-HOSTNAME`、`OS109-OBS` ①–⑬ 及 `OS109-HANDOFF-OPEN-ITEMS` 保持开放并完整移交 PLAN-1419。
