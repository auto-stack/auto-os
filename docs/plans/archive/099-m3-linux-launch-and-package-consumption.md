---
plan_id: PLAN-099
status: archived
feature_name: M3 W2 B05 Linux 启动与应用包清单消费
author: [Codex]
created_at: 2026-12-16
updated_at: 2026-12-17
plan_revision: 1
current_step: 8
total_steps: 8
supersedes_spec_components: []
new_spec_components: [docs/specs/release/linux-app-launch.md, auto-man/docs/specs/cli/linux-av-window.md]
touched_goals: []
affects: [auto-os, auto-man]
---

# [PLAN-099] M3 W2 B05 · Linux 启动与应用包清单消费

## 0. 变更摘要

承接 [UI-249 B01](../../../../auto-ui/docs/specs/runtime/linux-entry-and-packaging-decision.md) 与 [OS-098 C01](098-m3-release-scope-freeze.md)。AutoOS 按冻结应用 ID 解析安装包，AutoMan 给 AV 开发入口提供明确的独立 RQ 选择。主计划在 auto-os，AutoMan 侧交接见 [Man-006 D03](../../../../auto-man/docs/plans/archived/006-install-cli-and-nix-provider.md)。用户仅授权详细设计与立项，正式执行另行确认。

## 1. 目标

在 Aunix x86-64 COSMIC/Wayland 的普通账户中，用平台样本 Counter 分别证明预编译包能离开开发目录启动、现有 AV 独立窗不变、AV 可显式交给独立 RQHost。坏包在启动子进程前被拒绝。W3 B07 负责同源四种组合，C02/C03 负责产品行为。桌面嵌载、切换直接 AC、安装事务、修改应用和 gitlink 均不在本计划。

## 2. 架构方案

- 安装态由 B03 交目标 ELF、资源、服务、应用包清单和预期摘要，OS 以发行端独立提供的身份核对，按选择的窗口模式启动。每次实测保留最终文件、参数、进程、宿主、事件及回收的对应关系。
- 开发态由 Man 解析 `auto run -r av`，默认独立窗。拟新增 Linux 显式 `auto run -r av --av-window rq`，传给 B02 的 AV 工具与 B04 的独立 RQ 客户端。不得转成 A2R、Vue、历史 VM 或现有 `-q` 路由。
- [OS-088](088-autonix-software-baseline.md) 交隔离安装机与只读软件目录。D03 负责用户范围 Nix 软件。系统软件目录、应用安装包与开发配置分别解析，不能从目录中存在同名软件推断已安装或具备写权限。

## 3. 技术栈

Rust、AutoMan Full/Core、AutoUI 受检会话、GNU x86-64 ELF、XDG、Wayland、独立 RQHost。Windows 交叉构建 Auto 工具和目标程序，专用 Linux 环境运行。保留 Windows 既有回归，不从 Windows 或 WSL 冒领目标结果。

## 4. 需求分析与背景调查

- 版本入口为 [Design 78 §8](../../../../auto-lang/docs/design/78-v06-aace-and-product-architecture.md#m3-wave2) 和 [W2 接口与交接](../../../../auto-lang/docs/design/strategy/v06-m3-wave2.md#platform)。核查基线为 OS `8a7cb8c`、Man `0ad7587`，实施前重核采用提交。主仓没有 `docs/specs/overview.md`，直接依据[应用范围](../../specs/release/m3-release-app-scope.md)、[启动合同](../../specs/shell/desktop-app-launch.md)和[两类 RQHost](../../specs/shell/rqhost-assembly-and-fidelity.md)。
- `host/desktop/src/ace_host.rs` 的 `CANDIDATE_ARTIFACTS`、`tool_path`、`stamp_candidate` 与窗口探针保留 Windows 假设。不能只删后缀，把 Windows 工具候选格式当成 Linux 包。Linux 独立窗不依赖启用桌面合成器。旧 `scripts/tests/verify_linux_counter.py` 是记录校验入口，不能替代实际启动。
- Man 的 `crates/auto/src/cli_spec.rs`、`main.rs`、`cmd_run.rs`、`tool_ui_ops.rs::run_checked_desktop` 控制参数、路由与工具委托。现有 `-r av/rs` 会拒绝 `-q`。B05 单写这些文件的窗口选项，若 D03 同时改 CLI 则先锁定修改次序。跨仓输入分别来自 [UI-250](../../../../auto-ui/docs/plans/archive/250-m3-linux-av-window.md)、[UI-251](../../../../auto-ui/docs/plans/archive/251-m3-a2r-linux-app-package.md)、[UI-252](../../../../auto-ui/docs/plans/archive/252-m3-unix-rqhost.md)。
- C01 已按 manifest 固定五款产品，Counter 单列。基线有并行应用检出与 gitlink 不一致的记录。本计划只读核对来源，不能重置或升级子模块。正式交付以约定提交构建，不能拿任意本机检出代替。

## 5. 详细设计

### 5.1 版本化包与启动

以 B03 生产的同一份真实样本和负例副本签收。拟用 `package-manifest.json`，`schema=auto.app/1`、`engine=a2r`、`app_id=counter`、`entry=bin/autonix-counter`、`arch=x86_64`、`abi=x86_64-unknown-linux-gnu.2.42`、`render_modes=["independent","rq"]`、`services=[]`。源码和 ELF 的 SHA-256 均为小写 64 位十六进制，分别绑定受检输入和最终执行文件。服务 ID 由发行端绑定实际提供者。系统包清单给出独立预期，不能由待验文件自己提供唯一依据。包装脚本与目标 ELF 分列，Nix 调整后的字节须由发行装配重新确认。

按应用 ID 解析唯一清单，核 ID、版本、来源、目标、入口归属、摘要、资源和必需服务，再用结构化参数启动。菜单和命令应经过同一核对。安装包原有 `--render-mode independent` 与 `--render-mode rq` 入口保留，明确区分启动器与被执行文件。双实例隔离，退出后可重开。Notes 的 `015-notes` 与数据目录 `notes` 单列，保留原覆盖和旧数据兼容。OS 负责消费与诊断，生成器、模块和前端由 UI-251 持有。

**菜单与命令共用入口。** 拟在 `host/desktop/src/main.rs` 初始化桌面之前分派 Linux 专用 `ui-desktop --launch-installed counter --render-mode independent` 或 `rq`。只加载安装清单，无需进入桌面会话。B03 交 payload 与菜单模板，B05 让最终菜单 Exec 和命令均经过同一校验、再启动清单指向的 `bin/autonix-counter`。确认路径不会递归启动宿主。若完整宿主在目标平台无法独立构建，T-01 先核定同一解析器的精简启动入口并与 UI 共同修订，不回退直接执行。独立包直跑只证明 B03，旧验收器中第一条命令直接等于 payload 的断言仍按旧样本执行。新安装试验另增入口记录，逐项验证菜单参数、启动器、最终 ELF、进程关系、实际模式、计数序列和清退，不放宽旧断言。

### 5.2 参数和目录

仅 Linux 显式选择 AV 时接收新窗口选项。其他引擎、缺值、未知值、冲突参数或 Windows 显式请求均在工具启动前拒绝。保留 `-r av/rs -q`、受检入口配不支持服务的既有拒绝。新增选项如与既有入口冲突，先与 B02/B04 同步设计修订。普通应用参数不能隐式改写引擎。Core 仍不引入 UI 源依赖。

安装目录只读，配置、数据、临时实例写入 C01 规定的 XDG 目录。独立 RQ 使用 B04 的 `$XDG_RUNTIME_DIR/autoos-rq/`。无显示、错误运行目录、宿主失联按原责任明确报错或退出，不切换窗口形态。已有宿主返回 AlreadyRunning 的成功语义保留，客户端须核实连到正确会话。AV 与安装包都记录实际收到事件的实例，分开记录后台服务与渲染者。

### 规范增量

| ID | 动作 | 目标 | 当前与目标 | 验收 |
|---|---|---|---|---|
| SD-01 | add | docs/specs/release/linux-app-launch.md | 从首发范围到只读应用包解析、来源核对、启动、失败与清退。保留 Windows 候选格式 | AC-01、03、04 |
| SD-02 | add | auto-man/docs/specs/cli/linux-av-window.md | 保留原拒绝和独立窗默认值，增加 Linux AV 显式 RQ 的公开参数和委托行为 | AC-02、04 |

实施后在各仓沉淀实际支持面，回填 W2，向 B07 交命令与实包身份。现阶段不修改当前规范。

## 6. 测试设计

均未执行。按专树目标分别准备构建，工具准备、发现、执行及清理分列。若测试目标或可执行名变化，先核对 Cargo 清单。新增用例由相应任务登记并要求实际执行非零项。

| ID | 命令、样本与观察 | 预期及反例 |
|---|---|---|
| V-01 | OS 根 `cargo test -p os-desktop --bin ui-desktop ace_host`，扩展对应单测并用 B03 的包副本逐项变异 | 有效包返回唯一目标。重复 ID、未知 schema、错摘要、错架构、缺资源/服务、越界入口均给出具体原因，子进程启动数为零 |
| V-02 | Man 根 `cargo test -p auto --test plan005_av_ui_cli`，`cargo check --locked --manifest-path core/Cargo.toml -p auto --no-default-features --features core`。为显式窗口与冲突组合加具名测试 | 正确请求只委托一次，核工具收到的模式和引擎。旧参数拒绝与默认独立窗不变。仅 Windows 条件的用例不计 Linux 执行 |
| V-03 | 通过 B03 的菜单与命令在 D01 普通账户从只读包启动 Counter，核两条 `--render-mode`、进程身份、计数和退出 | 无 Cargo、rustc、源码和构建缓存仍能交互。失效菜单拒绝、数据目录可写、包摘要不变。检查脚本只作结果复核 |
| V-04 | 在 Counter 工程用开发配置运行 `auto run -r av` 和拟新增的 `auto run -r av --av-window rq`，预先准备 B02 工具及 B04 宿主 | AV 事件修改对应实例。两实例不串扰。退出、断连和重启无遗留端点。坏显示或运行目录不回退，实测保留首败 |
| V-05 | 对照既有 Windows 候选、原 CLI 错误与新 Linux 候选，逐项核实际采用提交、环境、服务和用户数据 | 不改变旧入口或应用 pin。缺平台、工具、实包或安装机标未验，不能以模拟结果签收 |

## 7. 验收标准

- AC-01（work，V-01）包生产者与消费者对同一合法和损坏样本逐项一致，拒绝发生在执行前。
- AC-02（work，V-02、04）公开选择与内部委托一致，AV 业务和 RQ 绘制分别可证。
- AC-03（work，V-03）安装目标的菜单与命令命中同一候选，真实交互、重开与只读约束通过。
- AC-04（work，V-04、05）资源清退、失联行为及既有平台承诺通过，交接不扩大为 W3 产品结论。
- AC-05（review）独立追查启动路径、逐项检查失败证据、遗漏、兼容和两份规范增量。
- AC-06（merge）冻结输入复验，依赖先落主，回读两仓规范与提交、清理材料、交接 B07。

## 8. 执行步骤

执行确认后建立 `D:/autostack/.wt/os-099/{auto-os,auto-man}` 两仓专树，OS 分支 `plan-099-dev`，Man 分支 `codex/os-099-launch`。其他依赖优先同组或环境变量，不建链接。材料仅用 `D:/autostack/plan-artifacts/plan-099/auto-os/` 及其按仓区分的子目录，核归属后登记。主计划留 OS 主检出，任务按下列 ID 跟踪。

- [x] T-01 · work · 接 B01/C01。核来源和实际入口，与 B03 逐字段锁定同一份样本与负控，约定 B02/B04 参数和单写入者。V-01、AC-01。
- [x] T-02 · work · 接 T-01。在 OS `host/desktop/src/main.rs`、`host/desktop/src/ace_host.rs` 和需要的新同级模块实现 Linux 包核对和启动，保留 Windows 路径。V-01、AC-01。
- [x] T-03 · work · 接 T-01。Man 按 §4 参数、派发与工具委托路径补 Linux 显式 AV 窗口选项及 `plan005_av_ui_cli.rs`。V-02、AC-02。
- [x] T-04 · work · 接 T-02、B03 实包与 D01 安装机，先验独立窗，RQ 另接 B04 已启动的 `auto rqhost`。核菜单、服务、数据目录及目标机首次启动，按需补 OS 的目标采集测试。V-03、AC-03。
- [x] T-05 · work · 接 T-03、B02 与 B04 的真实客户端和已启动的 `auto rqhost`。验证 AV 真实事件、RQ 双实例、断连和回收。V-04、AC-02/04。
- [x] T-06 · work · 接 T-04、05。核 Windows 回归、安装件一致性及 W3 交接，起草 SD-01/02。V-05、AC-04。
- [x] T-07 · review · 接 T-06。独立重放关键正反例，核两仓写入范围、规范、警告与格式。AC-05。
- [x] T-08 · merge · 接 T-07 通过。冻结并集核验、按依赖顺序合入、落规范，归档并回读。清理登记材料及本计划专树，逐树先经 wt-guard 确认 clean。AC-06。

## 9. 复审记录

2026-12-16 · stage: new · PLAN-099 r1 · outcome: pass · next: work（确认执行后从 T-01 开始）。仅核对路径、合同及依赖。无编译、安装、系统操作或产品通过记录。

2026-12-16 · stage: work (checkpoint, T-01..T-03 + Windows V-01/V-02 + Linux ELF64 cross-builds) · 专树 `D:/autostack/.wt/os-099/`（`auto-os` `plan-099-dev@c8e355e`, `auto-man` `codex/os-099-launch@5f039ec`）。
- OS (`V-01`): `AUTO_OS_PLAN099_REQUIRE_B03=1 cargo test -p os-desktop --bin ui-desktop ace_host -- --nocapture` -> `7 passed; 0 failed`（保留既有 4 条 Windows `p064`/`p075` 回归 + 3 条 `p099_*` 测试，实测放行 B03 `out/counter` 双模式并以 `spawns == 0` 拒绝全部 10 个 B03 变异目录 + 重复 ID/缺服务/自递归负例）。
- Man (`V-02`): `cargo check --locked --manifest-path core/Cargo.toml -p auto --no-default-features --features core` 通过；`cargo test -p auto --bin auto cmd_run::tests` (`2 passed`)、`cargo test -p auto --bin auto tool_ui_ops` (`1 passed`)、`cargo test -p auto --test plan005_av_ui_cli p099_` (`3 passed`) 与既有无窗用例（`p005_run_help_lists_av_render`, `p005_av_refuses_flags_beyond_av_support_before_any_tool`, `p1324_rs_selects_checked_split_desktop_under_the_candidate_gate`）全部通过。
- Linux `x86_64-unknown-linux-gnu` release ELF64 交叉产物：`ui-desktop` (`42,652,192` B, `sha256=4a8e92ff519f9c720f0630a3df19ba8b299367ac71404d2368a4203952e59b4b`)、`auto` Core (`50,786,648` B, `sha256=2bec1005a5c2d8126a10e857199ff645bcd7446a84729e94f204e403389d08c9`)，存证于 `D:/autostack/plan-artifacts/plan-099/`。
- 2026-12-17 · stage: review & merge | outcome: pass | delivery_commit (OS): `2c69958a02a2acdbdf7f0d182e6ea6f504b7882e` | delivery_commit (Man): `9dfb24a18a65debf0f34395edc3983b29b3efa11` | sd01: [linux-app-launch.md](../../specs/release/linux-app-launch.md) (`ea58bdf8`) | sd02: [linux-av-window.md](../../../../auto-man/docs/specs/cli/linux-av-window.md) (`bc4cd92d`)
  - **Windows 冻结回归**：OS `ace_host` 7/7 (`0.09s`)、`linux_pkg` 3/3 (`0.05s`)；Man（设置 `AUTO_UI_TOOL_BIN`）`plan005_av_ui_cli` 16/16 (`19.27s`)、`cmd_run::tests` 2/2 (`0.00s`)、`tool_ui_ops` 1/1 (`0.00s`)。
  - **Aunix 26.05 实机闭环（`192.168.29.131` + `192.168.29.142` COSMIC/Wayland）**：
    - `.131` 离线委托（带 `</dev/null`）：`TEST 1/2` 缺 `auto-ui-tool` 具名拒绝（`RC1=1`, `RC2=1`）；`TEST 3/4` 拉起 `b02/auto-ui-tool` 收 `op=describe` / `op=run_ui` 并停在缺少 `ui980` 门禁（无 `op=input` 竞态）。
    - `.142` 全链路：`ui-desktop --launch-installed counter` 在 `--render-mode independent` 与 `--render-mode rq`（经 `auto-rqhost`）下均通过核验并点击推进 `Counter: 0 -> Counter: 1`（`elf_sha256=b1bd69c7...` 只读包零写入）；`auto-ace run -r av --av-window independent|rq` 装配 `ui980`（`rustc 1.98.0`）双模式均通过 `Counter: 0 -> Counter: 2 -> 重开 0` 与 EOF 干净退出。
  - **材料清理（merge 即全删）**：删除 `D:/autostack/plan-artifacts/plan-099/`（11 文件 / 157,962,653 字节），无未关闭持有；`wt-guard.ps1` 检查 clean 后移除 `.wt/os-099` 全部 6 个工作树与 `plan-099-dev` / `codex/os-099-launch`。

## 10. 待澄清事项

- B03 与 OS 在 T-01 确认安装入口与最终 ELF 的绑定及发行端独立摘要样本。缺真实输入时可做解析负例，不能签收实包。
- Man 和 UI 在 T-01 核新增参数在两端的兼容性。若需要改变既有拒绝语义，应先提交裁定。
- D01 交目标机，B02～B04 交实际工具和包。缺件只阻塞依赖它的验收，保留未验状态。
