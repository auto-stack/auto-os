# OS-107 M3 C02 · Counter 与 Notes 安装机八格 独立复审

2026-12-22 · PLAN-107 r3 · stage: review · review_scope: T-05（AC-04） · outcome: conditional-pass（有条件通过）

复审由未参与实施的独立 agent 上下文执行（verify, don't trust）。送审计划为主检出 `docs/plans/107-m3-counter-installed-matrix.md`（r3，`status: execution_done`，T-01～T-04 已勾选）；债务台账取 worktree 检出 `docs/plans/DEBTS.md` 末尾 9 条 `OS107-*`。全部数值为本复审对原始证据**现场重读或重算**所得，非转抄实施记录。复审手段：`D:/autostack/plan-artifacts/plan-107/auto-os/` 下 receipts 47 份中全文开读 27 份、screenshots 204 张中开读 33 张（含全部读回拼接表）、`db/` 8 份库副本逐字节 sha256 复算并与 JSON 转储对账、`tools/`（sshg.sh、vnc.py、rqhost.sh、dbdump.py、v01_reject.sh）与 `logs/xbuild-auto.log` 审读、收据时间戳重算（首帧、HostLost 时延、代际切换耗时）、[W3 八格判据](../../../auto-lang/docs/design/strategy/v06-m3-wave3.md#acceptance)原文逐格比对。**未连接虚拟机（192.168.29.144）、未运行 cargo/构建、未修改产品代码与计划文件**；本复审在仓内新增文件仅本文件（worktree `codex/os-107`，基点 `db88f86`，另见未跟踪的 `docs/reports/plan-107.md` 属实施方 T-06 材料，本复审未改动）。

## 逐项核验（对照 §6 V-01～V-04 / §7 AC-01～AC-03 / §8 T-01～T-04 与 W3 八格判据）

| 验证 | 观察（证据文件 → 关键读数） | verdict |
|---|---|---|
| V-01 · AC-01 · T-01 身份与负控 | `receipts/t01-identity.txt`：Counter ELF `40786096…`（`555 root:root 53836064` B，`file` 实测 ELF64 x86-64 PIE）、manifest `f7fcf899…`、release `8feb40e2…`、source `c1f155e2…`；Notes ELF `af43b87e…`（66,669,064 B）、manifest `e73f8d20…`、release `61f299f2…`、source `330c26a2…`；`ui-desktop` `6aa42b62…`、`auto-ui-tool` `d5a2dc02…`、`d04.json` `1a1e7039…`；两款 `services=[]`；用户数据 `~/.local/share/autoos/{counter,notes}`（inbox.db 40,960 B）；`.cargo/.rustup/.auto*` 不存在；autostart 进程 `auto-ui-tool rqhost` 在位；系统代 `bcg1ijhz…`。`receipts/t01-v01-reject.txt` + `tools/v01_reject.sh`（隔离副本 `/tmp/os107-reject-5NqhFx`，byte18 写 `\267`=0xb7）：baseline rc=0，release 坏摘要 / manifest 坏摘要 / wrong-arch(machine=0x00b7) / 缺 release / source 失配五例均 rc=1 且错误文案具名（`elf_sha256 mismatch`、`machine=0x00b7`、`failed to read release manifest`、`source_sha256 mismatch`），原件摘要不变 rc=0。 | pass |
| V-02 · AC-02 · C02-3（A2R 独立窗） | `screenshots/c02-3-sheet-a/b/c.png`：0→1→2→1→0→1→0→−1→2，关窗子进程回收、重开恢复 0；键盘分支（↑↓Home）与鼠标分支（+/−/Reset/连点）齐备，合 W3「核真实 ELF、键盘与点击分支，关闭重开恢复初值」。CLI 启动四参数收据见 `c02-4-launch-ab.txt` exec_line（同族入口）。 | pass |
| V-02 · AC-02 · C02-4（A2R 独立 RQ） | `screenshots/pair-sheet-1/2/3/4/6.png`：乙 −1 → 甲 1→0→（键盘）1 → 切焦乙 −2、甲仍 1 → 乙读回 −2 → 点 + 至 −1；宿主重启后新实例 c 由 0 起到 1（旧事件不重投）。`receipts/c02-4-launch-ab.txt`（两 user 单元、`adopt counter -> os107c02-app-2`）、`c02-4-loss.txt`（SIGTERM 后 b/c 两客户端 host lost +1.95 ms/+2.71 ms、`exit=HostLost`、`leftovers: counter=0 rqhost procs=0 ui-desktop=0`、宿主 `inactive success 0`、sock/lock 残留即观察①）、`c02-4-pair-launch.txt`（同名缺宿主 `connect os107c02: Connection refused` rc=1 `status=1/FAILURE`）、`c02-4-restart.txt`（新宿主 serving、`adopt -> os107c02-app-1`）。断连退出、宿主重启、实例隔离全部有据。**例外**：「关甲 `exit=Closed revision=3`」一行在全部证据树中 grep 0 命中（见 F-1）；「末窗关闭宿主 rc=0『末窗关闭——daemon 退出』」该消息串收据仅在 autostart 宿主（`reboot-journal.txt`），专属宿主无对应收据（见 F-1）。 | pass（附 F-1 修正项） |
| V-02 · AC-02 · C02-1（AV 独立窗） | `screenshots/avi-sheet-1.png`：0→1→2→1→3→0（点 +、↑、↓、连点、Home）；`avi-07-edited.png`（00:52）：改源后 `AV-107: 7`，`receipts/av-c02-1-source-edit.txt` 源 diff（count 0→7、标签 Counter→AV-107、app.at `98c3769d…`）+ 同版 A2R `Counter: 0` 可区分；收据 `leftover auto-ui-tool=0`、单元 `93.7M memory peak`。合 W3「键鼠分别验证，改源码重跑」。 | pass |
| V-02 · AC-02 · C02-2（AV 独立 RQ） | `screenshots/avrq-04-a2.png`（甲 2）、`avrq-sheet-2.png`（0/3 终态对）、`p14.png`（重开 c=1，11:57）；`receipts/av-c02-2-loss.txt`：两客户端 `exit=HostLost`（rev=9014/8683）、`leftovers: auto-ui-tool=0 auto=0 listeners=0`、重启宿主 `adopt App -> os107av-app-1`（480x680）。 | pass |
| V-02 · AC-02 · C03-3（A2R 独立窗 Notes） | DB 链（`db-*.json` 与 `db/*.db` 副本 sha256 逐字节一致）：n14 修订 2（标题中文/正文「正文测试 body-107」）→ n21 修订 3（A-WRITE，冲突）→ n25 修订 4（B-RETRY）→ n25/n26/n28 三份 sha 完全相同 `8dbd4ffd…`（0555 期间三次重试库零变化）→ n30 修订 5（A-OK2）→ n32 修订 6（B-OK，Discard 后重存）。截图：`n03-preedit`（zhong'wen 候选窗）、`n14-saved`（Saved）、`n22-b-conflict-full`（「Save failed. Retry or discard.」+ B-DRAFT 草稿保留）、`n25-ro-failed`（同提示 + RO-FAIL）、`n10/n11`（正文起预编辑后搜索框当时为空、组合「焦点测试」落入搜索框、正文未收到）、`n15`（搜「测试」命中）、`n12`（zzzz 无命中）。合 W3「写失败保留草稿和原 revision，恢复后再存」。 | pass |
| V-02/03 · AC-02/03 · C03-4（A2R 独立 RQ Notes） | `screenshots/r01.png`（RQ 初开 480×320 仅 FeaturePack 可见）、`r07-preedit2`（正文候选窗）、`r08-saved`（正文END-RQ 提交、Saved）、`r09-reopen`；`receipts/c03-4-launch.txt`（专属宿主 os107n、`adopt notes -> os107n-app-1`、480x320）、`c03-4-loss.txt`（Stopped→host lost +0.93 ms、`exit=HostLost`、数据目录打开文件数 0、停止后目录仅 inbox.db 无 -wal/-shm、`leftovers: notes=0 ui-desktop=0 listeners=0 9247=0`）；DB `db-r08-rq-saved.json` 修订 8 = `db-after-reboot.json`（sha `c6369a82…` 前后一致）。合 W3「宿主重启及文件句柄和映射释放」。 | pass |
| V-02 · AC-02 · C03-1（AV 独立窗 Notes） | `receipts/av-c03-1-first.txt`（首败：auto-web 源缺失，见 F-3 口径）、`av-c03-1-second.txt`（`topology: merged (in-process)`）、`screenshots/avn-08-body.png`（正文 AV-body-107、Unsaved changes）、DB `db-av-notes-saved.json` 修订 2、sha `50bb5c5b…` 与安装态库（`c6369a82…`/`97dc018b…`）不同——AV 库在开发默认目录，与安装态非同一份 ✓。 | pass |
| V-02 · AC-02 · C03-2（AV 独立 RQ Notes） | `screenshots/avnrq-07-preedit`（正文候选窗出现）、`avnrq-08/09`（组合 `jiaidian` 落搜索框、正文未收到该组合）、`avnrq-16-search-hit` + `avnrq-sheet-8`（搜「测试」汉字提交、定位「中文」笔记）、DB `db-av-notes-rq-saved.json` 修订 4（sha `6643138d…`）。合 W3「切焦点不把组合文字交给另一实例（未观察到跨实例）、搜索定位刚保存的笔记」。 | pass |
| V-03 · AC-03 · 故障与负控 | 专属宿主 SIGTERM→HostLost 双格有据（上两行）；同名缺宿主 rc=1（c02-4）；自启动宿主末窗退出（`reboot-journal.txt` 行 27）；退出后 socket/lock 残留但监听 0、同名可覆盖（观察①=债务 OS107-RQ-SOCKET-RESIDUE）。 | pass |
| V-04 · AC-03 · T-04 重启、菜单、缩放 | `screenshots/reboot-sheet-1.png`（独立窗 0→3）、`reboot-sheet-2.png`（RQ 甲 2 / 乙 1，切焦不串写）、`reboot-13-notes-100.png`（Notes 独立窗读回「中文」+ 正文，正文与修订 8 库内容逐字一致）、`scale-05/06/08/10`（150% 下乙 1→2、甲→3，真实指针命中分别改变对应窗）、`scale-11/12`（改回 100% 后甲仍 3）；`receipts/reboot-notes-rq-nohost.txt`（末窗退出后菜单点选 `notes=0` 无窗无进程=首败 4；另起专属宿主同一菜单可开）；`reboot-timings.txt` 内存峰值 114.9M/22.6M/8.8M/104.2M/112.6M 与 §9 逐一相同。 | pass |
| §9 数字重算 | Counter RQ scope 启动→首帧 00:32:26.211871→.309123 = **97.3 ms ≈ 98 ms** ✓；Notes RQ 00:47:13.535078→.745923 = **210.8 ms ≈ 211 ms** ✓；C02-4 HostLost +1.95/+2.71 ms（「约 3 毫秒内」）✓；C03-4 +0.93 ms（「1 毫秒内」）✓；dev 切换 00:21:54→00:22:07 = 13 s ✓、回 target 00:28:19→00:28:38 = 19 s ✓；交叉构建 `logs/xbuild-auto.log` `Finished release … in 4m 43s`、rc=0 ✓，产物 sha `c493429a…`（`av-inputs.txt`）✓，旧 `auto` `91230e0f…`（`av-inputs-153.txt`）、交付 `auto` `19c40bf0…` ✓；AV 输入 tar：counter-src `f6d10444…`、auto-notes `f57da615…` ✓；dev 配置五哈希（01730ff6/ffa20fbc/bd26248d/a6e973e1/a16b7f24）在 dev 与用户两种配置收据中逐字相同 ✓；cosmic-settings SIGABRT + core（`reboot-journal.txt` 行 32-39）✓。 | pass |

**未支持断言（不计入通过，也不构成否决）**：见 F-1～F-3。八格主体、四条 V、三条 work-AC 的证据链完整；「有条件」仅针对 §9 中若干无收据支撑的具体表述。

## 发现

1. **F-1（中）· §9 C02-4 两条 journal 级断言无收据**　(a)「关甲（`exit=Closed revision=3`，同代宿主继续服务）」——`grep -r "exit=Closed"` 在 plan-107 全证据树 0 命中，唯一 `exit=` 收据行均为 `exit=HostLost`。(b) C02-2/C02-4 的「末窗关闭宿主 rc=0『末窗关闭——daemon 退出』」——该消息串仅见于 autostart 宿主（`reboot-journal.txt`，且该行本身未带退出码）；专属宿主 os107c02/os107av 的末窗关闭无收据，rc=0 仅在 SIGTERM 停止路径（`c02-4-loss.txt` `inactive success 0`）有据。周边交互（乙 −2/−1 读回、宿主继续服务、c 从 0 起）有 pair-sheet 与 restart 收据支撑，判定为**表述越出证据**而非虚构，但归档文本必须修正为有据口径或补收据。
2. **F-2（低-中）· boot id 无收据**　§9 现场「重启前 boot id `2af959bd…`，重启后 `1d106239…`」——grep 全证据树 0 命中，无任何文件含这两个值。重启本身由 `reboot-*` 截图链与 00:28→00:31 的 journal 断点间接可证，但这两个具体值不可复算。
3. **F-3（低）· 三处具体数字/机制无 107 收据**　(a)「合并后端首次编译 1 分 12 秒（dev，422 个 crate）」——收据中唯一 `Finished` 行为 0.32 s（缓存构建），无编译时长与 crate 计数记录。(b) C02-3「`AUTO_OS_ELF_SHA256=40786096…` 注入」与 C03-3「`NOTES_DATA_DIR=…` 注入」——107 收据无该环境变量行；launcher 注入行为有 OS-106 `probe-all.json` 先例佐证（间接），但本案未留直据。(c) 交叉构建源钉定「auto-man@664b9adc」现不可从工作树复验：`D:/autostack/.wt/os-107/auto-lang` HEAD 已前移至 `9b8f5026f5`（describe `v0.6-M2-388-…`，与版本串 `v0.6-pre-1277-…-g664b9ad` 不同代），可复算锚点仅剩产物 sha `c493429a…`（收据在）与版本串（计划文本）；另「auto-man@」称谓与实际编译来源（auto-lang 仓 crates，`xbuild-auto.log` 路径可见）措辞不精确。
4. **F-4（低）· `--rollback` 失败叙述与代次列表不尽吻合**　§9 称「`--rollback` 从开发配置回不到用户配置（上一代同为开发配置）」——无直接收据；`av-user-rollback.txt` 的代次列表仅 2 代且 gen 2（2026-12-21 21:57:23，OS-106 dev 代）标 `(current)`，与「dev switch 新建代 → 上一代同为 dev → 回滚失败」的叙述（应出现 ≥3 代）不吻合。终态（`bcg1ijhz` 现役、rustc/cargo/zig/auto=MISSING、五哈希不变）已证实，不影响 V-04，但该失败叙述应降级为观察或补收据。
5. **F-5（低）· 缩放腿只覆盖 RQ 两窗**　§9 T-04 缩放仅测 RQ 两实例（150%→100%）；独立窗未在本案 150% 复测，§9 未明示此范围。独立窗缩放有 UI-286 r10 前证（DEBTS.md B09 条：150% wgpu / 100% tiny-skia 真实指针命中），故不构成必验缺口，但 W3 C02 判据为「逐格验键鼠、焦点、缩放、关闭和实例隔离」，建议 §9 补一句范围划分或并入交接说明，避免归档后读作八格全覆盖。
6. **F-6（低）· 债务 OS107-NOTES-AV-SAVED-LABEL 归属窗口写错**　该条称「AV 独立窗」脏态仍读 `Saved`；实据为 **AV RQ 窗**（`avnrq-06`：未保存草稿 + Saved 标签），而 AV 独立窗脏态显示 `Unsaved changes` 行为正确（`avn-08-body.png`）。登记事实存在，窗口应更正为 RQ。
7. **F-7（信息）· 记法与零碎**　(a) C02-3「（`0121010` 与 UI-277 预期一致）」漏写末两位读数（−1、2），完整链以 sheet-a/b/c 为准。(b) C02-1「关窗后 auto/auto-ui-tool 进程归零」仅 auto-ui-tool=0 有收据行（auto 由 unit inactive 覆盖）。(c)「四份菜单 Exec 绑定 OUT 内…四参数」在 107 收据中仅 counter/rq 的 `exec_line` 全参数可证，其余三份沿用 OS-106 同 OUT 验证。(d) 改回 100% 后乙窗读数无清晰单帧（`scale-12-b` 显示 3，窗口归属不明）。(e) `avnrq-06` 出现「Unsaved draft kept aside (Recover/Dismiss)」恢复横幅、`reboot-journal.txt` 含 `src/wayland/mod.rs:274` panic（伴随 cosmic-settings SIGABRT），两者 §9 未提，均不影响判定。(f) AV RQ 窗正文 IME 提交落为 ASCII `zhengwen`（候选窗有汉字候选，`avnrq-13→14`）；§9 只声称「预编辑候选窗出现」，未声称汉字提交，不算虚报，但 AV RQ 格正文的汉字提交实际未达成，建议报告补记。
8. **F-8（信息）· 附件格如实保持待验**　`c03-3-attach.txt`：9247 上传/list/raw/download 全 404、下载 0 字节（空文件 sha）、后端 fd 无数据目录文件；`services=[]` 与 d04.json 一致；§9 明写「未触达，保持待验」且债务 OS107-NOTES-ATTACHMENT-UNVERIFIED 登记——处理正确，非缺陷。

## 债务核对（9 条 OS107-* ↔ 证据）

| 条目 | 核对结果 |
|---|---|
| OS107-RQHOST-NOT-RESTARTED | ✓ `reboot-journal`（末窗退出）+ `reboot-notes-rq-nohost`（notes=0、无进程）+ `c02-4-pair-launch`（rc=1 refused）；重启前后各一次属实 |
| OS107-RQ-SOCKET-RESIDUE | ✓ `c02-4-loss`（sock/lock 保留、监听 0）+ `c02-4-restart`（同名新宿主可起） |
| OS107-NOTES-DEFAULT-LAYOUT | ✓ `r01`（480×320 仅 FeaturePack）、`n07/r02/max` 系列；「A2R 与 AV 相同」有 `avn-04/05`、`avnrq` 系列旁证 |
| OS107-IME-COMPOSITION-FOLLOWS-FOCUS | ✓ `n10/n11`（A2R「焦点测试」落入搜索框、正文未收到）+ `avnrq-08/09`（AV RQ `jiaidian`）；「未观察到跨实例」与证据一致 |
| OS107-NOTES-RETRY-AFTER-WRITE-FAILURE | ✓ n25/n26/n28 三份库 sha 逐字节相同（重试零写入）+ n30/n32（Discard 后重存成功） |
| OS107-COSMIC-SETTINGS-ABORT-ON-SCALE | ✓ `reboot-journal` 行 32-39（SIGABRT + core，缩放本身生效） |
| OS107-DEV-PROFILE-AV-TOOLCHAIN | ✓ `av-c02-1-first/second`（executor-unregistered）、`av-c02-1-second`（clone 失败）、`av-c03-1-first`（auto-web 缺源）、`xbuild-auto.log`；cc/ar 垫片脚本在 `tools/xtools/`（zig-cc/zig-ar/zig-ld）——但「交入 OpenSSL 头与库」无独立收据（低） |
| OS107-NOTES-AV-SAVED-LABEL | 事实在、**窗口归属错**：实为 AV RQ 窗（avnrq-06），AV 独立窗显示 Unsaved changes 正确（avn-08）——见 F-6 |
| OS107-NOTES-ATTACHMENT-UNVERIFIED | ✓ `c03-3-attach`（404×3、services=[]、仅 Refresh）+ §9 明示待验 |

无漏登事项需新增债务；F-5 的范围说明与 F-1/F-2 的文本修正属计划文件处置，非新债。

## 合并前必须处理项（T-06 前置）

1. 修正 §9 C02-4/C02-2 中无收据支撑的 journal 断言（F-1）：「`exit=Closed revision=3`」改为有据表述（或补收据）；专属宿主「末窗关闭 rc=0」改为引用 autostart 宿主收据或注明专属宿主未留该行收据。
2. 删除或降级 boot id 具体值（F-2），或补收据文件。
3. 「1 分 12 秒 / 422 个 crate」「AUTO_OS_ELF_SHA256 / NOTES_DATA_DIR 注入」「auto-man@664b9adc」三处（F-3）注明证据口径（观察值 / OS-106 先例 / 产物 sha+版本串锚点），并更正 auto-lang 仓称谓。
4. `--rollback` 失败叙述（F-4）降级为观察或补收据；§9 补一句缩放验证范围（F-5）；T-06 报告沿用 F-6 更正后的债务归属。

以上均为记录准确性处置，不要求重跑虚拟机；如实施方选择补收据而非改文本，须在 plan-artifacts 登记新收据后在本节回填。

## 结论

**有条件通过（conditional-pass）。** 八格（Counter/Notes × A2R/AV × 独立窗/RQ）主体交互、读数序列、修订号链（2/3/4→8、AV 2/4）、HostLost 收据、退出码、零残留、重启回读、缩放命中、时序与内存峰值均与本复审现场重读/重算的证据一致；V-01～V-04 与 AC-01～AC-03 的实质验证成立，AC-04 的「未解决必验缺口保持开放」要求由附件待验债务与首败 1～4 满足。不予直接 pass 的原因仅有一类：§9 复审记录中存在 4 组不可复算的具体断言（F-1～F-4），按本案「逐项有可复算的同版通过证据」的集中验收通过条件，须在 T-06（merge）前按上文修正或补证。T-05 复审成立后计划可进 T-06；本复审未修改任何产品代码、计划文件与证据，未连接虚拟机。

## 实施方处置（2026-12-22，T-06 前）

复审要求"修正或补证"的四组断言，处理如下；新收据均在 `D:/autostack/plan-artifacts/plan-107/auto-os/receipts/`，折叠摘要见计划 §9。

| 必须处理项 | 处置 | 新收据 |
|---|---|---|
| 1 · F-1 `exit=Closed` / 专属宿主末窗退出 | **补证**：持久日志 `journalctl --user` 留有 23:54:43 `ui-desktop[2951]: [autodesk-client] exit=Closed revision=3`（`os107-c02-a.service`），以及 `os107-c02-host.service` 两次「末窗关闭——daemon 退出」后单元结束（23:48:48、23:57:26）。单元退出码确未单独取，计划已改为该口径 | `retake-review-exits.txt` |
| 2 · F-2 boot id | **补证**：`journalctl --list-boots` 得 `2af959bdcca644a988d543f84a728ef4`（12-21 23:06:54 → 12-22 00:28:54）与 `1d106239b6304935914b9a08c5e7dbf6`（00:29:06 起）；另有更早一次启动 `8f5abce7…`（21:39–22:51），归属未核，已在计划注明 | `retake-review-boots.txt` |
| 3 · F-3 编译时长/注入/源称谓 | **改文本**：「1 分 12 秒、422 crate」降为无收据的现场所见，不作证据；ELF 摘要绑定与 `NOTES_DATA_DIR` 改注"沿用 OS-106 已核同 OUT 入口，本案未另取直据"；`auto` 源更正为 `auto-lang@664b9adc`，补 `xbuild-auto.log` 4 分 43 秒 | — |
| 4 · F-4 `--rollback` / F-5 缩放范围 / F-6 债务归属 | **改文本**：`--rollback` 一句与收据不符，已删；改为收据所示事实（00:21:54 切开发配置 rc=0；00:28:19 改回 `target.nix` 重建 19 秒到 Generation 3；T-04 后再切开发配置为 Generation 4）。缩放腿注明只覆盖 Counter RQ 两窗。`OS107-NOTES-AV-SAVED-LABEL` 更正为 AV RQ 窗（`avnrq-06`），计划 §9 增观察 ⑦ | — |

另更正一处记法：C02-3 序列写作 `0,1,2,1,0,1,0,−1,2`（原「0121010」漏末两位）。处置未重跑任何场景，产品代码无改动。条件已满足，复审结论按 **pass（处置后）** 生效。

**范围提醒（r5）。** 本复审的 pass 指证据与记录相符，不含 AC-02 附件读回（未验）与首败 3、4 的修复重验；这两项未满足前计划不得按「6/6」归档。

## 2026-12-22 · r6 独立复审（T-05 重审）

复审由未参与 r6 实施的独立 agent 上下文执行（verify, don't trust）。对象：计划 r6 §9「补完 T-03 剩余项」一节的全部断言、产品修复 `43486da`、债务台账 14 条 `OS107-*`、规范影响。手段：`D:/autostack/plan-artifacts/plan-107/` 下 receipts 50 份中全文开读 30 份（ff3 全部 15、ff4 全部 12、att 全部 6、av 6、restore-00..04/10..12、vm-build 关键 4）、screenshots 49 张中开读 8 张（att-03、attrq-03、avn-07-max、avnrq-01、ff3-03/04/14）、logs 审读（xbuild-06/14、xcc-calls、vm-build-00..23）、tools 源码审读（xcc.py、av-env.sh、att-verify.sh、notes-back-Cargo.toml）、专树 `git show 43486da` 逐行读 diff、`git diff 5503433..43486da` 复核改动面、两枚交叉构建二进制现场重算 sha256/字节数、worktree 主机实跑 `cargo test` 两轮。**未连接虚拟机（192.168.29.144）、未修改产品源、未提交、未动分支**；本复审唯一写入为本文件追加本节。

### 逐项核验（对照 §9 r6 各断言）

| 断言 | 证据（文件 → 关键读数） | verdict |
|---|---|---|
| 首败 3 = 测试误点；Save 自 (1032,180) 左移 (970,180)；r3 Retry 零写入 | `ff3-06` 把仅有的 3 条 `storage_error` 钉在 05:20:34.999–35.000（早于 05:20:44 恢复 755，`ff3-04`）；恢复后 05:20:48 点旧坐标（`ff3-05`）、05:22:42/48 再点（`ff3-07`×2）、05:23:58（`ff3-08`）后端日志零新增、库 sha 恒 `c6369a82…` 不变；截图 `ff3-03-dirty`（无横幅 Save≈(1032,180)）→ `ff3-04-save-ro`（横幅插入后 Save≈(970,180)，Pin note/Delete 下移，光标停在旧位）→ 坐标断言目视成立；`ff3-14-retry-on-button` 显示点真按钮后 Saved | pass |
| 变体 1（原样重试 05:27:13 写入）与变体 2（追加「w」05:27:40 写入，库 `783561ae…`） | 变体 1：`ff3-11`（05:26:58 RO storage_error → 05:27:01 恢复）+ `ff3-12`（mtime 05:27:13.463，sha `c0093bfc…`）✓；变体 2：`ff3-13`（05:27:37 RO）+ `ff3-14`（mtime 05:27:40.109，sha `783561ae…`，journal 05:27:35 storage_error）✓。**引用瑕疵**：计划把变体 2 标注为「（`ff3-12`、`ff3-08`）」——ff3-12 是变体 1 的写入收据、ff3-08 是误点期探针；变体 2 应引 `ff3-13`/`ff3-14` | pass（引注更正项） |
| 只读期间日志签名 `next_req_seq/begin ×2`、`write/schema ×1` | `ff3-03`、`ff3-06`、`ff3-11`、`ff3-14` 四处一致 | pass |
| 首败 4 修复机制（rq-only / verify_only 后 / 放行 / 5000 ms / 50→400 ms / env / 进程组 / NEXTEST_*） | `git show 43486da`（203 行纯增，仅 `linux_pkg.rs`）：`ensure_session_rqhost` 仅 `render_mode=="rq"` 且默认 wellknown；调用点在 verify_only 早退之后、`prepare_launch_command` 之前；`resolve_rqhost_launcher` 三级查找（`AUTO_OS_RQHOST_LAUNCHER` → 同级 `auto-ui-tool` → `resolve_auto_cli()`），解析失败 `let…else return Ok(())` 放行；`process_group(0)`（unix）、`NEXTEST_*` env 移除、`RQHOST_READY_BUDGET_MS=5_000`、`wait_ms` 50 起倍增 min 400；超时/拉起失败仅 `eprintln!` 放行——全部与计划句一一对应 | pass |
| 修复前复现 | `ff4-01`：`Error: "rqhost 采纳失败: Io(\"connect autodesk-rqhost: Connection refused (os error 111)\")"` | pass |
| 修复后：缺席拉起 60/50 ms；真实末窗 HostLost 后再拉起；在位不拉起；verify-only 不拉起 | `ff4-22`（`spawned … listening after 60ms`，A 窗开）；`ff4-23`（05:42:35 `exit=HostLost revision=1` 后 B 拉起 `listening after 50ms`；单元 C 在宿主服务中无 spawned 行）；`ff4-25`/`ff4-26`（Notes RQ 宿主在位，无 spawned）；`ff4-27`（Notes RQ 缺席，`listening after 50ms`）；verify-only 负控在 **`ff4-20`**（`verify_only_rc=0`、spawn 0）。**引用瑕疵**：计划写「`--verify-only` 不拉起（`ff4-21`～`ff4-27`）」——该范围不含 ff4-20（真正收据），且 ff4-21 实为一次失败迭代（见发现 R6-1） | pass（引注更正项） |
| 原生构建 4.9 秒、镜像构建零警告 | `logs/vm-build-23-launcher-rebuild.txt`：`Finished dev profile … in 4.89s`；`ff4-20` 中 `build-launcher.log:0`/`build-notes.log:0`（grep warning 计 0） | pass |
| 附件四格（201 / raw 200 / `8e7c1dab…` 三处一致 / revision 不变 / 停后监听 0 / 重放不重 / 409） | `att-01`：upload HTTP=201、`list`/`raw`（重启前后各一次）sha 均 `8e7c1dab6ea1…`、revision 11→11、`port_after_stop listeners=0`、`service_procs 0`、verdict HASH_EQUAL/REVISION_UNCHANGED、db_after `69984a6f…`；`att-04`：同 operation_id 同内容重放 201 且列表仍单行、异内容 409 `request_conflict`；`att-av-00`：AV 数据根 `~/.local/share/auto-notes/data`、同链全过、revision 1→1；端口 17819 见 `tools/att-verify.sh:7`；孤儿对象 18 B `63b17ae0…` 见 `restore-02-materials.txt:37` | pass |
| 四格 Quick card 可见附件行 | 截图逐一目验：`att-03`（A2R 独立，附件行 + Recent「中文」）、`attrq-03`（A2R RQ，同）、`avn-07-max`（AV 独立最大化，「附件-OS107-AV.txt /api/assets/v1/a-1/download」，Recent 空＝观察⑨）、`avnrq-01`（AV RQ，同） | pass |
| AV 入口复建：`auto` `6507c112…` 168,719,304 B、`auto-ui-tool` `56c814ba…`、xbuild-14 EXIT=0、三处绕过 | 本复审对 `xbuild/x86_64-unknown-linux-gnu/debug/` 两枚二进制**现场重算**：`auto` 168,719,304 B sha `6507c112087b…`、`auto-ui-tool` sha `56c814baffb2…`——与计划逐字相符；`xbuild-14.log` 末行 `EXIT=0`（auto，增量 7.60s）；绕过①：`xbuild-06.log` 有 `unrecognized file extension` + 2 处 STACK（原始失败），`xbuild-14.log` 0 处 STACK（包装器生效），`tools/xcc.py` 有 `/STACK:` 丢弃分支并注明 build.rs 宿主 cfg 根因；绕过②：`av-02` 收据打印内嵌主机路径 `D:\autostack\.wt\os-107\auto-web\crates\auto-web`，`tools/av-env.sh:10-11` 设 `AUTO_WEB_ROOT`/`AUTO_LANG_ROOT`；绕过③：`av-01` 收据 `devices.at not found` 失败在案 | pass |
| 安装机恢复（restore-10..12） | `restore-11`：重建回 `bcg1ijhz…`；`restore-12`：`rustc/cargo/zig/auto/cc=MISSING`、五哈希（01730ff6/ffa20fbc/bd26248d/a6e973e1/a16b7f24）+ `7b275a86` 不变、安装态库 `69984a6f…`（修订 11、正文逐字同 `att-01`、含 `assets/`、`assets-staging/`）、`/tmp` 的 `t.c`/`t.o`/`tmp*` 在列（未核未动口径属实）；`restore-10`：删除量 4.0G/362M/142M 在案；`restore-04`（前一阶段 05:49 关机）与 `att-01` 备份链证明 r3 基线 `c6369a82…`/修订 8 确不可恢复 | pass |
| auto-notes 零改动、sibling 提交 | `git -C .wt/os-107/auto-notes status --short` 空、HEAD=`380ee25`、`diff 380ee25 HEAD` 空；`auto-ui@9263a5d1f`、`auto-lang@aaafd66a`、`auto-web@41f490c`、`auto-down@48cd962`、`auto-todo@6333ada0`、`auto-man@f990b4c` 六个 detached sibling HEAD 与计划逐一相符 | pass |

### 测试实跑（本复审主机，专树 `D:/autostack/.wt/os-107/auto-os`，工作树 clean = `43486da`）

- `cargo test -p os-desktop --bin ui-desktop linux_pkg`：**8 passed; 0 failed**（38 filtered；含 4 项 `rqhost_ensure_tests` + 4 项 ace_host p099/p100）——与计划一致。
- `cargo test -p os-desktop --bin ui-desktop` 全量：首轮冷并行 **44 passed; 2 failed**（额外败项 `private_rqhost::tests::p054_private_owner_exit_without_drop_does_not_cascade`，spawn 型用例）；复跑与单跑均绿，第二轮全量 **45 passed; 1 failed**，唯一败项 `entry_migration::tests::v04_registry_discovery_excludes_kanban_even_with_sibling_repo`——与计划的「45 过 1 败」一致（p054 为本机冷并行一次偶发，不计入）。
- 既有失败归因：`git diff 5503433..43486da` 仅 `linux_pkg.rs`；`entry_migration.rs`/`private_rqhost.rs` 在两提交间 0 行差异——败项与本案改动无接触，「5503433 上同样失败、环境相关」的论证成立（败因 `013-todo must be registered` 与 app-registry 在专树布局下的 skip 输出相符）。

### 发现

1. **R6-1（中）· ff4-21 是未披露的中间迭代，且被引为修复验证证据**　`ff4-21`（05:41:16，debug 构建）显示解析不到 `auto-ui-tool` 时启动器以 `Error: Custom { kind: Other, error: "linux_pkg.rqhost: no auto-ui-tool found …" }` **退出 rc=1**——与计划「解析不到启动器只记日志并放行」相反。最终提交代码确为放行（let-else，本复审读码证实），且 ff4-22 起的行为全部与提交一致；即 05:40 首次原生构建是硬失败语义的**中间版**，05:41 重构（vm-build-23）后经 `~/os107/out/bin`（带同级 auto-ui-tool 包装）重验。后果：(a) 「解析不到启动器放行」这条路径在虚拟机上**无运行时收据**（out/bin 布局总能解析到同级工具，单测只覆盖 `ensure_rqhost_with` 不覆盖 let-else 臂）；(b) 计划把 ff4-21 包含在「`--verify-only` 不拉起（`ff4-21`～`ff4-27`）」引用内，审读者开读 ff4-21 会读到与叙述相反的硬失败。须在 §9 补一句迭代披露并把 verify-only 引用改指 ff4-20。
2. **R6-2（低-中）· 规范增量缺口（T-06 前置）**　修复改变了启动器公共行为：rq 菜单/CLI 入口在默认宿主缺席时自动拉回会话宿主（新增 `AUTO_OS_RQHOST_LAUNCHER` 环境变量、有界等待与放行语义）。`docs/specs/release/linux-app-launch.md` §2 现行文本是「接入**活跃** rqhost……不回退独立窗」，未载此行为；SD-01「本案验证既有合同，无新增公共行为」写于未授权改源时（r1），对 r6 的产品改动已不成立。frontmatter `supersedes_spec_components`/`new_spec_components`/`touched_goals` 全空，须在 T-06 填写并增补 §2（ rq 入口自动拉回、env 覆盖、放行不拦截、专属 wellknown 与 HostLost 语义不变）。§1 的「创建子进程前 spawns==0 拒绝」门不受影响（宿主拉起在核验之后、子进程之前；p099 变异负测 8 项仍全绿）。
3. **R6-3（低）· 变体 2 收据引注错位**　见上表：应引 `ff3-13`/`ff3-14`，现写 `ff3-12`、`ff3-08`（后者实为误点期探针、前者是变体 1）。数值本身两处收据俱全，属引注笔误。
4. **R6-4（低）· 现场段把两次开机并作一次叙述**　§9 r6 现场写「重开安装机（boot `9d01a751…`，登录 05:54）」，但 ff3/ff4/att 全部收据时戳为 05:16–05:49，且 `restore-00..04`（05:46–05:49）显示该阶段收尾并在 05:49 关机；AV 阶段（av-00 05:56 切开发配置、xbuild 05:53–06:04、att-av 06:24、restore-10..12 06:30）才属 05:54 的 boot（boot id 经 restore-12 的 `systemd-private-9d01a751…` 单元路径证实）。现场段应拆分两句，避免归档后读成单次会话。
5. **R6-5（低）· Windows 主机新增 2 项 dead_code 警告**　调用点 `#[cfg(target_os = "linux")]` 在 Windows 编译期剔除，而 `ensure_session_rqhost`/`resolve_rqhost_launcher` 本体未 cfg 门控，Windows `cargo test/build -p os-desktop` 新增 2 项 `never used` 警告（本复审实测；其余警告均为存量）。目标平台 Linux 的镜像构建 grep warning=0 不受影响。建议 `#[cfg_attr(not(target_os = "linux"), allow(dead_code))]` 或随下次改动处理，并在计划注明。
6. **R6-6（信息）· 两处数字无逐字收据**　(a) 「rustc 1.98」在全部 logs 中 grep 无命中（zig 0.15.1 见 xcc.py docstring）；(b) 「合并后端首次编译 2 分 12 秒」无逐字 `Finished` 行——av-03 下载止于 06:09:25、av-04 topology 行 06:11:53（≈2 分 28 秒），2 分 12 秒的起算点不在收据内。两处建议标注「现场所见/时间戳推算」，沿用 r4 对同类数字的降级口径。另：两枚交叉构建产物的 sha/字节数在任何收据文件中均不存在，本复审以现场重算证实（值全对）；且修复收据（05:41–05:44）早于提交时戳（05:50:48）约 9 分钟——行为逐一吻合使同源判定高度可信，属链路说明而非缺陷。
7. **R6-7（信息）· 独立后端部署性改动已由在案工具覆盖**　`tools/notes-back-Cargo.toml` 将生成后端 workspace 的相对路径改写为安装机绝对路径（与 `src/notes-back/Cargo.toml` 的 diff 仅路径行）——属验证工装部署，非产品改动，且 DEV-PROFILE-AV-TOOLCHAIN（open）的关闭条件已覆盖「干净开发配置一次跑通」的偿付，无需新债。误删 `D:\d\autostack\plan-artifacts\plan-019\ag-examples` 已在 §9 误删记录具名披露并向用户报告（产品债务台账不收纯证据损失，处置可接受）。

### 债务核对（14 条 OS107-* ↔ 证据）

| 条目 | 核对 |
|---|---|
| RQHOST-NOT-RESTARTED（open，已修复待镜像点选） | ✓ 修复收据齐（上表）；关闭条件明确要求**含 43486da 的镜像重建后的启动器点选**，「安装 OUT 未重建」边界在计划与台账双处如实写明 |
| RQ-SOCKET-RESIDUE（open） | ✓ ff4-24 sock/lock 残留在案 |
| NOTES-DEFAULT-LAYOUT（open） | ✓ 含 2026-12-22 AV 默认尺寸 Quick card 不显附件行的补充（avn 系列） |
| IME-COMPOSITION-FOLLOWS-FOCUS（open） | ✓ r3 证据未变 |
| NOTES-RETRY-AFTER-WRITE-FAILURE（closed，测试误点） | ✓ 关闭与 ff3-* 链一致；遗留 storage_error 观察如实保留 |
| COSMIC-SETTINGS-ABORT（open） | ✓ 未变 |
| DEV-PROFILE-AV-TOOLCHAIN（open） | ✓ r6 补充（f990b4c 交叉构建 + 三绕过）与 xbuild-06/14、av-01/02、av-env.sh 相符 |
| NOTES-AV-SAVED-LABEL（open） | ✓ 窗口归属为 r4 更正后的 RQ |
| NOTES-ATTACHMENT-UNVERIFIED（closed，四格各一例） | ✓ 四格读回证据齐；口径句明确「界面无入口由 NO-UI-ENTRY 持有，本条只表上传读回正确」——关闭得当 |
| ATTACHMENT-NO-UI-ENTRY（open） | ✓ 新条目在案（观察⑧） |
| ASSET-ORPHAN-ON-CONFLICT（open） | ✓ 新条目在案，63b17ae0/18 B 有收据（restore-02:37） |
| AUTO-MAN-STACK-FLAG-HOST-CFG（open） | ✓ 新条目在案，根因与绕过与 xbuild-06/14、xcc.py 相符 |
| UI-DESKTOP-PREEXISTING-FAILING-TEST（open） | ✓ 新条目在案，本复审实测同一败项 |
| （台账措辞残留）RQHOST-NOT-RESTARTED 复现句「『末窗关闭——daemon 退出』rc=0」 | 末窗关闭路径的单元退出码 r4 已改口「未单独取」，台账此句仍带 rc=0——建议随文本处置回改 |

### 合并前必须处置项（T-06 前置，均不需重跑虚拟机）

1. §9 ff4 段补一句中间迭代披露（05:40 debug 构建硬失败、05:41 改放行后重建重验），verify-only 负控引用由「ff4-21～ff4-27」改指 ff4-20（R6-1）。
2. 变体 2 引用更正为 ff3-13/ff3-14（R6-3）。
3. 现场段拆分两次开机（R6-4）；「rustc 1.98」「2 分 12 秒」补口径（R6-6）。
4. **规范增量**：增补 `docs/specs/release/linux-app-launch.md` §2 并填写 frontmatter `supersedes_spec_components`/`new_spec_components`/`touched_goals`，SD-01「无新增公共行为」改口（R6-2）。
5. 建议：Windows dead_code 警告以 `cfg_attr` 处理或注明；DEBTS RQHOST 条目 rc=0 口径回改（R6-5、债务表末行）。

### 结论

**结论：有条件通过（列出必须处置项）。** r6 的三组实质工作全部成立：首败 3 的「测试误点」判定有坐标级截图与零写入日志链支撑，撤回缺陷登记得当；首败 4 的修复与 `43486da` 逐机制吻合，虚拟机重验矩阵（缺席拉起/HostLost 后拉起/在位不拉起/verify-only 不拉起）收据齐全，主机单测 8 项与全量 45 过 1 败（既有、与改动无接触）经本复审实跑证实；附件四格以独立后端写入 + 窗口读回的替代路径完成，幂等/409/孤儿/端口清退负控在案，交叉构建产物哈希经现场重算逐字相符，安装机恢复到 `bcg1ijhz…` 与删除清单一致。不予直接 pass 的原因仅两类：§9 存在三处引注/叙述与收据不符或越出收据（R6-1/3/4，含一处未披露的中间迭代），以及规范影响元数据与规格文本未随公共行为变化增补（R6-2）。以上均为文本与元数据处置，T-06 前完成即可；本复审未修改产品代码、计划文件与证据，未连接虚拟机。
