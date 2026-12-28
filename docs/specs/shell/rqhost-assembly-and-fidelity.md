# RQHost 装配与保真（PLAN-063）

本页是 AutoOS 桌面域 **RQ 双 Host 装配/窗口策略/验收边界** 的 canonical 规范：
OS 侧产品装配面（host/desktop + scripts/desktop + 隔离战役基座）、两 Host 管道
语义、attach 预算井盖、与 RQ 路线的验收分工。来源：PLAN-063（r4）实施与实测、
PLAN-074/075 修复交付。未在本页写明的行为不视为已实现。

## 1. 装配面与两 Host 管道（已验）

Windows Iced 的 ACE 子进程路径见第 4 节和 [LD-11](desktop-app-launch.md)。下表的历史 attach 客户端和 standalone daemon 适用各自的入口。

| Host | 管道 | 客户端语义 | 装配物 |
|---|---|---|---|
| desktop-RQ（虚拟窗嵌载） | session broker：常量 `autodesk-broker`（env `AUTOOS_BROKER_PIPE` 独占井盖） | `--render-mode=desktop --desktop-endpoint=<broker> --autodesk-incubate --app386=<注册表id> --autodesk-broker=<broker>`；宿主 attach 按**注册表 id** 经 `app_resolver` 自装载（客户端不带组件语义） | ui-desktop 注册表/健康门/私 rqhost（`autodesk-rqhost-desktop-<pid>`，OS 专有，DirectChildOnly） |
| standalone-RQ（宿主原生窗） | 私 rqhost daemon pipe（OS 发布为 `AUTO_DESKTOP_ENDPOINT`） | rq/remote 采纳臂（UI063 合同 §1） | 同上 daemon |

- 注册表发现 = 容器臂（apps_dir 扫描）∪ manifest 臂 ∪ 默认 extra-roots 链
  （storage + `../auto-os-config/auto` + `../auto-os/apps` + 真 apps.manifest
  条目）——**井盖只隔离 broker 管道，不隔离注册表发现**（多桌面并存时注册表
  并集，命名冲突由 id 唯一性约束）。
- attach 预算经 `AUTO_BROKER_ATTACH_BUDGET_MS` 可配置（缺席/非法/0 = 5000 原值；
  PLAN-075）；观测行 `[ui-desktop] broker attach budget <n>ms` 仅非默认值打。
  暖轻产品实测 attach ≈1s（N=1/N=8 扫描）。

## 2. 验收边界与具名缺口（不视为通过）

- 产品嵌入扫描（隔离基座）：历史 6/8 落地（calc/clock/charts/reader/monitor/
  photos；timer 品连续流、静态品低帧、泵预算切片无饥饿）。**todo/video 覆盖
  缺口已由 UI077 关闭（2026-11-10）**：Todo 走 queue/Auto 放行（list-none），
  真实 attach 实证 adopt+frame compose；Video 产品公开形态=remote（queue 臂
  保持覆盖门拒绝=契约，防静默错绘）——详见
  [产品投影覆盖](windows-rq-product-coverage.md) 与 [最终验收](windows-rq-final-acceptance.md)。
- **PLAN-068 追加（2026-11-11）**：041-auto-edit（Demo）desktop-RQ attach 实证
  ——探针 manifest 9+041=10 registry 条目，`[VM-PARKED] Init park HttpRequest
  1.5-1.8s → resumed`（后端就绪链），`[plan060] adopt surface 480x320`，
  40s 连续 frame compose 358 帧（VM×desktop-RQ 六格形态成立）。Todo 真实
  API 后端（Rust split over HTTP 17815）Init park 832-871ms → resumed，
  AddTodo/ToggleTodo 经 back-proxy HTTP 持久到 SQLite（cold 重开读回一致）。
- M-02 亚秒粒度已实证（`[P725-FRAME]` ms 单调时钟，AUTO_FRAME_BENCH=1，
  OS066 T-02/05）。代理终点=present/draw_end（呈现真相）。
  **R-06 探针耗尽（2026-11-11，历史）**：ETW present-photon（WPT
  GPUView-Present profile 10.0.26100）需提权（Access denied 0x80070005，
  sudo 禁用）；nvidia-smi NVML 不可用；无光学采集设备。**修约后结论
  （PLAN-068 §0 用户裁定）**：物理上屏以 logman 用户态 ETW DWM-Core 呈现
  节奏交付（Task9/10 present 2404 事件、1199 帧 14-18ms=60Hz vsync）；
  高刷适用面按当前环境 60Hz 承诺；光子终点光学采集不作必需项——R-06 物理
  上屏/高刷子门按修约关闭（GPU 独占计时 NVML 环境不可得仍如实具名）。
- 测量口径：1s 日志上限分辨率已被 ms 级帧时间戳管道取代（scripts/
  rq-final-acceptance/observe.ps1 + metrics.py，OS066 交付）。

## 3. 重建身份

产品 gitlink = 父仓记录组合（OS054 交付 pin）；UI 谱系 = master（074/075 交付后）；
工具链 cargo/rustc 1.98.0。运行身份绑定（哈希+PID）随各战役收据（PLAN-063 §9）。

## 4. Windows ACE 单窗口合成（PLAN-075）

### Linux 共享桌面与窗口归属（PLAN-117 SD-01）

Linux X11 使用 `bash scripts/desktop.sh iced --shared-windows`，也可设置 `AUTO_DESKTOP_SHARED_WINDOWS=1`。保留 Linux 原生窗缺省。显式冲突须拒绝。共享入口在服务与编译 Shell 孵化前按同一候选清单核对实际宿主和工具摘要，失败退出。主机与子进程只共享一个可见桌面输出。独立启动路径和 AACE 不在本次验收内。

- 窗口身份为本次会话内单调分配、不复用的槽位及该应用的代次。工作区归属是窗口属性。移动不重建进程、编辑器或 RQ 表面。关闭中及已退役实例不再接受激活，旧槽位不能转指重开实例。
- 前景候选必须在当前区，未最小化、未关闭，且未临时露桌。显示层、遮挡、键鼠命中、拖放、输入法与焦点使用同一集合。宿主失焦或最上层面板持有输入时，应用焦点为空。隐藏仍归还帧额度，恢复重放最新帧。
- 切换时取消原捕获和组合输入。面板外点只收一层并消费对应释放。区内 MRU 按前后层序，栏按启动顺序跨区稳定。操作语义见 [P041](showdesk-ux-polish.md)，Linux 样本与限制见[执行报告](../../reports/plan-117.md)。
- 宿主按物理键记录按下所属的区和会话槽。重复和释放不能转投。焦点转移、面板接管、关窗和失焦撤销归属，返回旧窗也不能恢复该次按压。仅配对的按键通道发送释放，字符不补独立抬键。快捷键按物理键结束，先松修饰键不影响下一次按下。
- 在 Linux X11 共享窗上，回焦不能依赖首个事件的重复标志。对失焦前未结束的按压，在当前窗口连接上核对实际键位。仍按住的键只能丢弃重复与释放，已在窗外松开的键可重新按下。过期的查询不得清除新按压。验收以驱动记录的单次按放区间为界，同时检查真实应用结果。
- 桌面右键从按下起拦截，背景面按帧报告弹层绘制起点。只将弹层置于应用上方，背景图标保留原层次。Esc 或外点关闭后恢复原有可见焦点。外点不参与下一次双击。
- 任务栏命中和窗口限位取当前已合成的栏底板逻辑矩形。更新前仍按可见帧，弹层不得扩大底板。上层菜单优先，栏内左右键按下和配套释放不得落到应用或桌面背景，边外按实际层次处理。
- Linux 共享桌面只有成功配置的输出才能取帧。零尺寸等待调整。初建时遇到 InvalidSurface 允许释放后在同窗重建一次，持续失败或非可恢复错误应记录原因，收回子进程并以非零状态退出。

### 设备、画面和更新

1. 单输出桌面由 `ui-desktop` 持有一套 wgpu 设备、队列、呈现面和 Renderer。每个 ACE 子进程拥有独立的槽位、代际和 RQ 逻辑表面。Shell 的背景、窗口及 Dock 在同一桌面内呈现。诊断按 PID 分列主窗口与不显示在任务栏的 Winit 工具窗。
2. 只扣除上层不透明面板内部。抗锯齿边缘留出一个逻辑像素，偏移阴影、透明层及依赖底图的效果继续采样所需背景。完整遮挡和最小化时仍处理协议、计时、位图确认与业务变更。不可见内容单独更新不触发重放或桌面呈现。移动、恢复、关闭及解遮挡使用最新帧。
3. 局部可见区域分为互不重叠的矩形。多重采样临时目标按设备像素复用 1024 × 1024 分块，保持输出分辨率和采样数。按可见区域挑选相交块，在片元阶段和合成阶段应用同一物理裁剪。部分覆盖的块仍有顶点、采样和裁剪成本。外部场景与异步图片可独立刷新。

### 关闭与资源

位图引用帧在相应上传之后发送，额度耗尽时等 ACK 归还。关闭或断连时失效原槽位，回收其位图键、重放缓存及不再使用的上传记录。Renderer 清理后跟踪 GPU 队列完成，空闲时以非阻塞轮询推进。共用字形和可复用图集可留存，应用专属资源不得因进程退出而失去回收路径。进程级 GPU 计数不能单独证明对象销毁。

### 切换采样、动效降级与回收（PLAN-120 SD-02）

- **单调测点与样本审计**：启用 `AUTO_OS_RQ_METRICS=1` 时，宿主在切窗、切区与布局提交路径输出 `[ux-motion]`（含 `tid`、`duration_ms`、`reduced_motion`、`t_input_ms`、`t_compose_ms`）与 `[rq-frame]`/`[rq-replay]`/`[rq-release]`，同版支持 `AUTO_OS_RQ_NO_CULL=1` 关闭裁剪对照；采样校验器（`validate_switch_samples`）须检出时间戳倒序与漏序号。
- **时延与动效门限（AC-04）**：正常模式切窗 90～120 ms（实配 `105 ms`）、切区 180～240 ms（实配 `210 ms`）；减少动态立即提交焦点且淡变 ≤ 80 ms（实配 `60 ms`）。热态输入到首次可见 P95 ≤ 50 ms、驻留窗可输入 P95 ≤ 120 ms，60 Hz（16.7 ms）下超两周期比例 < 1%（缺 120 Hz 高刷实体设备时该格诚实标为待验）。
- **可中断性与降级阶梯**：动画仅消费已提交场景，绝不作为收键前置；过期动画结束回调（`transition_id != active_id`）恒丢弃、不得恢复旧焦点。失帧按 `Full → NoBlurParallax → ShortFade → InstantNoPreview` 逐级降级；三指手势冻结 30% 宽阈值与 `650 px/s` 甩动阈值，边界 0.28 阻尼，反向立即从当前进度接手。

### Windows 测量

启用 `AUTO_OS_RQ_METRICS=1` 记录槽位、重放面积、提交、关窗及完成事件。该诊断下 `AUTO_OS_RQ_NO_CULL=1` 为同源整窗对照，`AUTO_OS_RQ_FULL_MSAA=1` 为全尺寸临时目标对照。配合 `--ace-probe-reopen` 可设 `AUTO_OS_RQ_PROBE_CYCLES` 在同一桌面重复关闭与重开，范围 1～32。窗口数按可见顶层窗与实际进程身份核实。

固定应用集、分辨率、缩放和后端，分别记录 1、4、8 个应用的空前端缓存与复用缓存数据。启动计至全员首个有效帧后的首次 present，输入计至对应内容提交。工作集、进程私有字节、GPU 专用与共享计数分列。宿主 200～300 MiB 是参考量级，具体硬件回归数据随交付记录。
