# Linux 应用清单与验证范围

[正式清单](../../reports/m35-linux-product-inventory.md) 按 S5b 建议的业务顺序分组。[生成器](../../../scripts/m35_linux_inventory.py) 和[专测](../../../scripts/tests/test_m35_linux_inventory.py) 只读登记及 Git 来源。S5a 交出待验证的应用、责任仓和验收动作，实际平台结果由相应责任案签收。

## 复算

用 Python 3.9 以上及 Git，在干净专树执行。OS_ROOT 指向实际组合检出，P 指向已登记的仓外新目录，TMPDIR 同置于该目录。源树需包含 [C01](m3-release-app-scope.md) 引用的历史提交。命令不拉仓、不修改 gitlink、不执行应用脚本。

```bash
export TMPDIR="$P"
python3 -B -m unittest discover -s scripts/tests -p test_m35_linux_inventory.py
tool=scripts/m35_linux_inventory.py
python3 -B "$tool" build --root "$OS_ROOT" --out "$P/one"
python3 -B "$tool" build --root "$OS_ROOT" --snapshot "$P/one/snapshot.json" --out "$P/two"
python3 -B "$tool" verify --root "$OS_ROOT" --input "$P/one"
python3 -B "$tool" diff --before "$P/one" --after "$P/two"
```

默认冻结 OS HEAD。复算正式报告时首条 build 加 `--revision 5b82222d965a369ebbf27f53a517cd2f1ded22dc`。要求当前 apps 树相符，登记、配置、历史资料和共享输入与原提交匹配。首次 Spark 观察时，组合只检出 Notes `78d2b4a77a`、Todo `6333ada055`，兄弟仓仅命中 AutoDown `48cd962fbd4ada8bdc9411ceaf1e5cdd125aace9`。OS 内置 Syslog 以子树 `9030a88dee` 标识。不同机器先比较逻辑登记，再对比实际来源。专树的空子模块、缺兄弟仓等差异按实保留。

每轮产生 `snapshot.json`（OS 提交、gitlink、输入与来源摘要）、`inventory.json`（完整数据）及 `m35-linux-product-inventory.md`（分组视图）。只发布正式 Markdown。verify 从 Git 和实际路径重新构造并逐字节比对三件，修改、缺件或来源漂移均非零退出。外部使用时另核批准提交及摘要。snapshot 只约束重建，不能替代源检出。diff 比较两份已分别校验的数据，给出入口新旧身份、差别字段、共享输入变化及重验范围，成功打印差异时仍返回 0。是否相同要核 `changed_entries`、`shared_changes`、发现项及 C01 差别。

Spark 结果另记[台账](../../reports/plan-105-spark-ledger.json)，每个入口、后端、窗口、采用提交和场景一行，格位须含清单登记的承诺场景。台账绑定清单的登记、pin 与场景，不绑定本机来源状态，可在另一台机器对照重建结果校验。

```bash
python3 -B -m unittest discover -s scripts/tests -p test_m35_spark_ledger.py
python3 -B scripts/m35_spark_ledger.py check --ledger docs/reports/plan-105-spark-ledger.json --inventory "$P/one/inventory.json"
python3 -B scripts/m35_spark_ledger.py render --ledger docs/reports/plan-105-spark-ledger.json --inventory "$P/one/inventory.json"
```

校验拒绝缺格、缺承诺场景、双计、外来主机、无证据的已验、零执行却声明交付的批次、未登记的克隆差额和含源码差额却声明交付的批次。它只拒绝不合规的台账，不证明结果；通过与否以所引证据为准。

## 两种计数

- 登记取 [apps.manifest](../../../apps.manifest)。每个稳定 id 保留一行，产品通过 `products` 引用入口。C01 的登记提交、§3 表格和现行 id 及路径交叉核对。C03～07 首发，C08～10 选配。C01 §3.3 重列的 jade-garden 依 C08 连同 jade-edit 归 AutoJade。按产品互斥计算，首发 5、选配候选 5、其余 18。原文的历史延后计数单独保留。缺检出、暂停、旧失败均不减少分母。单入口成功不能签整个多入口产品。
- 未经复核的增删、路径变化、重复 id、端口冲突、未知入口或缺任务分配会被拒绝。真实变更由 OS 负责人核对旧键、新键、来源、产品关系、C01 影响及验收范围，按 C01 §4 决定是否调整首发。登记变更和任务映射更新后用 diff 复核。来源更换、版本变化只重验相关入口。共享启动、包检查、ACE 宿主或 Cargo 锁变化保守列出全部消费者，其他跨仓工具与 ABI 变化由 W4 汇总后补充。
- 发现范围为顶层 gitlink、apps 直接项目和 app/auto 两种子入口、[开发仓清单](../../design/strategy/app-development-clones.md) 与历史导入。旧目录及导入版本仅作来源证据。OS-092 退役 auto-kanban，迁移由 013-todo 承接。AutoEdit 和 AutoShell 为未登记候选，分别交 auto-edit、auto-shell 及 OS 核实注册意向。样本 Counter、旧示例 Notes、辅助目录、发行版保留软件单列。

## 来源与动作

`entries[id]` 记录 repo、kind、launch、status、端口、daemon 端口、登记摘要、来源、责任仓、批次、依赖和下一步。只输出必要公开信息。旧导入记录中的凭据设置、机器路径与环境内容不复制。按路径组件定位最近的父 gitlink。区分 OS pin、组合 HEAD、独立 clone HEAD、实际工程子目录和内置树。容器直接目录优先，登记补充嵌套及外仓，兄弟开发副本不自动替代登记。项目入口按 app.at、src/front/app.at 顺序探测。独立仓核 Git 根和 auto-stack 同名 origin，拒绝链接及未批准的外部路径。

已核入口仅证明 pac.at、入口文件与声明的 Git 来源相符。错 pin、来源冲突、未核仓根、源码差异、缺工程和未检出须先由责任仓核对。构建依赖、provider 和设备由 S5b 逐项实测。Terminal 核同源共享库与 PTY，设置和 Explorer 须验证依赖服务；首发 AV 开发、A2R 安装、独立窗和 RQ 分开取证。先核 UI-277 模板与 OS-100 实包匹配性。其余应用逐项确认承诺模式，缺可执行文件、服务、输入或实机时保留阻塞原因。

## 平台证据

每个入口保留 `spark_native`（Spark X11）、`aunix_ssh`（x64 非图形）、`windows_native`（Windows）、`aunix_wayland`（x64 COSMIC）四列。另列 `spark_weston` 和 `arm_guest` 实验环境。每条含主机、架构、协议、接收方、来源版本、动作、分阶段状态、实际进程、证据摘要及重验条件。S5a 阶段无本期平台签收，进程和摘要为 null，状态未验。OS-095 的旧 A2R 首帧与 UI-276 X4 Notes 的限定范围记录在历史字段，不转成已验。

后续责任案按构建、启动、交互、安装、恢复分开记录已验、未验、阻塞、失败或经批准不适用及其依据，带同版来源、进程、实际动作、结果和重验条件。当前工具禁止在输出副本手填通过。W3a 接 Windows；W3b 接 x64 命令行和真实窗口。SSH 可达、跨编译、ARM64 来宾和嵌套 Weston 均不证明 x64 桌面行为。发行候选 H3 与 H4 的实际采用分开。

### `arm_guest` 实验证据补充（PLAN-111 / S5b-K，2026-12-23）

[PLAN-111](../../plans/archive/111-m35-aunix-arm64-first-apps.md) 交付了五款首发在 Aunix/ARM64 KVM/QEMU COSMIC Wayland 来宾的 20 格实验回执 [`docs/reports/plan-111-s5bk-matrix.json`](../../reports/plan-111-s5bk-matrix.json)（经 `scripts/reconcile_s5bk.py --expected-tools --bundle-manifest` 校验：`pass=10`、`excluded=10`、`fail/blocked/unverified=0`）：

- **A2R 目标包 10 格**：五款（`015-notes`、`027-file-manager`、`auto-term`、`028-launcher`、`os-config`）× `a2r-independent`/`a2r-rq` 均在真实 Aunix/ARM64 COSMIC Wayland 完成目标编译装载、`os111-session`（`rc=0`、无 `DISPLAY`、ELF SHA-256 与清单一致）、退出及恢复/重开验证（另附无包装目标 `Counter` 双新写层 `0→1→2→0` 探针与坏件/缺侧车/断线重连反控）。
- **AV 开发轨 10 格**：依 B01（`linux-entry-and-packaging-decision.md` §2/§3.2/§4，`av` 为 Spark 开发宿主轨且 `av -q` 为 CLI 拒绝项）及来宾无 `rustc`/`cargo`（`NO_RUSTC`）标为 `excluded`，不计入通过。
- **范围注记与边界**：`015-notes` 来宾中文新增保存→重开文本输入（Spark OS-110 覆盖）、`027-file-manager` 来宾双击 `xdg-open` 与复制冲突（Explorer-018 覆盖）、`os-config` 内嵌 AutoTerm PTY（独立 `auto-term` 已验 PTY）及 `b3-05.png` 窄 RQ 窗换行观察均见 [plan-111.md](../../reports/plan-111.md) 并随 S5b-K 交 `PLAN-1420` 核验。本实验证据不替代 x86-64 发行验收，不宣称正式 ARM64 发行。
