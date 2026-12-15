# 联合 M3（Aunix 第一代发行）首发应用范围与能力边界（C01 / PLAN-098）

> **状态**：已冻结范围（2026-12-16，[PLAN-098](../../plans/archive/098-m3-release-scope-freeze.md)）。
> **技术前提**：打包与窗口形态严格对齐 B01 决策规范 [linux-entry-and-packaging-decision.md](../../../../auto-ui/docs/specs/runtime/linux-entry-and-packaging-decision.md)（`auto-ui/PLAN-249`）。
> **发行基础软件前提**：对齐 D01（[PLAN-088](../../plans/088-autonix-software-baseline.md)）COSMIC 留用系统软件清单。

---

## 1. 冻结的 M3 分母与总账

1. **输入账面**：`auto-os/apps.manifest`（`84604e5f625b94b49e5b18ba9653579f2dae6070`）实测共 **29** 条 JSON 对象（注：相比 2026-10-29 盘点新增 `auto-get` 1 条，由 28 条增至 29 条；`jade-garden` 与 `jade-edit` 同属 **AutoJade**，去重后为 **28** 个独立产品）。
2. **平台样本（单列，不计入发行应用数）**：**1 个** — `Counter`（`auto-ui/examples/ui/002-counter` 与 `ace-node-counter`），仅用于 B01/B07/C02 平台四格链路验证。
3. **M3 首发必做发行应用（冻结分母 = 5 个）**：
   - **Wave 3 首款业务应用（1 个）**：`015-notes`（`apps/auto-notes`）。
   - **Wave 4 系统应用（4 个）**：`027-file-manager`（`apps/auto-explorer`）、`auto-term`（`apps/auto-term/app`）、`028-launcher`（`apps/auto-launcher`）、`os-config`（`apps/auto-os-config/auto`）。
4. **M3 选配候选（C08～C10，不计入必做分母，须单独裁定后方可阻塞 D06）**：
   - `C08`：`jade-edit`（`../jade-edit`）— AutoJade 文档/工程编辑器（`auto-edit` 家族）。
   - `C09`：`018-book-reader`（`apps/auto-reader`）— TXT/Markdown/EPUB 图书阅读器。
   - `C10`：媒体或系统工具三选一代表风险项 — `020-music-player`（`apps/auto-music`）、`029-photo-gallery`（`apps/auto-photos`）或 `025-sys-monitor`（`apps/auto-monitor`）。
5. **留用 COSMIC / 发行版系统软件（由 D01 `PLAN-088` 交付，不列入 Auto 应用改写）**：
   - `COSMIC Files`、`COSMIC Edit`、`COSMIC Reader`、`COSMIC Player`、`COSMIC Screenshot`、`COSMIC Terminal`、`Firefox`、`Loupe`（图片补位）、`File Roller`（图形解压补位）、`Fcitx5 + fcitx5-chinese-addons`（中文拼音输入法）及 CLI 基础工具。
6. **M3 之外延后（19 个产品 / 20 manifest 条目，不阻塞 M3 签收）**：见 §3 全量表。

---

## 2. 子模块健康门只读实测记录（2026-12-16）

执行 `pwsh -File D:/autostack/auto-os/scripts/check-app-submodules.ps1`（只读，未修改任何子模块或 pin）：

- 退出码：**`1`**（非零原因：16 个子模块当前工作树检出指针与 `auto-os` `HEAD` gitlink 不一致，均为既有并行开发/历史检出状态）。
- `manifest_repo_entries=28 missing_pac_at=0`（注：脚本按 `kind == "repo"` 计 28 项；`039-syslog` 为 `kind == "local"`，合计 29 条目；`pac.at` 全部存在）。
- 16 个 `MISMATCH` 条目：`apps/auto-blog`、`apps/auto-calendar`、`apps/auto-charts`、`apps/auto-chat`、`apps/auto-database`、`apps/auto-explorer`、`apps/auto-get`、`apps/auto-launcher`、`apps/auto-monitor`、`apps/auto-music`、`apps/auto-notes`、`apps/auto-paint`、`apps/auto-photos`、`apps/auto-reader`、`apps/auto-scape`、`apps/auto-weather`。
- **只读纪律**：本计划不修改、不重置、不推进任何子模块 pin；各应用进入 Wave 3/4 时必须在对应计划中显式锁定所采用的提交 SHA 并于 `auto-os` 组合验真。

---

## 3. 全量清单（平台样本 + 29 Manifest 条目 + COSMIC 留用）

### 3.1 平台样本与 M3 首发必做（1 + 5）

| 序号 / 代号 | `app_id` & 仓库路径 | `auto-os` HEAD pin | 基础能力与 `pac.at` 现状 | 窗口形态与 B01 打包（对齐 PLAN-249） | 后端与平台服务依赖 | 数据兼容与 XDG 持久化 | 核心验收动作 | 失败与恢复预期 | 责任仓 |
|---|---|---|---|---|---|---|---|---|---|
| 样本 · **C02** | `counter` (`auto-ui/examples/ui/002-counter`, `ace-node-counter`) | `cc5a0775` (`auto-ui`) | 已有完整计数与主题/明暗切换；`pac.at`: `render: "vue"`, `window: "fit"`, `dep themes` | AV 开发：`auto run -r av`（独立窗）；A2R 安装态：整包 ELF64（`--render-mode independent` 与 `--render-mode rq`） | 无后端；Wayland `wayland-1`、`dlopen` 图形库、`auto rqhost`（RQ 格） | 无状态（只读包目录；日志写入运行输出目录） | 键盘激活（ArrowUp/Down/Home）与点击增减/重置、窗口缩放、独立窗 vs RQ 格、双实例隔离、关闭与重开 | 关窗进程退出；RQ 宿主退出触发 `exit-on-EOF`，重启宿主后不收旧实例事件 | `auto-os` + `auto-ui` |
| **W3 · C03** | `015-notes` (`apps/auto-notes`) | `78d2b4a77a9a604708bd6cd4eeda03ebf69538b2` | `NOTES-001` & `004` 已归档；Windows ACE 3/3 + Vue 13/13（PLAN-185）。`pac.at`: `render: "vue"`, `api: "rust"`, `daemon: "015-notes"`, `npm_deps: @autodown/engine`, `dep workitemsfp`（`../auto-todo/src/front/components`） | **显式契约**：默认 `render: "vue"` 不直接代表 Linux 发布路径；M3 开发跑 `auto run -r av`，发布走 B01 **预编译多单元受检 A2R 整包 ELF64**（独立窗 + 独立 RQHost），禁用运行期 `rustc` 与 Vue 默认假装 | 合并 `auto-web` Rust 后端（`merged` 零 TCP）+ 可选/受控 `workitemsfp` 边界（若未启用 `013-todo` daemon 须显式降级或明确声明不阻塞 Notes 主读写）；Wayland + Fcitx5 中文 IME + 剪贴板 | **严禁向只读包目录写入**；Windows `%APPDATA%/auto-notes/data` 在 Linux 映射到 `$XDG_DATA_HOME/autoos/notes/`（保持 `NOTES_DATA_DIR` 覆盖与 phase-1 旧数据迁移可读） | 中文输入法预编辑/提交/取消、新建/编辑/显式保存、搜索、多实例或重启回读、焦点切换 | 写盘失败（只读目录/权限不足）保留原编辑稿并报明确错误，不推进 revision；恢复权限后重试可保存且重启可回读；关闭后文件句柄与 RQ 段全释放 | `auto-notes` + `auto-os` + `auto-ui` |
| **W4 · C04** | `027-file-manager` (`apps/auto-explorer`) | `47d26b49ebda806f83a6e63fabba76e8dec1f275` | `PLAN-001..006` 已实施；A 类基础实现。`pac.at`: `render: "vue"`, `api: "vm"`, `back_process: "managed"`, `daemon: "auto-get"` | AV 开发（`auto run -r av`）+ 预编译整包 ELF64（`independent` + `rq`）；需移除 `api: "vm"` / `managed` 对旧 Windows 路径或受管 VM 代理的未移植假设，按受检 ACE 后端/文件接口落地 | POSIX 文件系统（大小写敏感、权限位、symlink 本身 vs 目标语义、回收站/删除）、原生文件对话框（B06）、「打开方式」（XDG Desktop/MIME）；`auto-get` 凭据若未入选 M3 首发须受控提示不可用而非静默失败 | 收藏夹与界面状态存 `$XDG_CONFIG_HOME/autoos/explorer/`；不依赖 Windows 盘符路径 | 中文路径创建、复制、移动、重命名、删除、冲突处理（覆盖/跳过/保留两者/取消）、搜索、预览与系统打开 | 权限拒绝或写入失败不损坏原文件；大目录取消即时停止且已完成项保留明确状态 | `auto-explorer` + `auto-os` |
| **W4 · C05** | `auto-term` (`apps/auto-term/app`) | `a6a554bbc18b632db2fcdad2ff30608bd1303d34` | A 类基础实现，当前仅 Windows ConPTY 验收。`pac.at`: `render: "vm"`, `api: "rust"`, `desktop_api: "av"`, `rust_sidecar: term.rs + libloading + autoterm-config` | AV 开发（`auto run -r av`）+ 预编译整包 ELF64（`independent` + `rq`）+ **配套原生共享库 `libautoterm_core.so`**（随包部署于只读库目录，取代 `autoterm_core.dll` / `autoterm-ctrlc.exe`） | Linux `openpty` (`portable-pty` Unix 腿，B08 共用 PTY 服务契约)、系统 shell（`bash`）与 `ash`、Fcitx5 中文/emoji 输入、剪切板、SIGWINCH/resize | 终端配置读 `$XDG_CONFIG_HOME/autoos/autoterm/`；不依赖 Windows ConPTY | 从指定目录启动、交互输入输出、中文显示与输入、resize/滚屏、选中复制、Ctrl+C 与非零退出码可见、正常/异常退出 | 无效 shell 或 PTY 失败报明确诊断；关闭窗口后回收子进程、PTY fd 与 session，无孤儿 shell | `auto-term` + `auto-ui` |
| **W4 · C06** | `028-launcher` (`apps/auto-launcher`) | `7d20c1e88695e70d51382507754e8831cdc14dcf` | `LAUNCHER-001` A 类实现。`pac.at`: `render: "vue"`, `desktop_exe: "rust-workspace/target/debug/launcher.exe"` | AV 开发（`auto run -r av`）+ 预编译整包 ELF64（`independent` + `rq`）；消除 `launcher.exe` Windows 后缀与旧 mock 注册表假设（对齐 B05） | 读取 D04/Aunix 真实已安装 `.desktop` / `package-manifest.json`（B05 启动器接口）、焦点激活与单实例调度 | 历史记录/最近使用存 `$XDG_STATE_HOME/autoos/launcher/` | 应用搜索、键盘导航、回车启动 Explorer/Notes/AutoTerm 等应用、聚焦已有窗口、软件安装/卸载后列表刷新 | 启动失效入口或损坏 `.desktop` 给出明确错误反馈，不产生重复进程或错误实例 | `auto-launcher` + `auto-os` |
| **W4 · C07** | `os-config` (`apps/auto-os-config/auto`) | `1afc7198ae9dde4185414144d76501faadc2e8a8` | A 类统一配置中心（Plan 006/010/011）。`pac.at`: `render: "vue"`, `back: { project: "../auto-os-config-back" }`, `daemon: "autoos"` | AV 开发（`auto run -r av`）+ 预编译整包 ELF64（`independent` + `rq`）；配置后端合并或按 B05 显式服务挂载 | 读写 `~/.config/autoos/*.at`；通过 B08 共享 PTY/系统接口对接真实 Linux 网络/音频/电源/输入法系统组件（仅限已承诺项） | 统一使用 `$XDG_CONFIG_HOME/autoos/*.at`（`~/.config/autoos/`）；写入先校验再落盘 | 普通用户查看配置、修改已承诺设置、保存、退出重开后读回一致 | 非法配置输入、权限不足或写入中断保留原有效配置文件，不写坏现有配置 | `auto-os-config` + `auto-os` |

### 3.2 M3 选配候选（C08～C10，须在 W5 前按入选状态决定是否阻塞 D06）

| 选配代号 | `app_id` & 仓库路径 | `auto-os` HEAD pin | 现状与能力边界 | 建议 M3 定位 | 责任仓 |
|---|---|---|---|---|---|
| **C08** | `jade-edit` (`../jade-edit`) + `jade-garden` (`../auto-down/jade-garden/front/ace`, 去重为 AutoJade) | 外仓（`apps.manifest` 2 条入口去重为 1 个产品） | A 类文档编辑能力；`jade-edit` `pac.at` 为 `render: ["vm","vue"]`，`jade-garden` 依赖 port `17301` daemon | **选配 C08**：若不入选则由 D01 的 `COSMIC Edit` + `Neovim` 承接基础文本编辑；入选须验大工程中文编辑、保存恢复与只读包兼容 | `jade-edit` / `auto-down` |
| **C09** | `018-book-reader` (`apps/auto-reader`) | `970d04edc2a0a5d2a693f5365220899ef5e5b00d` | `READER-001` 已于 2026-10-29 归档（`001-real-library.md`），TXT/Markdown 导入与位置恢复已通过；`012-pdf` 进行中；`pac.at` 依赖 `daemon: "015-notes"` 与 `notesfp` | **选配 C09**：若不入选则由 `COSMIC Reader` 承接基础阅读；入选须验 TXT/Markdown 或明确单一格式导入、搜索、翻页、位置恢复与损坏文件恢复 | `auto-reader` |
| **C10** | `020-music-player` (`apps/auto-music`) / `029-photo-gallery` (`apps/auto-photos`) / `025-sys-monitor` (`apps/auto-monitor`) | `auto-music` `34a1666c` / `auto-photos` `c1523856` / `auto-monitor` `8472ea24` | 均为 A 类基础实现；`auto-music` 含 `media_root`、`auto-photos` 含 `photo_root`、`auto-monitor` 调 `sysinfo` | **选配 C10**（三选一代表平台风险，如媒体播放设备或系统监视）：未入选前由 `COSMIC Player` + `Loupe` 承接基础音视频/看图 | 对应 app 仓 + `auto-ui`（B09） |

### 3.3 M3 之外延后清单（其余 19 个 Manifest 产品 / 条目）

以下全部保留在 `apps.manifest`，不计入 M3 必做交付数（另由 D01 `PLAN-088` 的 COSMIC 留用软件承接系统基础日用）：

| 序号 | `app_id` | 仓库路径 | `auto-os` HEAD pin | 基础能力分类 | M3 处置及理由 |
|---:|---|---|---|---|---|
| 1 | `auto-musk` | `../auto-musk/front/ace` | 外仓 | A | 延后（独立 AI Agent 旗舰产品线，非 Aunix OS 首代安装发行必做） |
| 2 | `jade-garden` | `../auto-down/jade-garden/front/ace` | 外仓 | A（与 `jade-edit` 去重） | 延后（随 AutoJade / C08 统筹） |
| 3 | `auto-scape` | `apps/auto-scape` | `c53af8dcb4` | 原生浏览器（`target/debug/auto-scape.exe`） | 延后（M3 浏览器由 D01 `Firefox` 承接） |
| 4 | `037-klondike` | `apps/auto-solitaire` | `55ee475ee9` | A（休闲） | 延后（非首代发行必做） |
| 5 | `036-tetris` | `apps/auto-tetris` | `7d6f83758d` | A（休闲） | 延后（非首代发行必做） |
| 6 | `038-minesweeper` | `apps/auto-minesweeper` | `d73328bc76` | A（休闲） | 延后（非首代发行必做） |
| 7 | `039-syslog` | `apps/auto-syslog` | `tree 9030a88d` (`local`) | A（桌面宿主依赖） | 延后（强绑定桌面宿主 `__syslog_*` 注入，待桌面嵌载准入后另验） |
| 8 | `011-calculator` | `apps/auto-calc` | `685888623f` | A（小工具） | 延后（可作为字体/缩放辅助样本，不计入发行必做门） |
| 9 | `012-clock` | `apps/auto-clock` | `bb8684d01c` | A（小工具） | 延后（闹钟仅前台 Tick，不计入发行必做门） |
| 10 | `013-todo` | `apps/auto-todo` | `6333ada055` | B（缺持久化） | 延后（需先关闭持久化基础门；Notes 内嵌 `workitemsfp` 在 M3 需显式解耦或降级提示） |
| 11 | `014-weather` | `apps/auto-weather` | `bdbc070de6` | A（联网应用） | 延后（非首代系统必做） |
| 12 | `016-calendar` | `apps/auto-calendar` | `511558437a` | B（缺事件持久化） | 延后 |
| 13 | `017-chat` | `apps/auto-chat` | `7849a0a041` | B（演示/身份未定） | 延后 |
| 14 | `023-realworld` | `apps/auto-blog` | `de362710e5` | B（草稿正确性待闭） | 延后 |
| 15 | `030-video-player` | `apps/auto-video` | `d42318bb27` | A（Vue 闭环，原生解码待验） | 延后（由 `COSMIC Player` 承接基础播放；B09 另探媒体能力） |
| 16 | `031-paint` | `apps/auto-paint` | `f1dc3513fb` | B（缺图片导出） | 延后 |
| 17 | `026-database` | `apps/auto-database` | `45e33c0423` | B（演示/无真 SQLite 事务） | 延后 |
| 18 | `024-charts` | `apps/auto-charts` | `008d8d5fb9` | B（演示/无用户导入导出） | 延后 |
| 19 | `auto-get` | `apps/auto-get` | `d601ef964c` | 原 `api: "vm"` `managed` 下载中心 | 延后（M3 `File Roller` + `Firefox` 承接常规下载解压；Explorer 内置下载挂接受控隔离） |

---

## 4. 对账与范围变更规则

1. **分母变更规则**：任何新增、移除或将 `C08～C10` 正式提升为必做项，必须同步修改本规范、Wave 3/4/5 对应计划与发行仓 `D04`/`D06` 包清单。
2. **只读打包与开发态双轨红线**：M3 应用验收必须同时登记 AV 开发态与 A2R 安装态记录，禁止用开发目录启动或 `render: "vue"` 页面替代受检 A2R 预编译整包 ELF64。
