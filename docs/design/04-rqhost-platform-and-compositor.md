# RQHost：独立窗口、虚拟桌面与未来Linux合成器

2026-11-11 当前交接r4：OS068已按用户明确修约归档，1003生产C已交；[989 r7](../../../auto-lang/docs/plans/archive/989-split-refactor-joint-delivery-and-tag-readiness.md)接正式来源及B-01～08边界，保≤60Hz/DWM与已批机制/协议面、Video后端移交不冒已实现。P2 Web成员独立导出及C-05有限包对/恢复定义仍阻T-02；上游归档不代全渠道验收，不将两个M2/Linux倒灌Windows前置。下面旧日期规划的严格未交指标按修约来源精确接续，不改上游canonical/归档、不给未测能力PASS；本轮仅文档同步。

2026-11-10 target-state r3：OS066已有限交付但AC-02仍partial，不能代表Windows完整RQ收口。[OS068 r1](../plans/archive/068-windows-rq-remaining-fixes-and-full-acceptance.md)认领其R-01..07：7Demo源红、041编辑器/解析、chat后端、N8三未adopt、全产品六格/真实任务及release/物理/GPU/高刷原门。全部required真实关闭并独立终审才交完整结果，没有“可测面完成、其余具名后继”的结题例外。

语言[1003](../../../auto-lang/docs/plans/archive/1003-generated-debug-policy-c-production.md)独立交生产C；OS068可先盘点/修复，T-06最终候选重建及正式六格/性能须等C正式交付。沿现有UI/iced/wgpu共用replay/资源/输入，不新造渲染器、不把Linux/ACE/AGE实施倒灌当前Windows门；989只核正式组合/有效证据和新耦合。下面旧日期状态为历史，canonical current-state仍以066有限结论为准。本轮只规划，不修改其现状或运行机器。

2026-11-08规划更新：OS063 r4按[子路线v4](../../../auto-ui/docs/design/autoui/renderqueue-refactoring-roadmap.md)消费UI063通用运行与UI073连续媒体/精确绘制/资源反例。可先清单准备，完整T-04/05验收等073正式交付，重建同版Host/App/工具后测真实P/M及产品分母；062 r5归档不等生产制品已部署或完整RQ全过。Linux准入/compositor与ACE/AGE现行独立边界保持。

2026-11-05，target-state r2；源码与合同核查后的设计，不是已实施声明。完整producer/协议/保真规则由[AutoUI设计](../../../auto-ui/docs/design/autoui/renderqueue-complete-fidelity.md)拥有；[子路线](../../../auto-ui/docs/design/autoui/renderqueue-refactoring-roadmap.md)属于AutoUI重构，OS负责Host装配及系统窗口策略。

## 1. 当前事实

OS `host/desktop/src/main.rs`为桌面入口，渲染/会话主要在UI `session.rs`、`iced/renderer/shell_state.rs`及`desktop_protocol`。独立RQHost已由UI `rqhost.rs::run_daemon`用iced daemon持多窗口；虚拟桌面已有adopt/broker消费链。共享wire和部分消费设施不等于全部输入、尺寸、裁剪、资源和退出策略已相同。

UI060在途修复证明“能收到输入/合成帧”与“真实用户任务成功”有差额（native API stub）；不借其WIP建新生产基线。OS054双轨产品验收仍执行，OS055主题已正式交付。OS062草案明确Linux+COSMIC/Wayland普通客户端窗口、两Rust应用及Nix安装，不负责替换COSMIC。

## 2. 分层与owner

| 层 | owner | 规则 |
|---|---|---|
| App执行/组件 | UI adapter、语言执行器；未来ACE/AGE | 业务/布局/命中在App，不让Host运行App闭包 |
| RQ协议与ReplayCore | auto-ui | 后端中立wire、能力协商、资源与帧事务；当前iced/wgpu准确重放 |
| 独立Host平台adapter | auto-ui，Man仅发现/启动/打包编排 | 原生窗口与系统输入、DPI、IME、clipboard；无虚拟桌面策略 |
| 虚拟桌面装配 | auto-os；UI现有通用会话能力继续单源 | placement/z-order/capture/focus/遮挡/关闭；内容渲染不另写 |
| Linux compositor平台/会话 | auto-os主责，通用RQ适配归UI；发行归distro | 系统seat/output/surface、标准Wayland客户端与RQ表面共同合成 |

不为本路线重新搬仓或细拆crate；必要隔离先在模块/接口层完成。保持语言基础无UI/OS反依赖，Man Core不承担renderer，已有公开路径兼容由具体Plan验证。

## 3. 当前双Host合同

- App公开入口显式选择direct/rq/desktop；同一App/工具/资源版本可重建，desktop端点缺失拒绝而不孵化另一个独立窗。rq共享实例发现需防并发孵化和末窗退出与pending采纳竞态。
- 两个Host使用同一重放核心与资源注册规则，区别只是目标表面。桌面位置、缩放和裁剪不改变App内部坐标语义；输入做相反变换，焦点/capture绑定surface generation。
- resize/DPI、最小化/遮挡、frame scheduling、主题、窗口光标/IME和clipboard结果均有显式owner；关闭App只释放该owner。Host异常返回HostLost，不静默变direct，App/model持久化按产品合同恢复。
- 保OS055主题策略真实载体，接受OS054正式八应用pin。产品来自`apps.manifest`全部active ID，包括外部/嵌套和OS-local项；不是只数gitlink。Demo测试与实际产品用户任务分开。
- [OS063](../plans/archive/063-rq-dual-host-assembly-and-parity.md)负责真实装配验收和启动闭包；UI保真、输入/执行缺口按UI061–063，Linux真IPC按OS062，互不替代。

## 4. Linux compositor不是第三种窗口flag

标准Wayland客户端自己产buffer并提交给compositor；Auto RQ客户端提交命令，由Host绘制。未来Host需两种入口：

```text
Auto VM/Rust/ACE + UI/AGE → RQ协议 → 资源/命令校验 → RQ Replay → surface
标准Wayland客户端        → Wayland server → buffer import/commit → surface
                                                ↓
                          统一场景/窗口策略/seat/output → 合成 → KMS输出
```

这符合[Wayland官方架构](https://wayland.freedesktop.org/architecture.html)中的客户端buffer合同；RQ是额外受控渲染入口，不是替换Wayland协议。普通Linux RQHost在COSMIC里是Wayland client，自有compositor则是server并拥有系统呈现职责。

候选使用Smithay等既有基础设施；其[backend说明](https://smithay.github.io/smithay/smithay/backend/index.html)与[DRM compositor接口](https://smithay.github.io/smithay/smithay/backend/drm/compositor/index.html)说明可以分离平台后端及合成。**本轮只确认职责，不裁定Smithay与wgpu零拷贝已兼容**：event loop、buffer import、格式/modifier、GPU同步和renderer互操作须真实nested探针。复制回读可作诊断，不能自动冒最终性能或同步正确交付。

后续必须覆盖：Wayland surface/xdg-shell角色与configure/ack、commit与frame callbacks、buffer释放和同步、seat焦点/键鼠/touch、IME/text-input和selection/clipboard、output尺度/旋转与多屏、窗口管理、权限/会话/锁屏、错误客户端隔离。DRM/KMS、libinput、session/seat访问及设备丢失另验。XWayland、HDR、VRR等按明确后继支持合同，未纳入不宣称支持，不由本轮给默认承诺。

阶段顺序：nested compositor在现有桌面里验证RQ与标准Wayland客户端共存 → 隔离测试会话的DRM/KMS及seat/output → 系统级桌面策略/安全与输入服务 → distro安装与会话切换/回退。当前不替换用户桌面会话、不安装系统组件。OS062与该阶段互链而非改其AC。

**2027-01-01 轨道 2 Phase 1–2 实证进展（[PLAN-164](../plans/archive/164-spark-native-drm-wayland-compositor.md) · [PLAN-165](../plans/archive/165-spark-compositor-phase2.md) · [复审 165](../reviews/plan-165.md#review-01)）**：已在独立纯 Rust crate `host/compositor`（`auto-compositor`，`NEEDED` 仅 `libc.so.6` + `libgcc_s.so.1`，零 COSMIC/Weston/`libdrm.so`/`libxkbcommon.so`/Windows 构建图影响）完成隔离测试会话的 Linux DRM/KMS Atomic Modesetting（`/dev/dri/card0`）+ 多键盘/指针 `evdev` + `epoll` 合成器实现；同一份冻结 ARM64 二进制在 **Aunix ARM64 KVM（Linux 6.18，屏蔽 `greetd`/`cosmic-comp`）** 与 **StarryOS ARM64 KVM（`tgoskits@79fe5091`，0 补丁）** 两个独立内核上均通过：Phase 1 全屏主平面直出→弹窗合成回退→恢复直出→静止 `idle_commits=0`、标准 Wayland + 自动 RQHost 共存、`SIGKILL` 故障隔离及跨冷重启 NVMe ext4 持久化；Phase 2 纯 Rust XKB v1 键图与真实物理键 UTF-8 解码（`libxkbcommon-1.13.1`）、`wl_data_device_manager` v3 跨进程管道剪贴板、真实 `PRIME` + `zwp_linux_dmabuf_v1` 零拷贝主平面直出（`dmabuf_direct_commits=2`）与 `--force-composite` 逐像素一致、`wl_region` + `set_opaque_region` 严格透明全屏直出拦截与放行、多平面枚举/硬件光标预检与软件回退，以及 `F11`/`F12` 真实原子 `ACTIVE=0/1` DPMS 休眠零提交与唤醒恢复。GPU EGL/Vulkan 渲染零拷贝、硬件视频叠加/光标实板平面、IME/多屏与系统级 `seatd`/登录会话归后续实机与发行集成跟踪（见[受测边界](../plans/DEBTS.md#compositor-drm-164)）。

## 5. AGE/ACE演进

RQ控制面（session、surface、输入、资源寿命）跨执行引擎稳定；绘图payload可协商演进。ACE替代VM/a2r不会让Host依赖ACE私有内存；AGE替代当前UI/iced需要新的producer/replayer适配和3D资源/材质扩展，不宣称旧v2自然覆盖所有AGE能力。

未来Host可同时接受旧UI及新AGE profile，使用明确能力协商与同源回归；当前iced/wgpu是这一版本后端，不作为永久wire字段。沿AGE M4与ACE正式迁移门，不将未来全部图形/编译器能力加入OS063准入。

## 6. 性能调度与多App隔离（r2）

完整合同/指标单源为[UI设计§7.1～7.3](../../../auto-ui/docs/design/autoui/renderqueue-complete-fidelity.md)，OS063 r3承接实际两Host组合，不重复实现协议/绘图算法。

- P-01：装配保留异步批量提交及有界流水，不新增逐图元或逐帧呈现同步屏障。慢Host按信用背压，不能覆写未归还槽；ACK与GPU fence寿命分开。
- P-02：共享Host维护带owner/content/generation的驻留资源，未变帧不反复上传font/image/mesh；失效/驱逐/重建可解释，OS不能因窗口移动/重挂无故重建全部资源。稳定片段复用按UI061证据逐步采用，完整帧恢复保持。
- P-03：实际可见性、输入/readiness、动画deadline与present反馈共同驱动；不能依靠15ms轮询作为唯一帧时钟。遮挡/最小化可降低无用绘制，但不停止App业务时钟/服务；恢复需正确首帧。每surface队列有上限，过期画面合并不丢资源和业务副作用。
- P-04：重App的上传/解析/绘图不得阻塞所有窗口；per-App工作预算和公平调度保证轻App响应与重App合法进展。大GPU任务不能假设可抢占，须分批、限流或具名拒绝；Host/device故障仍须按共享故障域恢复，不承诺绝对隔离。

OS063按同机器/同source与画质对比同执行器direct及两RQ Host，报告M-01～08全部适用指标。多App成本含N App+Host及桌面壳，shared去重且单列，不只看App省内存；同规模direct总成本作对照。冷启动含Host孵化、热启动/驻留资源另列；响应从真实输入观测点到关联帧的实际present观测，无法物理上屏测量就明确代理终点。

轻App单独/混合重负载的p95/p99响应、最长无进展、丢帧/截止失约和队列峰值为必测；重App吞吐/限流同时披露。场景、样本和绝对/相对预算先由UI061冻结，两Host关闭前不能缺测或测后降标准。拟1/4/8规模及实际刷新率如不能运行，记缺口不称支持；Linux compositor、AGE后端须将来重新测。当前只修订设计，无实测收益结论。

## 7. 完成与证据

双Host：六格显示/交互/服务/生命周期一致，App无GPU/隐藏窗/整帧自绘，两个Host同一重放核心，业务数据和来源身份可核验；不是只截图相似或编译通过。Linux平台准入与compositor会话有独立矩阵及进程/设备/资源终态；没有实际环境记未执行。本轮只建立设计、草案及路线，canonical在review后按真实实现沉淀。

r3范围/依赖复核见[子路线§7](../../../auto-ui/docs/design/autoui/renderqueue-refactoring-roadmap.md)。OS063草案r3补同组UI session/shell_state桌面策略接线范围；通用Host adapter由UI063先交付、精确replay由UI062交付。清单盘点可先行，正式装配等UI062/063及OS054；OS062 Linux准入不与Windows全线互等。
