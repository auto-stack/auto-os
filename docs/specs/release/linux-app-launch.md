# Linux 安装态应用包校验与启动规范（PLAN-099 / B05）

> **状态**：已合入并实机验证（2026-12-17，[PLAN-099](../../plans/archive/099-m3-linux-launch-and-package-consumption.md)）。
> **适用范围**：`x86_64-unknown-linux-gnu`（Aunix 26.05 + COSMIC / Wayland）；承接 [UI-249 B01](../../../../auto-ui/docs/specs/runtime/linux-entry-and-packaging-decision.md)、[UI-251 B03](../../../../auto-ui/docs/specs/runtime/linux-a2r-app-package.md) 与 [OS-098 C01](../release/m3-release-app-scope.md)，保留既有 Windows 候选格式与 `p064`/`p075` 合同。

## 1. 安装包解析与发行前校验（Pre-Spawn Gates）

- 核心实现：`host/desktop/src/linux_pkg.rs`、`host/desktop/src/ace_host.rs`、`host/desktop/src/main.rs`。
- 入口参数：`ui-desktop --launch-installed <app_id> --render-mode independent|rq [--packages-root <dir>] [--release-manifest <json>]`。
- 在创建任何子进程（`spawns == 0`）之前逐项核对：
  1. 发行清单（`<app>.release.json`）与包内 `package-manifest.json` 身份一致性（`app_id`、`source_sha256`、`elf_sha256`、`arch`、`abi`、`render_modes`、`services`）。
  2. 目标 ELF 二进制实际 `elf_sha256` 校验。
  3. 桌面 `.desktop` 菜单与命令行入口一致性、无重复 `app_id`、无自递归启动（拒绝指向 `ui-desktop` 自身）。
- 上述任意检查失败即具名拒绝，`spawns == 0`（已由 `p099_linux_pkg_matches_real_b03_counter_and_all_10_mutations` 对全部 10 个 B03 变异目录与重复 ID/缺服务/自递归负例实证）。

## 2. XDG 目录隔离与窗口模式消费

- 启动器从非空 `XDG_CONFIG_HOME`、`XDG_DATA_HOME` 派生子目录，缺省分别使用用户主目录的 `.config`、`.local/share`。子进程的 `AUTO_OS_APP_CONFIG_DIR` 与 `AUTO_OS_APP_DATA_DIR` 分别指向对应根下的 `autoos/<应用目录名>`。XDG 根本身保持不变。
- 软件包所在目录保持严格只读（Aunix 实测 `chmod -R a-w` 下包内 `autonix-counter` SHA-256 `b1bd69c77c1ea124f7785d6577ac2799aa2159f0e992c91a9a0b03607702583f` 全程零写入）。
- **窗口模式**：
  - `--render-mode independent`：目标应用直接创建本地 COSMIC/Wayland 独立窗口（实测点击推进 `Counter: 0 -> Counter: 1`）。
  - `--render-mode rq`：经 `$XDG_RUNTIME_DIR/autoos-rq/autodesk-rqhost.sock` 接入活跃 `auto-rqhost`（实测日志 `render_mode=rq target=.../autonix-counter elf_sha256=b1bd69c77c...`，点击推进 `Counter: 0 -> Counter: 1`；`rqhost` 断开时触发 EOF 干净退出，不回退独立窗）。
- **会话宿主自动拉回（[OS-107](../../plans/archive/107-m3-counter-installed-matrix.md) 首败 4）**：`--render-mode rq` 在发行前校验通过之后、创建应用子进程之前，启动器探测会话 wellknown 宿主管道（`$XDG_RUNTIME_DIR/autoos-rq/autodesk-rqhost.sock`）。宿主在位则直接放行；缺席时启动器拉起一次 `auto-ui-tool rqhost`（独立进程组，stdin/out/err 置空，移除 `NEXTEST_*` 环境），以 50 ms 起倍增、上限 400 ms 的退避等待管道就绪，预算 5000 ms。启动器解析顺序为 `AUTO_OS_RQHOST_LAUNCHER` → 当前可执行文件同级的 `auto-ui-tool` → `rqhost::resolve_auto_cli()`。解析不到启动器或超时只记日志并放行，由应用自身的宿主连接报错；`--verify-only` 与独立窗模式不触发。调用方以 `AUTO_RQHOST_WELLKNOWN` 指向专属宿主时不触发。宿主仍按末窗关闭退出，`HostLost` 与零残留语义不变。安装机实测：宿主缺席时 60/50 ms 后监听并出窗，宿主在位不拉起。

## 3. PLAN-099 原始验证记录

- `cargo test -p os-desktop --bin ui-desktop ace_host`：7/7 通过（含 `p064_*` x3、`p075_*`、`p099_*` x3）。
- `cargo test -p os-desktop --bin ui-desktop linux_pkg`：3/3 通过。
- 边界：`ui-desktop --help` 在 `PATH` 缺少 `auto` 时打印 `[desktop-health] ... auto_cli=missing` 诊断提示；桌面嵌载集成与四格产品总矩阵交后续 B07/C02。

## Aunix 包与菜单的身份核对

制包与启动共用 `auto_ui_runtime::linux_package`。包内桌面文件只有一个
`[Desktop Entry]`，`Type=Application`、应用 ID、`X-AutoOS-Engine=a2r`
与完整可执行文件名各出现一次且严格匹配。安装时另生成的菜单通过
`--launch-installed` 启动，不可替换包内入口。Aunix x86-64 要求独立发行记录声明
`digest-only-unsigned-m3-w2`，仍须比对摘要。该声明不表示已签名，
Spark ARM64 开发包继续使用独立的目标与发行状态。
包清单和发行记录从原始 JSON 按字段解码，重复的身份字段在启动前拒绝。单条、数组和 `apps` 容器遵循同一判据。

## M3.5 安装视图的接收与拒绝

[OS-100 交接与恢复](m35-desktop-adoption.md)覆盖 Aunix x86-64 的非图形准入。上文 PLAN-099 的 Counter 现场观察只属于当时的版本。新候选的真实菜单、动态库映射和数据交互由 OS-102 验证。

- `--packages-root` 与 `--release-manifest` 各自优先于 `AUTO_OS_PACKAGES_ROOT`、`AUTO_OS_RELEASE_MANIFEST`。没有显式值和非空环境值时才查默认根与系统发行记录。缺独立记录、重复身份、跨代或错应用、错误发行状态、路径越界、缺服务绑定、ELF 机型或摘要不符，均须在创建子进程前拒绝。不得用待验包的内容补写发行记录。
- 包内菜单声明应用自身。安装菜单的 Exec 必须指向同代 `ui-desktop` 并携带完整应用 ID、模式、包根和发行记录。安装时核 `--render-desktop-entry` 生成的字段和解析后的参数序列。渲染只生成菜单，仍须以独立输入核 `--verify-only` 的目标、模式和 ELF 摘要。该预检不创建应用窗口，不证明服务在线。
- 注册 ID `015-notes` 与包 ID `notes` 共用目录名 `notes`。启动合并后端时，若调用方没有设置 `NOTES_DATA_DIR` 或值为空，启动器为子进程设置派生的数据目录。非空覆盖保留，其他应用不注入这一变量。默认数据库为 `$XDG_DATA_HOME/autoos/notes/inbox.db`，覆盖时为 `$NOTES_DATA_DIR/inbox.db`。
