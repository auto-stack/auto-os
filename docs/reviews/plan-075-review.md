# PLAN-075 r5 独立复审

- review_scope: final
- verdict: pass
- reviewed_commit: 9c9abd1e7339273606188953720514a1028e8ef7
- 2026-12-13 修复复核通过，F-01 已关闭，AC-01～04 完成。T-06／AC-05 待合入。下文保留首轮发现及验证，最终复核见末节。
- reviewer: Codex /root/final075，独立上下文，未参与实现。2026-12-13 复核代码和既有 Windows 原始记录，未在共享工作站启动构建、统一回归或新桌面。
- 首轮 verdict: needs_fix（F-01，启动器兼容性）。AC-02、AC-03 和 Windows V-01 证据可保留。AC-01 的入口兼容边界、AC-04 待修复和复核。AC-05 由合入方负责。
- 首轮受审提交 9b049e2c4e43a879d3a1935ee81229388a749c61
- [计划 r5](../plans/archive/075-ace-age-single-window-desktop-composition.md) 的审批口径按该提交 §0～8，Git blob 6becbe019b43ed74ba35bb8f4690659baa86ed0f。首轮工作阶段为 execution_done，记录裁定前复查三树干净，差异无空白错误。

## F-01 非 Windows 的 PowerShell 启动器误关私有 RQHost

[desktop.ps1](../../scripts/desktop.ps1) 第 85 行以平台决定 suffix。第 131 行新默认值只判断 iced。未设置 AUTO_DESKTOP_RQHOST 时，非 Windows 的 pwsh 启动 iced 也从 1 变成 0。[main.rs](../../host/desktop/src/main.rs) 仅在值为 1 时启动私有宿主。与 [desktop.sh](../../scripts/desktop.sh) 第 72 行和计划 §0 保留非 Windows 入口、SD-02 LD-11 不符。此问题不影响已测 Windows 制品。

复现只取 84d43ee 与受审 HEAD 中上述设置 AUTO_DESKTOP_RQHOST 的完整 if 语句。清除该变量，以 PowerShell ScriptBlock 逐次运行，Track 依次为 iced、vue，suffix 分别为 .exe 和空字符串。基线依次得到 1、1、1、1，受审版为 0、0、1、1，期望 0、1、1、1。仅模拟平台分支，未在 Linux 上运行实际桌面。最小修复是与 shell 脚本使用相同的平台条件，回放四个默认值和显式 0、1 覆盖。若仅改该条件及记录，可复用其余验证。

## 范围与身份

工作树组 C:/Users/zhaop/.codex/worktrees/os-075/，同名子目录。以下基线均为所在 HEAD 祖先。

| 仓及分支 | 基线 | 首轮审查提交 |
|---|---|---|
| auto-os · codex/os-075-auto-os | 84d43ee445cc2263c95c3554516e7726f3ae6d79 | 9b049e2c4e43a879d3a1935ee81229388a749c61 |
| auto-ui · codex/os-075-auto-ui | 7f4c4a2723b3989fdfce41f586bd6fd2853b23d1 | 87195728ee78d69e8d77509b8b0462879a235188 |
| auto-web · codex/os-075-auto-web | ca1fd8a26685c892901c377a2fdf955a97333ed1 | 727e112440402ea16f2b42770ada20550bdb943d |

只读依赖 auto-man 4cac66c、auto-lang 774b20ef4d、auto-down 84f67df。发布原构建 OS cb9773b、UI bdc2101c 至 155cb641、97ae0f7a 的 range-diff 分别 8/8、10/10 相等。之后 OS 只补计划记录，UI 同步未参与交付的图形驱动锁文件。复用工作阶段的构建图核对，不主张重建后字节相同。

证据根 D:/autostack/plan-artifacts/plan-075/，交付根 D:/autostack/builds/auto-os/rq-075-r5b/。逐文件核对 release075-r5b 4 件、bundle075-r5b 16 件相同，三个程序及三个后端符合各自 SHA-256 清单。工具、桌面、Shell 分别以 6bf7b3273818、cad7a87f9012、e8e207bfd574 开头。sample/apps.manifest 为 9c4e0f8eb7805bc6c5863edca6b7ca0c786a873a06db06ef4b1c597ee07b8be8。交付版 bench5.py 删除了一行在创建子进程前被覆盖的 PATH 赋值。应用顺序和复跑方法见计划 §8、§9 r5。Windows x64、RTX 4060 Ti、DX12、2700×1800、225%，空缓存只清前端 AV。限同机可信组合，不覆盖 AGE 独立场景、Linux 运行、长期播放、签发或不同硬件。

## 验收逐项核对

- V-01 / AC-01。main.rs → ace_host.rs → AutoUI desktop_host.rs 的 launch_or_activate → desktop_rq.rs prepare、attach_application → ace_node_desktop.rs 的 run_desktop_rq。启动和 Dock 激活共用派发。槽位与 Hello 应用名均核对，收到有效 DisplayList 才记 Docked，过期槽不能绑定重开窗口。18 轮同时核对 PID、槽、窗口、device/output/renderer 各 1，桌面主窗 1、Winit 工具窗 1、应用可见窗 0，无额外构建子进程。nativegpup5b1 有独立 HWND。wrongp5b1 退出 1，rejectp5b013-todo 拒绝错误库且桌面正常结束，均无应用窗。重开 2→3、8→9，交付目录 check.json 激活、回收、重开通过，5981 ms。docklaunchinputgpupin5b1 点击实际派发，resizegpup5b1 放大有变化且还原全图相同。任务栏依据 HWND 及样式，未直接枚举 Explorer。非 Windows 脚本见 F-01。
- V-02 / AC-02。每 Tick 先泵所有客户端，再判 visible_changes。client_runtime.rs 对 V2 待发帧保留一批上传并等 BitmapAck，rqhost.rs 区别协议推进与视觉版本。opaque_panel 内缩 1 逻辑像素，Body 按可见矩形回放。iced_wgpu 的 triangle.rs 与着色器使用物理裁剪，临时目标 1024²、4 倍采样。covergpuquietp5b2 全遮 5610.67 ms，时钟帧 183、重放 0、present 0。禁剔除对照 5608.84 ms 为 179、6、19。局部逻辑面积 300900→182628。七组静态区域 RGB 差异均 0，时钟读数及指针另计，解遮前后指针区域确有变化。仅验证现有半透明阴影和边缘，无额外模糊核。
- V-03 / AC-03。VirtualWindow 关闭和 Drop 触发 retire，断连及进程先退出均清位图。iced_wgpu/src/desktop.rs 与 window/compositor.rs 强制清理帧，空闲轮询，诊断仅扣除存活窗口当帧实际绘制的图片引用。逐行核实 14 次 retire → 同 PID 及序号 present → complete → retired live=0。强退相册 seq=9、播放器 seq=26，后者共享 4 键，计算器可继续输入。各 6 次关闭重开保持计算器 PID，完成早于再次派发。图库 GPU 提交量 168.4→172.7 MiB，末三次持平，播放器 165.7→166.7 MiB，末五次持平。复用临时目标单组约 20 MiB。键数和进程级 GPU 计数不能证明驱动逐页归还。
- V-04 / AC-03。逐轮从 run.json、gpu.json、log 重算全部 18 行，和 p5b-matrix.json 一致。1/4/8 应用复用缓存宿主私有中位 181.1/222.7/272.9 MiB，八应用工作集 243.2 MiB、会话私有 499.0 MiB，GPU 专用/共享 102.3/124.5 MiB。全幅 MSAA 对照宿主 306.2 MiB。八应用空缓存同步私有峰值 719.1、813.5、742.2 MiB，三次均低于 1 GiB。约 75 ms 采样，稳态每轮 20～21 点。冷/复用呈现中位 9.012/5.649 秒，未证实提速。cache.rs 对同缓存、RQ、未命中且至少四个输入模块的编译等锁最多约 3 秒，超时继续，数值仅作为本机回归结果。
- 输入偏差保留。查看 inputgpup5b8/result.png，等号后 654.27 ms 仍显示 2+3。原测量失败，下一次槽重放后的 present 无法证明算式已完成。confirminputgpu{a,b,c}p5b8 沿用相同脚本条件，原时点和延后各取一次，六张均与 N1 的 5 相同，另核 Dock 和两次强退的结果。实际机器负载和键间隔存在波动，原轮无后续截图，延迟或漏键未定。保留计划 §9 的分键代理值及整桌面退出尾延迟，不承诺固定时限或显示器时延。r5 未要求固定截图时限，可复验计算结果已满足。

## 测试与规范

复审只分析既有样本，无新增仓内用例、产品复跑或统一准备。下表时间含解释器启动至退出，准备、发现及清理未单独计时。未重跑的产品测试沿用工作阶段证据。

| 本次复核 | 结果 | 墙钟秒 |
|---|---|---|
| inspect5.py p5b matrix controls confirm cycles | 4 组通过，confirm 替代首轮异常样本，异常单列检查 | 0.57769 |
| validate5.py p5b | 强退、负控、缩放、遮挡通过 | 0.35935 |
| analyze.py 重算及 diff5.py 比较逻辑，省略写回 | 18 行、7 组通过 | 1.18640 |
| 发布件、清单、输入截图 RGB 核对 | 20 件一致，确认首次异常及复验 | 1.28636 |
| day5 测试记录、回收序列 | 首次内联过滤未选出序列，改为显式目录并要求非空，14 条通过 | 0.15715、0.12964 |
| 两版 PowerShell 默认路由 | 受审版 3/4 符合预期 | 0.14826 |

复用 day5ui2、day5os、day5web 的 debug 测试二进制。UI 28 通过/1526 未选，准备、列举、执行 92.24940/0.42963/5.34194 秒。OS 4/33，22.48634/0.11269/0.15178 秒。Web 1/155，0.95351/0.13950/0.10893 秒。执行时间为逐项含进程及清理的合计，独立清理及全程墙钟未单列。测试准备独立，运行禁用 Cargo/rustc。发布准备、真实桌面测量、既有 p064 产品集成 26.68 秒另列，未计入快速组。十项新增均低于 10 秒，完整模块和秒数见计划 §9 及各测试 JSON。

| 新增用例 | 断言 | 秒 |
|---|---|---|
| rq_gallery_only_reads_issued_photo_urls_while_registered | 注册期内读已发放图库标识，注销后拒绝 | 0.08956 |
| rq_cold_compile_permit_is_exclusive_bounded_and_released | 输入阈值、互斥、跨目录和释放 | 0.07521 |
| rq_svg_raster_cache_is_bounded_independently_of_bitmap_leases | SVG 缓存上界与位图引用分离 | 0.07596 |
| rq_wire_first_frame_waits_for_more_images_than_bitmap_slots | 两槽五图先上传再出帧，释放后键消失 | 0.15856 |
| covered_surfaces_reappear_without_overdraw | 可见面积、互斥及露出 | 0.06720 |
| partial_cover_keeps_the_fractional_edge_background | 225% 面板边缘保留下层 | 0.07768 |
| resize_keeps_titlebar_and_controls_in_workspace | 调整后不越工作区 | 0.07553 |
| stale_routes_never_bind_to_a_reopened_window | 拒绝旧槽及重复绑定 | 0.07507 |
| p075_bundle_rejects_unknown_provider_and_invalid_app_paths | 拒绝缺失提供方及非法应用路径 | 0.11745 |
| rq_bundle_tracks_api_companions_and_manifest | 伴随源和清单变更失效，拒绝错误库 | 0.10893 |

SD-01 冻结 [共享合成 §4](../specs/shell/rqhost-assembly-and-fidelity.md) blob cf968c13d5ab5fa14975d8d6bf102f37ec93e0d7。SD-02 冻结 [启动 LD-10/11](../specs/shell/desktop-app-launch.md) blob fb7a9e64ae1a8048cd6a9f329eb4c24cdd895e11，待 F-01 修复。显式包通过 prepare-rq-bundle.ps1 预制，run_vm.rs 选择 open_desktop_backend，AutoWeb rq_package.rs 核工具、源和库，ui980 使用 prepared 注册，显式包失败不走源码构建。supersedes_spec_components 为上述两份文件，new_spec_components 和 touched_goals 为空，无旧 JSON 变更。

合入前仍需复核目标主线，发布已审增量，归档计划、复审链接与结果摘要，按守卫处理工作树及制品。health5-frozen5.log 固定 Git 对象 28 项齐全，准备 13.427 秒、检查 6.079 秒。主检出已有 16 项指针漂移，不能用固定检出结果称主检出健康，勿覆盖他人修改。

## 2026-12-13 · F-01 修复后的最终裁定

同一独立审查人、工作树和基线。OS 9c9abd1e7339273606188953720514a1028e8ef7，UI 与 Web 仍为上表提交。计划 r5 交接 blob 06bc0e03d4e3959d6203a2c2ba1047b7189dec03，审批语义不变。三树干净，git diff --check 通过。相对首轮，除计划及复审记录外仅修改 desktop.ps1 和 scripts/tests/test_desktop_launcher.py。交付程序及规范内容均未改，首轮 Windows V-01～04 运行与资源证据继续适用。UI master 在复审期间更新到 8c5cb153，仅两份 PLAN-207 文档变化。

复核直接从新旧 Git 版本的 PowerShell AST 提取实际条件，交叉注入 .exe／空、iced／vue、未设／0／1。合计 0.11610 秒。首轮 1/12 错误，精确复现 F-01。修复版 12/12 正确，Windows iced 默认 0，其他默认 1，显式配置优先。非 Windows 只模拟分支。另查验工作方 launcher-r5fix.log 及 check-rq-defaults.ps1。

本次独立运行 python -B scripts/tests/test_desktop_launcher.py -v --durations 0，限定以下三个 DesktopLauncher 方法，3 项通过，12 项未选，执行 6.019 秒，含 Python 启动的墙钟 6.11319 秒。无产品构建或统一回归。发现时间未单列，单项含临时目录、pwsh 和 Git Bash 受控子进程、断言与清理。模拟 Cargo 和程序入口，无真实编译。各项均低于 10 秒。

| 用例 | 验证 | 秒 |
|---|---|---|
| test_iced_respects_explicit_rqhost（修复新增） | 显式设置优先于平台默认值 | 1.418 |
| test_candidate_iced_needs_no_source_or_cargo | 候选启动无需源码构建，Windows iced 默认关闭私有宿主 | 1.859 |
| test_vue_project_and_environment | Vue 路线仍保留默认私有宿主和原环境约定 | 2.742 |

首轮报告与计划互链、步骤计数检查 0.12093 秒通过。首轮正式记录为独立文档提交 7aa6136，状态收据 f36335e。F-01 关闭，SD-01／02 按冻结 blob 通过。AC-04 完成，合入方按 T-06 执行发布、归档、健康核对与清理，不扩大运行结论。
