# Spark 上的 Linux 应用清单

OS-101 · M3.5 S5a · AutoOS `5b82222d965a369ebbf27f53a517cd2f1ded22dc`

登记 **29 个入口、28 个产品、5 款首发**。[C01](../specs/release/m3-release-app-scope.md) 冻结 29 个入口、28 个产品、5 款首发。两个 Jade 入口都保留，按 AutoJade 一个产品计。C08～C10 是选配，C10 三选一。顺序为 S5b 的验证建议。

本机来源统计为已核入口 4、未检出 25。已核入口仅指 pac 与源入口匹配其 Git 版本。未检出行先补源，版本不符先交责任仓核对。详见[重建和验收规则](../specs/release/m35-linux-product-inventory.md)。

四列依次记录 Spark ARM64 X11、Aunix x64 非图形、Windows 原生和 Aunix x64 Wayland。待验覆盖构建、启动、交互（仅图形）、安装和恢复。嵌套 Weston 与 ARM64 来宾另外记录，均待验。UI-278 和 OS-102 分别接收两端验证。

## 首发

| 登记入口 | 责任仓与源码根 | OS pin 或来源 | 声明与端口 | C01 | Spark | x64 CLI | Windows | x64 GUI |
|---|---|---|---|---|---|---|---|---|
| `015-notes` | auto-notes · `apps/auto-notes` | `78d2b4a77a` 已核入口 | ace · 17818、17819 | C03 | 未验 | 未验 | 未验 | 未验 |
| `027-file-manager` | auto-explorer · `apps/auto-explorer` | `47d26b49eb` 未检出 | ace · 17840、17841 | C04 | 未验 | 未验 | 未验 | 未验 |
| `auto-term` | auto-term · `apps/auto-term/app` | `a6a554bbc1` 未检出 | ace · 17400、17401 | C05 | 未验 | 未验 | 未验 | 未验 |
| `028-launcher` | auto-launcher · `apps/auto-launcher` | `7d20c1e886` 未检出 | ace · 17842 | C06 | 未验 | 未验 | 未验 | 未验 |
| `os-config` | auto-os-config · `apps/auto-os-config/auto` | `1afc7198ae` 未检出 | ace · 17700、17701 | C07 | 未验 | 未验 | 未验 | 未验 |

- **015-notes**　Notes 服务、Todo 降级、IME、XDG 数据。中文编辑保存，拒写保稿，再保存并重启回读。
- **027-file-manager**　POSIX 权限、B06、auto-get 降级。中文路径复制、打开、冲突及权限拒绝后核原件。
- **auto-term**　B08 PTY、libautoterm_core.so、shell。输入、缩放、Ctrl+C、非零退出并核进程回收。
- **028-launcher**　B05 安装登记、真实 shell 与焦点。搜索启动、回车聚焦、坏入口拒绝且无重复进程。
- **os-config**　autoos 配置服务、隔离 XDG 目录。修改保存、重开回读、坏输入拒绝并恢复原配置。

## 编辑阅读

| 登记入口 | 责任仓与源码根 | OS pin 或来源 | 声明与端口 | C01 | Spark | x64 CLI | Windows | x64 GUI |
|---|---|---|---|---|---|---|---|---|
| `jade-edit` | jade-edit · `../jade-edit` | 未检出 | ace · 4181 | C08 | 未验 | 未验 | 未验 | 未验 |
| `jade-garden` | auto-down · `../auto-down/jade-garden/front/ace` | `48cd962fbd` 已核入口 | ace · 17300、17301 | C08 | 未验 | 未验 | 未验 | 未验 |
| `018-book-reader` | auto-reader · `apps/auto-reader` | `970d04edc2` 未检出 | ace · 17824、17825 | C09 | 未验 | 未验 | 未验 | 未验 |
| `013-todo` | auto-todo · `apps/auto-todo` | `6333ada055` 已核入口 | ace · 17814、17815 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `016-calendar` | auto-calendar · `apps/auto-calendar` | `511558437a` 未检出 | ace · 17820、17821 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `023-realworld` | auto-blog · `apps/auto-blog` | `de362710e5` 未检出 | ace · 17826、17827 | 延后 | 未验 | 未验 | 未验 | 未验 |

- **jade-edit**　工程目录、字体与 IME。打开大工程、输入保存和只读恢复。
- **jade-garden**　Garden 服务、网络。读取文档，断网重连后核内容。
- **018-book-reader**　Notes 服务、字体、文本解析。导入文本、搜索、翻页、重开读回及坏文件拒绝。
- **013-todo**　工作项服务、持久化。新增、切换完成、服务重启后回读。
- **016-calendar**　日历存储、工作项服务。新增事件、切换月份、重开核事件。
- **023-realworld**　草稿、网络。编辑草稿并模拟提交失败后恢复。

## 媒体

| 登记入口 | 责任仓与源码根 | OS pin 或来源 | 声明与端口 | C01 | Spark | x64 CLI | Windows | x64 GUI |
|---|---|---|---|---|---|---|---|---|
| `020-music-player` | auto-music · `apps/auto-music` | `34a1666cca` 未检出 | ace · 17830、17831 | C10 | 未验 | 未验 | 未验 | 未验 |
| `029-photo-gallery` | auto-photos · `apps/auto-photos` | `c15238564f` 未检出 | ace · 17832、17833 | C10 | 未验 | 未验 | 未验 | 未验 |
| `030-video-player` | auto-video · `apps/auto-video` | `d42318bb27` 未检出 | ace · 17828、17829 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `031-paint` | auto-paint · `apps/auto-paint` | `f1dc3513fb` 未检出 | ace · 17834、17835 | 延后 | 未验 | 未验 | 未验 | 未验 |

- **020-music-player**　音频输出、授权样本、媒体目录。核播放控制与设备失联恢复。
- **029-photo-gallery**　照片目录、解码与 GPU。打开、缩放、坏图跳过与重开。
- **030-video-player**　B09 解码、GPU 与音频输出。核首帧、定位、坏流恢复和关窗释放。
- **031-paint**　指针、画布与图片编码。绘制、导出、只读失败保留画布。

## 工具

| 登记入口 | 责任仓与源码根 | OS pin 或来源 | 声明与端口 | C01 | Spark | x64 CLI | Windows | x64 GUI |
|---|---|---|---|---|---|---|---|---|
| `025-sys-monitor` | auto-monitor · `apps/auto-monitor` | `8472ea24a3` 未检出 | ace · 17836、17837 | C10 | 未验 | 未验 | 未验 | 未验 |
| `011-calculator` | auto-calc · `apps/auto-calc` | `685888623f` 未检出 | ace · 17810 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `012-clock` | auto-clock · `apps/auto-clock` | `bb8684d01c` 未检出 | ace · 17812 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `014-weather` | auto-weather · `apps/auto-weather` | `bdbc070de6` 未检出 | ace · 17816 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `024-charts` | auto-charts · `apps/auto-charts` | `008d8d5fb9` 未检出 | ace · 17850、17851 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `026-database` | auto-database · `apps/auto-database` | `45e33c0423` 未检出 | ace · 17838、17839 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `039-syslog` | auto-os · `apps/auto-syslog` | `9030a88dee` 已核入口 | ace · 17800 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `auto-get` | auto-get · `apps/auto-get` | `d601ef964c` 未检出 | ace · 17852、17853、17854 | 延后 | 未验 | 未验 | 未验 | 未验 |

- **025-sys-monitor**　sysinfo 与权限。核两轮采样、拒绝态及关闭后停止采样。
- **011-calculator**　键盘、字体与缩放。键入算式并核结果及除零恢复。
- **012-clock**　时区与前台计时。切换时钟、倒计时到期、重开复位。
- **014-weather**　网络与天气接口。查询、断网提示、恢复重试。
- **024-charts**　数据输入、字体与图形。切换图表、核数据点、空数据恢复。
- **026-database**　数据库后端与隔离数据。核真实读写、事务回滚和重开。
- **039-syslog**　桌面宿主日志注入。新日志可见，关窗停止采样，再开回读。
- **auto-get**　下载服务、网络与目标目录。下载、取消、断点恢复和写入拒绝。

## 其他

| 登记入口 | 责任仓与源码根 | OS pin 或来源 | 声明与端口 | C01 | Spark | x64 CLI | Windows | x64 GUI |
|---|---|---|---|---|---|---|---|---|
| `017-chat` | auto-chat · `apps/auto-chat` | `7849a0a041` 未检出 | ace · 17822、17823 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `036-tetris` | auto-tetris · `apps/auto-tetris` | `7d6f83758d` 未检出 | ace · 17844、17845 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `037-klondike` | auto-solitaire · `apps/auto-solitaire` | `55ee475ee9` 未检出 | ace · 17846、17847 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `038-minesweeper` | auto-minesweeper · `apps/auto-minesweeper` | `d73328bc76` 未检出 | ace · 17848 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `auto-musk` | auto-musk · `../auto-musk/front/ace` | 未检出 | ace · 17200、17201 | 延后 | 未验 | 未验 | 未验 | 未验 |
| `auto-scape` | auto-scape · `apps/auto-scape` | `c53af8dcb4` 未检出 | native · 无 | 延后 | 未验 | 未验 | 未验 | 未验 |

- **017-chat**　会话身份、消息服务。收发、离线提示、重连去重。
- **036-tetris**　键盘与定时器。控制、暂停恢复和重新开局。
- **037-klondike**　指针与拖放。移牌、非法移动拒绝与新局。
- **038-minesweeper**　指针与定时器。翻格、标记、结束重开。
- **auto-musk**　Musk 服务与隔离账号。会话读写、服务失联和恢复。
- **auto-scape**　原生浏览器、GPU 与网络。本地页导航、坏地址恢复和子进程回收。

## 历史证据与范围

- [OS-095](plan-095-a2r-audit.md) 旧 Windows A2R 冷启动共 28 项，6 项见首帧，22 项未见首帧。[OS-096](plan-096-delivery.md) 后续有安装与业务补验。[Lang-1324](../../../auto-lang/docs/reports/plan-1324-delivery.md) 的 Windows v12 已复核 29 个登记入口的启动和退出，版本、动作与本期分别记账。
- [UI-276](../../../auto-ui/docs/plans/archive/276-m35-spark-notes-a2r-package-and-os-launch.md) · auto-ui@89b8491e93b688b7c28d21c3434a90499ca89ed0 · UI-276 X4，`78d2b4a77a`，Aunix x86_64 Wayland。ui-desktop 启动 Notes，独立窗存活 3.5s，RQ 首帧及失联 7ms 退出。业务保存、安装恢复与 H4 仍待验。C01 记录的 Windows 用例按原版本保留。
- 首发核 AV 开发、A2R 安装和独立窗/RQ。其余逐项确认后端与窗口，auto-scape 单验原生进程。变更应用版本、服务、工具链、ABI 或安装候选时重验受影响入口。
- 平台样本 auto-ui/examples/ui/002-counter、ace-node-counter。旧示例 auto-ui/examples/ui/015-notes 单列。C01 §1 第 5 项 · OS-088 保留 COSMIC 等系统软件。
- 仅历史导入可见的仓为 auto-kanban。auto-kanban 已由 OS-092 退役，013-todo 承接。
- [开发仓清单](../design/strategy/app-development-clones.md) 另列 auto-edit、auto-shell。AutoEdit 与 Jade Edit 分开，由产品仓和 OS 负责人确认 Linux 入口与是否登记。应用目录与 gitlink 另发现的未登记候选为零。

## 可复算输入

对应 C01 原登记 `84604e5f625b94b49e5b18ba9653579f2dae6070`。本次输入摘要按 Git 原始字节计算。

- `.gitmodules`　`5e8e1cb6ee754fb3dd56af07d3d8be5b3167d688dfcef19d85f7f7482e9a9a1a`
- `Cargo.lock`　`ddd550a63681294704b8e9d7b469d6d389dc3afcd5c117a44105484ac73c7be6`
- `apps.manifest`　`9c4e0f8eb7805bc6c5863edca6b7ca0c786a873a06db06ef4b1c597ee07b8be8`
- `docs/design/strategy/app-development-clones.md`　`a24984e98ea1e477f5fff865b3c490dff471b6fbe262ccd20204ffa4ccbdbf8e`
- `docs/reports/plan-095-a2r-audit.md`　`956ebd309850f545c050bacb97649ca305405dd302de910d3b3663cd466ed388`
- `docs/reports/v0.6-app-import.json`　`3aa08f0d164650a57b069d79103b8590ba63b4ca548f5b44625ad27782c27ac8`
- `docs/specs/release/m3-release-app-scope.md`　`d724133a4c97392eda27b3adac83b50ea629d2ea8dd38b7c8a7dfd93483f41ac`
- `host/desktop/src/ace_host.rs`　`e7e0973f558c1ca3a548459e8e9b292213439feb60f58b865207df607b3cfe01`
- `host/desktop/src/linux_pkg.rs`　`291be9d1eddd350f8e1099141d6d98a166597f010e7f9154b75552f3f11161a4`
- `host/desktop/src/main.rs`　`28dba16ad079093835abf684d59eedcae91c092347254dd24f772cf512da1d7d`
