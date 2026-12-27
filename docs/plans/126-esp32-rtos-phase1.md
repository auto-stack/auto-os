---
plan_id: PLAN-126
status: executing
feature_name: esp32-rtos-phase1
author: [Codex]
plan_revision: 1
lead_repo: auto-os
depends_on: []
created_at: 2026-12-26
updated_at: 2026-12-26

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: []
touched_goals: []             # 引用 docs/specs/goals.md 的 GOAL-NNN

affects: [auto-os/kernel]
current_step: 1
total_steps: 6
---

# [PLAN-126] ESP32 自研 RTOS 第一阶段实施计划

## 0. 变更摘要

将 [设计 06 §4](../design/06-low-power-devices-and-kernel-roadmap.md#4-自研内核与兼容范围) 的 MCU 基线与自研单核 RTOS 合为一个可复现的首期交付。冻结同板 FreeRTOS 对照、独立启动边界、Auto 发码准入和三层验收。

## 1. 目标

1. 在一款 ESP32-S3 板上从复位启动 Auto 实现的单核抢占式 RTOS。低优先级任务持续运行时，定时器中断使高优先级任务就绪并立即调度，随后低优先级任务从原上下文恢复。
2. 用同源 Auto 应用完成小型启动页、触摸调整和设置读回。一个有界队列连接任务与 LVGL；屏幕熄灭后进入 Light-sleep，定时唤醒后恢复界面和任务状态。
3. 交付独立自研固件、单核 FreeRTOS 对照固件、Windows 原生开发入口及三层复验说明。比较可观察语义与资源成本，首期以功能、独立启动和量测闭环为交付标准。

范围限定为 CPU0、静态任务／栈／队列、固定优先级、单一消息端口和一套板载服务。SMP、互斥锁及优先级继承、POSIX、进程隔离、通用 VFS、Wi-Fi／蓝牙、深睡重启、其他板型和 MMU 内核属于后续交付。设置采用单一路径的固定记录，支持校验无效时回到默认值。

## 2. 架构方案

Auto 应用和用例向下调用任务、时间、消息、面板和设置接口。Windows 使用虚拟时钟、原生 LVGL 窗口与宿主板级替身。FreeRTOS 固件用轻量适配器映射同一套应用接口。自研固件从芯片启动入口进入 Auto 调度器，并经 Xtensa 移植层接管定时器与中断。Windows 和自研固件编译同一份 Auto 内核主体；两个固件编译同一份应用和业务检查。

自研镜像允许复用 Espressif ROM、二级引导和经链接审核的低层实现。启动、调度、超时、中断退出、空闲和恢复由自研路径控制。ESP-IDF 的常规 `app_main` 在 FreeRTOS 调度启动之后调用，仅用于对照镜像。若某面板、Flash 或电源接口传递依赖 FreeRTOS，则选取已验证的低层接口实现相同板级能力。保留正式自研镜像的链接闭包与启动证据。[ESP-IDF 启动顺序](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/startup.html)

## 3. 技术栈

首选 ESP32-S3 开发板、板卡文档明确的 SPI 屏和 I²C 触摸，CPU0 工作。T-01 固定实际库存板号、屏与触控型号、接线、Flash／PSRAM 配置和内核内存区。工具使用 Auto/a2c、Xtensa C 工具链、C／汇编薄层、LVGL、Windows 原生 C 工具链及 Espressif ESP32-S3 QEMU。冻结编译器、SDK、QEMU、LVGL、板卡配置、ELF／镜像及输入样本身份。实机使用串口、逻辑分析仪和电流／能量量测设备。与同板基线共用屏幕、应用场景和观测点。

## 4. 需求分析与背景调查

- 立项基线 `auto-stack/auto-os@117a1b1`。主仓尚无 `experimental/auto-kernel/` 或 MCU 现行规范。用户已授权登记推送，并在专用树启动 T-01、T-02。无板时先做可独立复跑的构建与 QEMU，Windows、真机和仪器分别留缺口。[PLAN-125](125-starryos-x86-64-native-counter.md) 独立负责 StarryOS，双方无前置依赖。

- [设计 06 §4.2～4.3](../design/06-low-power-devices-and-kernel-roadmap.md#42-源码构建形态与兼容边界) 确定 MCU 与 MMU 分形态装配。首期由 AutoOS 持有固件和用户验收，auto-lang 持有 a2c 生成合同及工具改动，AutoUI／LVGL 接入以实际使用的应用切片验收。
- [a2c 标量认证](../../../auto-lang/docs/specs/auto-test-case/a2c-hir-scalar-certification.md) 证明指定 C11 生成路径可由宿主 `cl` 编译并与手写 C 对照。Xtensa ABI、裸机链接、外部可变内存及 ISR 环境须由本计划的新证据覆盖。[a2c freestanding 策略](../../../auto-lang/docs/design/strategy/c-ecosystem-strategy.md)
- AutoUI 设计登记了 LVGL 生成方向。先用真实生成物验证本例所需的页面、触摸回调和刷新。若 `a2lvgl` 不能生成该切片，板级 bring-up 可用同一薄 C LVGL 适配器供两个固件和仿真调用，应用状态与行为仍用 Auto。最终交付按实际路径记账，`a2lvgl` 可用性单独签收。[AutoUI 后端设计](../../../auto-lang/docs/design/08-ui-systems.md)
- 对照采用固定版本 ESP-IDF 的 `CONFIG_FREERTOS_UNICORE=y`。该配置使用 Espressif 的 FreeRTOS 移植。QEMU 固定 `esp32s3` 模型，官方功能表列出 UART、SYSTIMER、Timer Groups 和中断矩阵，真实 GP SPI、I²C 面板交给板级验收。[ESP-IDF FreeRTOS](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/system/freertos.html) · [Espressif QEMU 功能表](https://github.com/espressif/esp-toolchain-docs/tree/main/qemu#supported-features)

## 5. 详细设计

### FreeRTOS 对照范围

| 对照面 | 共用可观察行为 | 边界 |
|---|---|---|
| 固定优先级抢占 | 低优先级任务无主动让出，定时 IRQ 使高优先级任务从阻塞变为就绪，高任务先运行，低任务随后恢复并校验任务栈与活跃寄存器。 | 同优先级测试只检查本案公开的就绪顺序规则。把时间片、同优先级细节及内部调度结构排除出兼容承诺。 |
| 等待与计时 | 有限等待正常到期、消息提前唤醒、零等待立即返回。测试跨计时回绕、事件先到／超时先到两种确定顺序。 | 把基线量化到同一 tick 口径。到期边界记录允许的先后结果，以仅唤醒一次、返回值和队列状态一致为准。 |
| 静态有界 FIFO | 复制固定尺寸消息、保持 FIFO，满时非阻塞发送返回 `full`，空时可等待；ISR 只能从指定中断等级发送，不能等待，由退出路径触发调度。 | 对照 `xQueueCreateStatic`、队列操作及 `xQueueSendFromISR`／退出让出；不要求 API 或 ABI 兼容。 |
| 应用与功耗 | 同一页面、触摸脚本、固定记录、任务优先级关系、负载、背光与刷新。分别记录活动、熄屏空闲和定时 Light-sleep。 | 表现和指标各自记录。同一工作负载下测资源；同一睡眠模式下测功耗。若某个模式未对齐，记录差异并停止该项横比。 |

### Auto、a2c、C 与汇编分工

| 实现方 | 职责与验收 |
|---|---|
| Auto 源码 | 管理静态 TCB、就绪与阻塞队列、调度决策、截止时间和超时、FIFO、ISR 事件入队规则、空闲决策、观测与示例应用状态。Windows 和目标复用核心源码。 |
| a2c 生成物 | 生成可由宿主与 Xtensa 工具链接收的 C。固定宽度类型、C ABI、结构大小／对齐、极简外部依赖、可重复构建。用手写 C 调用生成函数以及生成代码调用 C 的双向探针核实编译、链接、运行。生成 C 禁止手工改写。 |
| 手写 C／链接脚本 | 初始化内存与时钟、MMIO 和屏障、IRQ 路由与应答、板级 UART／计时／面板／触摸／持久化／Light-sleep 接入，以及 LVGL 绑定。进入 Auto 前明确中断屏蔽和执行上下文，HAL 不持有任务选择策略。Flash 写入若影响取指，首期在停用实时探针的设置写入用例中单独验证；实时窗口内禁止写入，记录代码和数据所在内存区。 |
| Xtensa 汇编 | 向量、栈与初始帧、上下文保存／恢复、编译器 ABI 要求的寄存器状态、ISR 退出切换。固定实际工具链 ABI 与支持的编译选项，核对活跃寄存器和栈对齐。首期不启用任务 FPU／DSP 或未验证的中断嵌套，构建与诊断明确该约束。 |

T-02 输出编译器身份、生成 C 摘要、ELF 字段、符号／归档来源、链接 map 与启动探针。只有已批准的 ROM／板级 vendor 代码、LVGL 和最小编译器帮助例程可进入独立闭包。探针同时审查未定义符号与已静态解析的禁止依赖，包括 FreeRTOS、宿主运行时、隐式堆／GC 及 ISR 路径的非预期锁。向闭包注入一个禁止依赖验证检查能失败。编译器能力阻塞按精确构造、必要 ABI 及最小补案交给 auto-lang；已生成的代码和 Auto 调度逻辑保留原验收责任。

### 规范增量

| ID | 目标落点 | 验收前 → 验收后 | 验收 |
|---|---|---|---|
| SD-01 | 新增候选 `docs/specs/kernel/esp32-rtos-phase1.md` | 当前只有目标设计 → 沉淀通过验收的 MCU 启动独立性、静态任务、等待／队列／ISR 合同与平台证据。 | AC-02～06 |

复审后按实际落地更新设计 06 的 MCU 里程碑。语言侧若需改动，由其关联 Plan 定义规范增量和受影响的固定测试组。当前暂无现行合同迁移。

## 6. 测试设计

| 环境 | 强制验收 | 证据边界 |
|---|---|---|
| **Windows 原生仿真** | 用显式虚拟时钟驱动同一份生成核心，确定性重放抢占决策、队列满／空、超时／回绕、事件竞争、睡眠取消和唤醒状态转移。原生 LVGL 窗口用真实指针事件驱动启动页、调整值、关闭重开后的设置读回。用搁置派发／改变队列规则的负控证实检查有效。 | 宿主线程调度不作 RTOS 预抢占证据，事件注入不计为芯片 ISR；测量只用于开发体验。 |
| **Espressif QEMU** | 通过镜像从模拟复位启动，把 UART 标记绑定到 ELF 身份。用已核 SYSTIMER 或 Timer Group 真正触发客户机 IRQ，检查 IRQ 应答、帧与栈、返回时任务切换、原任务恢复及队列观测。忙循环无 `yield`，屏蔽该 IRQ 作为反例。 | 可用针对 QEMU 的板级无屏配置，须共用真实 Xtensa 移植层。串口、模拟面板及模拟持久化单列；无真实屏触控、Flash 时序、睡眠电流或迟滞数据。选定 QEMU 版本若不能运行必要 IRQ，先试官方支持的替代定时器；缺覆盖时保持相应验收未通过。 |
| **同一块 ESP32-S3 真机** | 双镜像冷启动，复现抢占、恢复、消息超时和满队列，测引脚上的 IRQ 到高优先级任务第一条观测指令。触摸、真实出图、写配置、断电后读回。熄屏空闲、RTC 定时 Light-sleep、唤醒后任务及配置仍一致。重复循环查丢唤醒、漏帧、栈余量与复位异常。 | 使用至少 10,000 次定时器唤醒样本和 100 次 Light-sleep 循环作为首期采样下限。报告 Flash 占用、链接静态 RAM、峰值 RAM／任务栈余量、延迟 P50／P99／观测最大值、空闲和睡眠电流、一次睡眠唤醒的能量。区分芯片测点与整板测点，记录供电、时钟、背光、串口、无线与测量误差。观测最大值不是理论最坏执行时间。 |

拟交付 `experimental/auto-kernel/esp32/scripts/verify.ps1`，提供 `Host`、`Qemu`、`Board` 三个入口，第三个聚合串口、波形和人工面板记录，可重跑解析。T-01 冻结 ESP-IDF 对照构建、镜像拼装、QEMU 机器参数、`esptool` 串口与实际分区偏移。每个结果含源、工具、配置、镜像哈希、退出码、真实用例数、原始首败和重放。诊断镜像与量测镜像分别标识。量测含仪器控制时，避免串口日志和窗口渲染改变待测时序。若语言仓需补案，按实际触面选择固定组，如 `cargo t case-a2c-hir-scalar-921`，Xtensa 交叉验证独立必跑。

## 7. 验收标准

| ID | 签收条件 | 责任 |
|---|---|---|
| AC-01 | 冻结同板双镜像的对照范围、工具、输入、样本数、预算和测点。同一脚本产出统一事件摘要；计划第一步按基线与板容量冻结 Flash、RAM、延迟和功耗记录预算。 | AutoOS 工具／板级 |
| AC-02 | Auto → a2c → Xtensa 双向 ABI 探针经宿主和目标执行。链接闭包、复位入口、ISR 和调度器所有权通过，禁止依赖与不匹配 ABI 的负控可被识别。 | AutoOS 工具，auto-lang 支持 |
| AC-03 | Windows 原生全部必测用例通过，重复虚拟时钟输入产生同一语义轨迹；原生 LVGL 触摸脚本与设置恢复通过。 | AutoOS 仿真／UI |
| AC-04 | QEMU 冷启动、客户机 IRQ、上下文切换与原任务恢复全部通过；屏蔽 IRQ 的负控会失败。 | AutoOS Xtensa 移植 |
| AC-05 | 真机双镜像验证应用、独立抢占和真实休眠恢复，达到采样下限且必测场景无丢唤醒、栈哨兵破坏或异常复位。冻结指标及基线差值可复算，性能提升作为实测结果报告。 | AutoOS 板级 |
| AC-06 | 对冻结的实现提交独立复审，对照源码和三层原始证据逐项核验。交代 `a2lvgl` 实际路径、未对齐的量测线及证据缺口。归档时沉淀摘要、复建入口与现行规范。 | AutoOS 复审／合入 |

## 8. 执行步骤

Spark 使用 `/home/zpm/autostack/.wt/os-126/auto-os`、`plan-126-dev`，执行材料登记到 `/home/zpm/autostack/plan-artifacts/plan-126/`。T-01～05 由 work 执行，T-06 由 review 与 merge 顺序签收。下列目录是拟新增入口。AutoOS 和语言仓如需跨仓改动各走其计划和工作树；相互交付冻结产物或同组检出。

- [ ] T-01 冻结基线。AutoOS 板级新增 `experimental/auto-kernel/esp32/baseline/`，选定实际板、工具和睡眠观测点，用 ESP-IDF `idf.py set-target esp32s3`、`idf.py build` 与显式端口跑对照固件。交 AC-01 和可重放场景，冻结观察仪器和预算。依赖正式取号。
  - 2026-12-26 已锁交叉构建目标与参考板配置，FreeRTOS 对照镜像通过 QEMU。缺库存实物、串口和量测设备，AC-01 未关闭。
- [x] T-02 验证 a2c 和独立引导。工具与移植负责人新增 `experimental/auto-kernel/esp32/port/` 探针、C ABI 断言、链接 map 审核、独立 UART 启动与负控，固定 vendor 依赖清单。交 AC-02。依赖 T-01 的目标锁。
  - 2026-12-26 已完成最小探针，限定 Linux AArch64 宿主与 QEMU Xtensa 客户机。实物和 Windows 分项见 §9。
- [ ] T-03 实现 Auto 核心和 Windows 入口。新增 `experimental/auto-kernel/core/` 与 `esp32/host/`，共用应用事件样本，接好 Windows 原生 LVGL，运行 `verify.ps1 -Target Host`。交 AC-03，可与 T-02 并行。
  - Linux 宿主已验证 Auto 核心和错误派发负控。Windows 原生及 LVGL 待验。
- [ ] T-04 打通 Xtensa 抢占。连接真实向量、定时 IRQ 和上下文帧，先用无屏镜像在 QEMU 运行 `verify.ps1 -Target Qemu`，随后在真机做最小抢占见证。交 AC-04。依赖 T-02、T-03。
  - AC-04 在 Espressif QEMU 通过，覆盖 8 轮周期抢占、临界区与超时竞争。Linux 复验入口为 `scripts/verify.py`，同板最小抢占见证及 Windows 入口待验。
  - 已补验同步让出、长临界区计时补偿及消息竞争。三轮均观察到 10 次软件切换、8 次 IRQ、19 个逻辑 tick，8 次阻塞各唤醒一次。见 §9。
  - 已补验 130 周期屏蔽、有界分批追赶与 54 位计数器回绕。Q-batch 和 Q-wrap 各结算 394 tick，分别验证闹钟跨零和屏蔽期间过零，两组均 5 次阻塞各唤醒一次。
- [ ] T-05 完成真机应用与量测。接入面板、触控和固定记录，实施 Light-sleep 与定时恢复。运行 `verify.ps1 -Target Board`，对照两镜像并保留资源与能量统计。交 AC-05。依赖 T-04。
- [ ] T-06 独立复审和交付。逐条核验 AC-01～05，按冻结身份重放受影响检验，记录应用生成路径及测量边界，完成 SD-01 沉淀和计划收尾。交 AC-06。依赖 T-05。

## 9. 复审记录

`stage: new` · `PLAN-126 r1` · `outcome: pass` · `next: work T-01 → T-02`。2026-12-26 按用户裁定与 `117a1b1` 的设计 06 §4 和 ESP32 草案正式登记。此处只确认立项，三层验收均待执行。

`stage: work` · `PLAN-126 r1` · 在 `47448fe` 创建 §8 专用树。先锁定 CPU0、单核对照与交叉工具链，再开展独立复位和生成物探针。

### 2026-12-26 · Spark 首轮执行

`stage: work` · `PLAN-126 r1` · `status: executing` · `current_step: 1/6`。主检出 `/home/zpm/文档/ChatGPT/auto-os` 已推送登记 `47448fe`。§8 专用树的提交为 `0723a52`（T-01 对照）、`f4d72b5`（T-02 自研启动与校验）、`b87375eb52ce1b0e5b24a82b0ea71f3234f92e06`（复建修正）。尚未合入、复审或归档。

**复建入口**　在专用树 `experimental/auto-kernel/esp32/` 按 README 设置环境。令 `A=/home/zpm/autostack/plan-artifacts/plan-126`。已执行 `bash scripts/prepare.sh "$A/verified"`，随后 `python3 -B scripts/verify.py "$A/verified" r01` 和独立重放 `r02`。再次验证用新轮次，重新制备使用新目录，保留本轮材料。材料归本案独占，`sdk/`、`tools/` 存工具与校验清单，`bringup/` 与 `before-path-fix/` 留初查与首败，`final/` 是复建修正前一轮，以下均以 `verified/` 为准。

| 环境 | 实际结果 | 证据与边界 |
|---|---|---|
| Linux AArch64 | H-i32 通过，N-return 按预期拒绝 | GCC 13.3。Auto 选任务，C 观察入参和次数，生成代码使用 C 的返回值。只变回调返回值时宿主首例退出 1。 |
| Windows 原生 | NOT_RUN · 0 例 | `windows.json`。Spark 为 Linux AArch64，无原生 Windows 执行端。AC-03 的虚拟时钟和 LVGL 仍待 T-03。 |
| Espressif QEMU | 对照、自研、屏蔽 IRQ 三镜像均得到预期结果 | `r01/`、`r02/` 各有串口、翻译块、进程日志与 `summary.json`。只读 MTD 复位，UART 全摘要匹配后验事件，终标后收进程退出 0。只有对照证明了抢占与恢复，自研已验证一次 TG0/T0 中断；AC-04 仍待 T-04。 |
| ESP32-S3 实物 | NOT_RUN · 0 次刷写、0 个 IRQ 样本、0 次睡眠 | `board.json`。未见 USB 串口或量测设备。库存板号、仪器、延迟／功耗预算和同板实测待验。AC-05 仍待 T-05。 |

**T-01 / AC-01 部分完成**　`baseline/target.json` 以 DevKitC-1-N8 v1.1 加 Adafruit 2090 为参考，未确认库存。ESP-IDF v5.5.2 `30aaf645`、GCC esp-14.2.0_20251107、esptool 4.14.0、QEMU esp_develop_9.2.2_20250817。控制组 CPU0、160 MHz、1 kHz、单核，8 MiB DIO 40 MHz，无 PSRAM。启动偏移 0、0x8000、0x10000，应用 152544 B / 1 MiB。低任务忙循环，空队列超时 20 tick 后高任务运行，队列满时拒绝第三条，低任务恢复并读出 11、22。自研仍用 ROM 时钟，未做时延或能耗比较。

**T-02 / AC-02 探针通过**　`AUTO_LANG_ROOT=/home/zpm/autostack/auto-lang`，`a1b4432ae1ab77393d219be36b4995deea558f14`，Rust 1.100.1 dev，`choose.at → ac-a2c/hir-foreign-scalar-import-v1 → generated.c`。双向 i32、返回结构 8 B / 对齐 4。独立镜像从 Flash 0 经 ROM 直入 `0x403784bc os126_start`，CPU0、SP 对齐 16，`os126_boot → os126_schedule → fn_choose → port_observe`，实际执行 2、1、空闲。IRQ19 二级向量 0x40378180 跳入自有汇编，清状态并 `rfi 2` 返回。屏蔽版必须报告 `PENDING=1 COUNT=0` 和 `FAIL IRQ`。自研 .text/.data/.bss 为 2452/384/20 B。ELF32 小端 call0，只链接 entry、boot、schedule、observe、generated 五个对象，无未定义符号、外部库、FreeRTOS 或宿主运行时。最小调度器共享启动栈，未实现 T-03/04 的内核主体和抢占切换。

**身份与首败**　`verified/prepared.json`、`generator/receipt.json` 和 `repro.json` 记录完整 SHA-256。生成 C `9b560f58e103`，对照 ELF `4c466ee23033`、自研 ELF `7fa538f16609`、屏蔽 ELF `a5d35f7d8549`。初次独立链接检出隐式 memcpy，改静态只读字表。初次 QEMU stdio 无 UART，改独立文件并在终标后回收。生成头无 intrin.h 时编译失败（0.013 s），补声明后 i64 常量在全量 -Werror 下仍失败（0.014 s），保留原始生成字节和告警，见 [OS126-A2C](DEBTS.md#os126-a2c)。语言侧清单仍标宿主，不承诺通用裸机生成。旧输入重放被验证器拒绝（0.213 s）。首次跨目录重建因 GCC 头文件路径进入调试段而改变 ELF 摘要，离线 Cargo 解析亦有漂移。按目录映射 DWARF 并从语言仓锁初始化后，独立目录 12/12 文件逐字节一致，三组事件重放一致（0.081340625 s）。

**最终提交专项计时**　`verified/elapsed.json` 记录空目录制备 51.728550382 s（含 IDF 9.681 s、发码器准备及运行 40.656 s，独立于测试）。两轮均 9/9，无跳过，外部墙钟 1.127816239 / 1.350110223 s，内含身份检查 0.220711957 / 0.310526817 s。进程清理已计入单例，未单独计时。仅执行本案专项，无统一回归或等待。此前迭代 8 项两轮、9 项四轮的原始记录保留在 `$A/r01…r04` 及 `$A/final/r01…r02`。

| 新例（dev / -Og） | r01 秒 | r02 秒 | 观测 |
|---|---:|---:|---|
| B-config | 0.015026994 | 0.014025849 | 配置、偏移及对照应用摘要一致 |
| H-i32 | 0.001699525 | 0.002635707 | 6 组双向调用及任务顺序 |
| N-return | 0.001577680 | 0.000645306 | 返回值加一被拒绝 |
| L-closure | 0.009420543 | 0.016108926 | 符号、map、对象 ABI、调用边和入口 |
| N-archive | 0.003630644 | 0.001506349 | 拒绝归档已解析的 vTaskStartScheduler |
| N-abi | 0.001169072 | 0.000444210 | 拒绝 windowed 对象 |
| Q-base | 0.478688019 | 0.524588948 | FreeRTOS 冷启与队列事件 |
| Q-own | 0.143204361 | 0.186125556 | ROM、Auto 调度和 IRQ 返回 |
| N-irq | 0.146355479 | 0.177713390 | 屏蔽后请求挂起且 ISR 未执行 |

`next` 为补 T-01 实物与仪器，后续按 §8 推进 T-03、T-04。T-06 独立复审未开始。

### 2026-12-26 · Spark Linux 核心与 QEMU 抢占

`stage: work` · `PLAN-126 r1` · `status: executing` · `current_step: 1/6`。按用户范围先验 Linux，再验 Espressif QEMU。§8 专用树 `plan-126-dev` 基于 `47448fe`，T-03 核心 `dcef3b313ba459ae637580cff99d37655a6e7716`，T-04 实现及复验 `ed2f1ed833c3c1c93a8d785e83a38f0756867323`。本轮只推实施分支。执行范围为两项的平台子集，保留 T-03、T-04 未勾选状态。

**T-03 · Linux 通过，AC-03 待验**　[内核](../../experimental/auto-kernel/core/kernel.at) 在 Auto 中维护两个静态任务、固定优先级 2/4、16 位时钟与截止时间、阻塞、空闲及两槽非负 i32 FIFO。C 提供 32 字存储与受限读写。宿主以显式 tick 重放优先级、队列满空和首尾回绕、计时回绕处消息先到／超时先到、接收者优先级、定时休眠、睡眠取消、非法输入共 8 个场景。两次退出 0，字节一致。强制把派发 2 改为 1，首例以 `expected=2 got=1 trap=0` 退出 1。

**T-04 · AC-04 QEMU 通过**　ROM 从只读 Flash 0 直入 `0x403785a0`。原 `2,1,idle` 只作 ABI 自检。随后高任务等空队列，低任务在无调用、无让出的汇编循环中运行。两次独立 TG0/T0 单发闹钟均触发 CPU0 中断 19，二级向量 `0x40378180`。入口在当前任务栈保存 128 B call0 帧，转至 8 KiB IRQ 栈。ISR 验源、清请求并回读，再由 Auto 的 `fn_tick`、`fn_dispatch` 决定就绪和派发。首次计时回绕至 0，高任务超时仅唤醒一次，ISR 入队 11。高任务在自己的栈上写 22、拒绝 33，随后阻塞 2 tick。第二次中断退出时低任务恢复，验证活跃寄存器、PS、循环寄存器、SP、哨兵及计数连续性，取出 11、22 并验空。

| r01 动态证据 | 低任务 → 高任务 | 高任务 → 原低任务 |
|---|---|---|
| QEMU `EXC_IRQ` PC 与串口 EPC2 | `40378737` | `403787fb` |
| 任务 SP / 中断栈 SP | `3fc912a0 / 3fc94370` | `3fc922b0 / 3fc94370` |
| CPU0 执行 `rfi 2` 后的首个块 | `40378d14` 高任务入口 | `40378737` 第一次被抢占的 PC |

首帧从 `40378b84` 进入低任务。两轮均从 QEMU `exec` 提取同一组返回地址，串口终标前为 `TG0_T0=2 ACK=2 DISPATCH=1,2,1 CONTEXT=OK FIFO=11,22,empty`。屏蔽 IRQ19 时只见请求挂起和 `FAIL IRQ`，破坏第二次返回所选帧的 a13 时两个 IRQ 均执行但报 `FAIL CONTEXT`。另在内存中仅将第二次返回的 CPU0 轨迹改为低任务入口，保留原 UART，校验拒绝错误 PC，复核连同跨阶段比对共 0.257 s，见 `crosscheck.json`。本次验证两次单发中断，不覆盖周期 tick 下任意临界区、嵌套、任务 FPU/DSP 或实机时延。

**制备和复跑**　按[复建说明](../../experimental/auto-kernel/esp32/README.md) 配环境，`A=/home/zpm/autostack/plan-artifacts/plan-126`。先在 `$A/t03` 完成 Linux 单独重放（`host-01.log`、`host-02.log`、`bad.log`），接入验证器后 11/11。T-04 试运行在 `$A/t04/first`、`$A/t04/run01`。最终在空目录 `OUT=$A/t04/verified` 执行 `bash scripts/prepare.sh "$OUT"`，随后分别执行 `python3 -B scripts/verify.py "$OUT" r01` 和 `r02`。再次运行使用新轮次。原始串口、执行轨迹、进程日志及 `summary.json` 分轮保留。

Linux AArch64 GCC 13.3，Rust dev，Xtensa GCC 14.2.0 `-Og -mabi=call0`，IDF、QEMU、esptool 沿用首轮锁。auto-lang 从 `ce746efe05` 到 `32d2834c37940be5d380e52e73812e3649592f80` 仅有其他计划文档变化，两阶段 `combined.at` 和 4 个发码文件逐字节相同。生成 C `f4698f1613c0`，对照、自研、屏蔽、坏帧 ELF 分别为 `4c466ee23033`、`38f1647787e3`、`43175fb5a9d7`、`149b132365b8`。完整摘要见 `prepared.json` 与 `generator/receipt.json`。自研静态 .text/.data/.bss 为 8740/692/16624 B，新增 spin、switch 两对象，链接审核仍拒绝外部库和已解析的禁止符号。

**计时**　专项制备 39.413339515 s，其中 IDF 6.527 s、发码器制备与运行 30.919 s。两轮均 12/12，0 跳过，外部墙钟 1.038592356 / 0.998294901 s，其中身份检查 0.191533746 / 0.180337635 s。进程清理计入各例。仅本案专项，无统一回归或排队等待。

| 检查 | r01 秒 | r02 秒 |
|---|---:|---:|
| B-config | 0.013826981 | 0.012644067 |
| H-i32 | 0.001936861 | 0.002194702 |
| N-return | 0.000376122 | 0.000752227 |
| H-replay | 0.002391121 | 0.001235143 |
| N-dispatch | 0.000662520 | 0.001808485 |
| L-closure | 0.012808674 | 0.011948652 |
| N-archive | 0.001964299 | 0.001900911 |
| N-abi | 0.000422806 | 0.000406264 |
| Q-base | 0.290124922 | 0.270405899 |
| Q-own | 0.131186778 | 0.129192041 |
| N-irq | 0.176847408 | 0.187398032 |
| N-frame | 0.131414550 | 0.128649665 |

**待验**　`windows.json`、`board.json` 均为 NOT_RUN，0 例。按用户要求保留 Windows 原生 LVGL、设置恢复与原生重放，以及 ESP32-S3 实物抢占、双镜像同板验证、量测和休眠待验。未刷写。T-01 库存和仪器、[OS126-A2C](DEBTS.md#os126-a2c) 生成头问题仍开放，后续复审、合入和 SD-01 未启动。

### 2026-12-26 · Spark T-04 连续周期 tick

`stage: work` · `PLAN-126 r1` · `status: executing` · `current_step: 1/6`。依用户要求在 §8 的 `plan-126-dev` 从 `20bacde` 继续。实现与验证入口提交 `d61ef4c7e95b5776070abdac91997f291d326086`。AC-04 的 Espressif QEMU 周期抢占检查通过。Windows 原生与真机仍待验，本轮只推实施分支。

**实测**　[自研镜像](../../experimental/auto-kernel/esp32/port/switch.c) 从模拟复位启动，CPU0 的 TG0/T0 分频 40、报警阈值 10000、自动重载。QEMU 的 MMIO 写入轨迹显示一次装载，39 次 IRQ19 二级中断、39 次计数快照与应答、38 次重新使能报警，最后一次应答才停表。低任务无主动让出，被高任务抢占 15 次。高转低 16 次，低任务原地继续 8 次。两个合成入口以外，38 次 `rfi 2` 返回后的 CPU0 首块全部匹配所选任务上次保存的 PC。r01 首次抢占保存低任务 `403787bd`，IRQ3 恢复同一地址。两任务栈、IRQ 栈、寄存器、哨兵与进度检查均通过。

- **临界区**　8 轮都在嵌套临界区内暂存消息 99，等真实报警挂起，内层退出保持 PS 等级 2。外层取回 99、登记接收等待并还原 PS，ISR 进入位置均在外层解锁窗口，队列为空、等待已生效。此处验证单个待处理中断，未验证屏蔽超过多个周期时的补偿。
- **消息与超时**　[检查器](../../experimental/auto-kernel/esp32/scripts/periodic.py) 分别核对每次 ISR 内生成函数的实际执行顺序和 UART。IRQ 2、12、22、32 先 tick 后发送，首次跨 65535 → 0。高任务收到 −3，迟到消息入队，填满后拒绝第三条，低任务按序取出。IRQ 7、17、27、37 先发送再 tick，高任务直接取得消息且队列无副本。每次等待仅唤醒一次。高任务登记睡眠后运行寄存器探针，换栈发生在中断退出，未实现同步软件让出。
- **负控**　屏蔽 IRQ、首次应答后漏开报警、内层过早解锁、IRQ7 颠倒竞争顺序分别触发 `FAIL IRQ`、`FAIL PERIOD`、`FAIL EARLY IRQ`、`FAIL RACE`。IRQ3 破坏低任务、IRQ15 破坏高任务保存的 a13，分别报 `FAIL CONTEXT LOW A13` 和 `FAIL CONTEXT HIGH A13`。留住原始 UART，在内存中单改 CPU0 返回入口、发送调用、提前停表三处轨迹，各自被拒绝。

**复跑**　按 [README](../../experimental/auto-kernel/esp32/README.md) 设置 Spark 环境，`OUT=$A/t04/periodic/verified`。执行 `bash scripts/prepare.sh "$OUT"`，再执行 `python3 -B scripts/verify.py "$OUT" r01`、相同命令换 `r02`，以及 `python3 -B scripts/verify.py "$OUT" r03 --icount-shift 4`。在该目录继续复验须用新轮次。每轮保存 `summary.json`、UART、QEMU 进程日志与执行轨迹。两次默认 shift 5 的自研串口输出一致；shift 4 改变了 23 个 IRQ 的 PC，39 帧各自的派发、tick、唤醒数、返回值和队列深度均一致。含上述三处轨迹负控的跨轮复核耗时 0.496 s，见 `crosscheck.json`。

**输入与边界**　沿用 Linux AArch64、IDF v5.5.2、Xtensa GCC 14.2.0 `-Og -mabi=call0`、QEMU esp_develop_9.2.2_20250817 和 Rust dev。auto-lang `7dccb8caa3e83a9369fe4687ed05681e8d044e80`，生成 C `f4698f1613c0` 与单发诊断一致。对照 / 自研 ELF 分别为 `4c466ee23033` / `80216c72409a`，自研镜像 `837fad12963e`，.text/.data/.bss 为 10460/880/18304 B。完整身份见 `prepared.json`、`generator/receipt.json`。虚拟时钟仅用于制造可重复的交错，不用于估计实机周期或延迟。`windows.json`、`board.json` 均为 NOT_RUN，0 例、未刷写。T-04 保留同板见证待验，T-03 原生、T-01 库存与设备、T-05 量测和 T-06 复审未在本轮签收。

**耗时与首败**　空目录制备 41.557487952 s，其中 IDF 6.964 s，发码器及发码 32.363 s。三轮专项各 16/16、无跳过。外部墙钟 2.853710665 / 2.864054628 / 4.144912405 s，身份检查 0.199379200 / 0.204411834 / 0.189893987 s。进程清理计入单例，未另跑统一回归或排队等待。迭代记录见 `$A/t04/periodic/build/`。其中 r02 开启全内存读跟踪，产生约 703 MiB 日志，15 个子检查通过但总计 11.311287013 s（外部 11.366 s），超时记失败。改为锁存计数、固件回读和 QEMU 写入轨迹核对，保留 39 次 IRQ 和全部样本，r03 降至 2.720 s，随后追加两端寄存器损坏分项。

| 检查 | r01 秒 | r02 秒 | r03 秒 |
|---|---:|---:|---:|
| B-config | 0.011473292 | 0.012668485 | 0.012311049 |
| H-i32 | 0.001500104 | 0.001789622 | 0.002022663 |
| N-return | 0.000583840 | 0.000590355 | 0.000798475 |
| H-replay | 0.002416223 | 0.003630896 | 0.001326189 |
| N-dispatch | 0.000398857 | 0.001666129 | 0.000633774 |
| L-closure | 0.013586768 | 0.013978170 | 0.014563367 |
| N-archive | 0.002192216 | 0.002059380 | 0.002097797 |
| N-abi | 0.000471109 | 0.000406164 | 0.000409842 |
| Q-base | 0.237851327 | 0.265474936 | 0.256628206 |
| Q-own | 0.656676873 | 0.643039624 | 1.078850088 |
| N-irq | 0.205440763 | 0.196722203 | 0.269675819 |
| N-period | 0.423569016 | 0.430932156 | 0.502655802 |
| N-critical | 0.176719967 | 0.178540685 | 0.330225674 |
| N-race | 0.274546638 | 0.276783972 | 0.467800822 |
| N-frame | 0.222912041 | 0.223228986 | 0.360602615 |
| N-frame-high | 0.354622928 | 0.351724809 | 0.599250936 |

### 2026-12-26 · Spark T-04 同步让出与补偿

`stage: work` · `PLAN-126 r1` · `status: executing` · `current_step: 1/6`。AC-04 的 Espressif QEMU 补验通过。沿用 §8 专用树和 `plan-126-dev`，从 `68faa42` 继续，提交 `ce06a6cca9f42512177d9d001774fa7f542da45e`。仅推实施分支，保留原 39 次定时中断和 8 轮抢占为 Q-periodic 回归。

**同步切换**　[主镜像](../../experimental/auto-kernel/esp32/port/blocking.c) 从 ROM 冷启。高任务提交接收等待或睡眠后，保持 PS 等级 2 直接调用 [os126_yield](../../experimental/auto-kernel/esp32/port/entry.S)，在 IRQ 栈由 Auto 选出下一任务。软件让出和硬件 IRQ 共用 128 B 帧及恢复入口。计时器启动前已完成 5 次切换，低任务发送 41，高任务收到后再次阻塞，低任务才从发送调用返回。嵌套发送 45 在最外层退出时切换，高任务随后睡眠。全程软件切换 10 次。CPU0 轨迹中 19 次 `rfi 2` 的下一执行块均匹配，其中 2 次是初始入口，17 次返回各任务最近保存的位置。r01 软件恢复地址为 `403787b8`，原返回地址、寄存器、PS、SP、本地值与栈哨兵检查通过。

**长临界区**　TG0/T0 分频 40，54 位自由计数，周期 240000 个计数。任务等待、发送和 IRQ 在锁内共用下一绝对边界，按锁存时间逐次调用生成的 `fn_tick`。6 次嵌套屏蔽分别在累计周期 3、7、10、12、16、18 之后解锁，内层退出时仍有中断挂起。另两次 IRQ 在低任务忙循环中到达原网格的第 13、19 期。8 次 IRQ、8 次应答，连同任务态结算共推进 19 tick。首次补 3 tick，跨 65535 → 0，睡眠仅唤醒一次。第 3 次 IRQ 到达前已由发送路径补至 10，该次只应答、重设闹钟和派发，未重复推进。

- 消息 42 在第 5 期先于截止点 6 交付，持锁至 7，接收方只取到一次。消息 43 在第 10 期到达，先结算截止点 9 的超时，等待返回 −3。队列随后依次读得 43 和空。
- 第 12 期仍阻塞，13 到期。第 16 期收到 44，重新等待至 19。旧截止点 17 未唤醒新等待，18 仍阻塞，19 准时超时。共 8 次阻塞、8 次唤醒，每次的返回值、队列深度和累计唤醒数均匹配。
- [校验器](../../experimental/auto-kernel/esp32/scripts/blocking.py) 逐段比对 UART、CPU0 实际执行块、IRQ 和 MMIO。跳过让出、破坏软件帧 a13、漏补、重复补、迟到发送抢在超时前分别命中 `FAIL NO YIELD`、`FAIL SOFT FRAME`、`FAIL TICK LOSS`、`FAIL TICK DUP`、`FAIL RACE`。另保持 UART 原样，在内存中分别将恢复改为从头启动、移除首次 tick 调用、将下一闹钟延后 1 个计数，三项轨迹篡改均被拒绝。跨轮语义和函数顺序一致，见 `crosscheck.json`，复核进程 0.424 s。

**复跑**　按 [README](../../experimental/auto-kernel/esp32/README.md) 设置环境，`A=/home/zpm/autostack/plan-artifacts/plan-126`，`OUT=$A/t04/sync/verified`。执行 `bash scripts/prepare.sh "$OUT"`，再执行 `python3 -B scripts/verify.py "$OUT" r01`、同命令换 `r02`、`python3 -B scripts/verify.py "$OUT" r03 --icount-shift 4`。周期回归与主镜像的实际 shift 前两轮为 5 和 7，第三轮为 4 和 6。每轮含 Linux 宿主、闭包、对照、自研与负控，均 22/22，无跳过。每轮目录留存 `summary.json`、UART、QEMU 进程日志及执行轨迹。继续复验须换新轮次。

**输入与边界**　Linux AArch64、IDF v5.5.2、Xtensa GCC 14.2.0 `-Og -mabi=call0`、QEMU esp_develop_9.2.2_20250817、Rust dev。auto-lang `1675ec11f6888258e429f03bea7b424b97291d2d`，生成 C `f4698f1613c0` 与上一轮一致。对照、主镜像、周期回归 ELF 分别为 `4c466ee23033`、`4a5521b4409a`、`510821132fbc`，主镜像 Flash `5313a5e7d372`，.text/.data/.bss 为 11248/1016/17760 B。详见 `prepared.json` 和 `generator/receipt.json`。CPU0 两静态任务，低任务常就绪。单次结算超过 64 tick 或连续 4 次未赶上重设边界会显式失败。未验硬件计数器回绕、任意长度屏蔽和实机时延。Windows 原生、ESP32-S3 同板抢占和量测均待验，`windows.json`、`board.json` 均为 NOT_RUN、0 例，未刷写。T-04 保留待验，未启动复审或合入。

**耗时与试跑**　空目录制备 48.890284667 s，其中 IDF 12.055 s、发码器及发码 33.380 s。三轮外部墙钟 2.345022433 / 2.738809931 / 4.594466748 s，身份检查 0.268649168 / 0.239142758 / 0.234735047 s。单例含进程清理，最多 3 个模拟器并行，耗时不可相加。未另跑统一回归或排队等待。试跑保留在 `$A/t04/sync/build/`。短周期时虚拟时钟越过目标窗口，触发 WINDOW。改用 240000 计数周期，并核对每次注入的实际计数与挂起位。另试 `-smp 1` 时模拟器异常退出，无串口证据。正式轮沿用 ESP32-S3 机型默认配置，仅 CPU0 执行自研任务。串行 r04 有 22 个子项通过，整组 11.841227306 s（外部 12.020 s）按超时记失败。独立只读镜像限量并行后，r05、r06 为 4.460 / 6.548 s，保留全部断言和 10 s 上限。

| 检查 | r01 秒 | r02 秒 | r03 秒 |
|---|---:|---:|---:|
| B-config | 0.013505786 | 0.012798853 | 0.016726031 |
| H-i32 | 0.002268183 | 0.003395434 | 0.006387954 |
| N-return | 0.000970371 | 0.000958067 | 0.001807029 |
| H-replay | 0.001635221 | 0.003148137 | 0.001490820 |
| N-dispatch | 0.000698690 | 0.001122531 | 0.002058502 |
| L-closure | 0.016116066 | 0.017024706 | 0.016403454 |
| N-archive | 0.002918601 | 0.002992761 | 0.002888360 |
| N-abi | 0.000443602 | 0.000443809 | 0.000427906 |
| Q-base | 0.278548140 | 0.424270427 | 0.490828599 |
| Q-own | 0.664464881 | 0.885568723 | 1.669378633 |
| N-yield | 0.149822464 | 0.181005907 | 0.278694125 |
| N-soft-frame | 0.178176962 | 0.169828641 | 0.212532636 |
| N-loss | 0.262612527 | 0.337506589 | 0.469516515 |
| N-double | 0.458390770 | 0.553298241 | 0.958952734 |
| N-stale | 0.451501613 | 0.584625900 | 1.242452725 |
| Q-periodic | 0.769539992 | 0.962482352 | 2.018517677 |
| N-irq | 0.298441452 | 0.329148946 | 0.455772420 |
| N-period | 0.533718022 | 0.682094166 | 0.725834317 |
| N-critical | 0.439970201 | 0.248839292 | 0.462009324 |
| N-race | 0.372122007 | 0.388217369 | 0.808281573 |
| N-frame | 0.242917317 | 0.292478955 | 0.649549229 |
| N-frame-high | 0.435218660 | 0.415201635 | 0.756763937 |

### 2026-12-26 · Spark T-04 有界分批追赶与硬件回绕

`stage: work` · `PLAN-126 r1` · `status: executing` · `current_step: 1/6`。AC-04 的 ESP32-S3 QEMU 补验通过。§8 专用树 `plan-126-dev` 从 `590707e` 继续，实施提交 `64916bae6f16e5c5025ea153dfbf529b9677609d`。本轮仅推实施分支，Windows 和真机继续待验。

**实现**　[移植层](../../experimental/auto-kernel/esp32/port/blocking.c) 保留第一个未结算的绝对边界。每次 IRQ 仅取一个结算快照，最多处理 64 tick。欠账未清则安排下一次 TG0/T0 报警并退出 IRQ。任务等待和发送先结算到各自的采样时刻。1～4 tick 沿用单步路径。更大跨度用[固定五步除余](../../experimental/auto-kernel/esp32/port/clock54.h)和 [Auto 的 advance](../../experimental/auto-kernel/core/kernel.at)，按时间顺序处理最多两个静态任务的截止点，再推进剩余时间。保留跨度低 16 位和是否满一圈，记录每次实际唤醒的逻辑时钟。修正低任务轮询空队列时结算出高任务超时、却可能延至下一 IRQ 才派发的问题。

**Espressif QEMU**　每个镜像从复位冷启，TG0/T0 装载一次，分频 40，周期 240000，初值置于 2⁵⁴ 附近。每组 3 次嵌套临界区均屏蔽 130 个周期。核对每次锁存计数的高低字、下一绝对边界、续补目标、唤醒时刻与次数、结果及 FIFO。用 [CPU0 执行轨迹](../../experimental/auto-kernel/esp32/scripts/blocking.py) 和[独立时间线](../../experimental/auto-kernel/esp32/scripts/batches.py)交叉复算。下表为自启动起的相对 tick。两组各 17 个 `rfi 2` 目标全部匹配两个初始入口和后续保存位置。

| 用例 | 硬件 IRQ 逐次结算 | 任务路径补偿 | 观测结果 |
|---|---|---|---|
| Q-batch | 64、64、2、1、1、64、0、64、0、1、1 | 两次发送各 66 | 11 IRQ / 11 ACK、5 次软件切换。初值距回绕 131.5 期。r01 第 4 次读数 `003fffff:fffe2c87`，跨零设置报警 `00000000:0001d4c0`，第 5 次读数 `00000000:0001d607`。唤醒在 129、132、262、392、394。 |
| Q-wrap | 64、0、1、1、64、0、64、0、1、1 | 一次轮询、两次发送各 66 | 10 IRQ / 10 ACK、6 次软件切换。初值距回绕 196.5 期。第二段屏蔽期间跨零，解锁先补至 196。第 197 期的超时发生在发送路径快进的第一步。唤醒在 129、132、197、392、394。 |

- 两组各累计 394 tick，5 次阻塞各唤醒一次。初始逻辑时钟 65534，跨 16 位零点。Q-wrap 首段 IRQ 退出后低任务轮询返回 −1，高任务已先恢复并再次阻塞。第 2 次 IRQ 应答时无需再补。
- 发送 71 在两组都落于第 262 期，分别与截止点同一期或已迟到 65 tick。高任务只收到一次 −3，随后读出一个 71，再读为空。第 392 期发送 72，直接交付，旧截止点 393 未唤醒新等待，394 才超时。两次发送后各有一次零推进的应答。Q-own 同步切换与 Q-periodic 的 39 次 IRQ 回归、FreeRTOS 对照及原有负控均保持通过。
- Linux H-replay 双跑，原 8 场景加 42 组全 32 槽单步对照、64/65/66 期发送、非法参数、4128 个宽除余样本与 30 组环形比较。覆盖整圈和 131073 tick 的快进。三轮语义轨迹一致。另对 r01 的内存副本逐一改动，单步替代一批、应答重复 tick、跨零报警高字错误、丢失未结算边界、轮询漏派发、唤醒拖到批尾、重复唤醒、漏唤醒及漏回绕共 9 项均被拒绝。跨轮核对外部耗时 1.130 s，逐项见 `crosscheck.json`。

**复验与身份**　按 [README](../../experimental/auto-kernel/esp32/README.md) 设置环境，`A=/home/zpm/autostack/plan-artifacts/plan-126`，`OUT=$A/t04/batches/verified`。空目录运行 `bash scripts/prepare.sh "$OUT"`，再执行 `python3 -B scripts/verify.py "$OUT" r01`、同命令换 `r02` 及 `python3 -B scripts/verify.py "$OUT" r03 --icount-shift 4`。新增两镜像的实际 shift 为 10 / 10 / 9。复跑时另用新轮次。每轮保留 `summary.json`、UART、执行轨迹和进程日志。

Linux AArch64、IDF v5.5.2、Xtensa GCC 14.2.0 `-Og -mabi=call0`、QEMU esp_develop_9.2.2_20250817、Rust dev。最终 auto-lang `92c13c0069ed999e10537c3bec48238b3f3b4273`，与试跑 `465368472a` 间的 crates 及 Cargo 清单和锁文件未变。原始生成 C `b97b864f33c7` 与试跑一致。对照、Q-own、Q-batch、Q-wrap 的 ELF 分别为 `4c466ee23033`、`762f0ae03a65`、`d58be3429e0d`、`e84066d9ed88`，后两组 Flash 分别为 `5bc416d4b274`、`bb2ab2b71119`。完整身份见 `prepared.json`、`generator/receipt.json`。

**边界**　时间差要求距上次已结算边界小于半个 54 位计数周期（2⁵³ 个计数）。未覆盖任意时长屏蔽或连续 4 次报警重设均错过目标。锁存值来自固件，QEMU 轨迹独立验证寄存器写和控制流。两种续补延迟为 1/10 与 1/3 期，用于验证不同的中断与任务交错，不用于推算实机时延。Windows 原生和真机抢占、量测均为 NOT_RUN、0 例，未刷写，见 `windows.json`、`board.json`。T-04 仍待同板见证，未复审或合入。

**耗时与试跑**　制备 33.645813201 s，其中 IDF 5.694 s，发码器及发码 24.684 s。三轮均 24/24，无跳过，外部墙钟 3.029423386 / 3.040940639 / 5.037112296 s，身份检查 0.227259279 / 0.227045780 / 0.234396471 s。单例含清理，最多 3 个模拟器并行，未单列进程清理，未另跑统一回归或排队等待。源身份与 README 链接检查 0.236602897 s。

试跑在 `$A/t04/batches/`。初次发码遇到保留字 `shared`，更名后通过。计数探针在 `probe/`，正式长场景前的 `build/q01` 用 shift 8 时 3.01684 s 未收到末标，q02 的 shift 11 被模拟器拒绝。保留所有样本、3 s 末标和 10 s 整组上限，选用支持的 10 和 9。补充轮询验证时 r05 的 Q-wrap 出现 POLL DISPATCH，23/24，外部 4.116 s。q04～q06 看到续补早至抢在轮询返回之前或过晚进入下一周期。将轮询放在首批与续补之间，分别设置两组的续补延迟并核对实际调用顺序。r07、r08 各 24/24，外部 3.395 / 4.987 s，随后提交并重新制备。

| 检查 | r01 秒 | r02 秒 | r03 秒 |
|---|---:|---:|---:|
| B-config | 0.013406983 | 0.012216171 | 0.011955647 |
| H-i32 | 0.001512004 | 0.001700085 | 0.001261735 |
| N-return | 0.000550513 | 0.000571519 | 0.000319778 |
| H-replay | 0.019755457 | 0.019670471 | 0.030812727 |
| N-dispatch | 0.000651344 | 0.001752910 | 0.000631434 |
| L-closure | 0.016840459 | 0.016457528 | 0.016587532 |
| N-archive | 0.002853109 | 0.002727067 | 0.002834888 |
| N-abi | 0.000425015 | 0.000417016 | 0.000427807 |
| Q-batch | 1.446335330 | 1.434391674 | 2.691217665 |
| Q-wrap | 1.558188563 | 1.522336390 | 2.960115095 |
| Q-base | 0.242303260 | 0.252159177 | 0.242932671 |
| Q-own | 0.605475545 | 0.632412283 | 1.045633971 |
| N-yield | 0.120495103 | 0.120596776 | 0.156548266 |
| N-soft-frame | 0.152339191 | 0.124613007 | 0.162373375 |
| N-loss | 0.224832892 | 0.298714475 | 0.321104178 |
| N-double | 0.455858613 | 0.400910307 | 0.850814721 |
| N-stale | 0.394947815 | 0.473124376 | 0.734329735 |
| Q-periodic | 0.657381495 | 0.664091266 | 1.187584281 |
| N-irq | 0.236656521 | 0.193678357 | 0.339290901 |
| N-period | 0.422482730 | 0.392116936 | 0.761569731 |
| N-critical | 0.252616803 | 0.223863327 | 0.590385015 |
| N-race | 0.282452593 | 0.255659801 | 0.578241690 |
| N-frame | 0.255918597 | 0.242113704 | 0.444990363 |
| N-frame-high | 0.393542824 | 0.379785422 | 0.609256814 |

### 2026-12-26 · Spark RISC-V 工具链与 M5Stack Tab5（ESP32-P4 + C6）扩展

`stage: work` · `PLAN-126 r1` · `status: executing` · `current_step: 1/6`。用户确认当前库存实物为 **M5Stack Tab5**（`ESP32-P4NRW32` 主控 16 MiB Flash / 32 MiB PSRAM / 5" 1280×720 MIPI-DSI 触控屏 + `ESP32-C6-MINI-1U` 无线协处理器，USB Type-C 支持 ESP-IDF 烧录与调试），同时要求保留 **ESP32-S3** 支持。

- **Linux ARM64 工具链就绪**：在 Spark `/home/zpm/autostack/plan-artifacts/plan-126/tools/` 按 ESP-IDF v5.5.2 `tools.json` SHA-256 校验安装 `riscv32-esp-elf` (`esp-14.2.0_20251107`)、`riscv32-esp-elf-gdb` (`16.3_20250913`)、`openocd-esp32` (`v0.12.0-esp32-20250707`) 与 `qemu-system-riscv32` (`esp_develop_9.2.2_20250817`)，并在 `sdk/activate-local.sh` 中统一激活 Xtensa 与 RISC-V 双架构工具链及 `ESP_ROM_ELF_DIR`。
- **多目标基线与架构移植**：新增 [baseline/tab5.json](../../experimental/auto-kernel/esp32/baseline/tab5.json)、[baseline/build_target.sh](../../experimental/auto-kernel/esp32/baseline/build_target.sh) 与 `esp32p4`/`esp32c6`/`esp32c3` 单核 FreeRTOS 配置；新增 [port/riscv32/](../../experimental/auto-kernel/esp32/port/riscv32/)（144 B RV32 整数帧、`mret` 恢复、按芯片适配 C3 INTC / C6 PLIC / P4 CLIC 阈值屏蔽与安全 RAM 链接脚本，禁用任务硬浮点 ABI），与 Xtensa 共用同一份 [kernel.at](../../experimental/auto-kernel/core/kernel.at) 生成物 `generated.c` (`b97b864f33c7`)。
- **双架构复验结果**：
  - **Tab5 P4+C6 & RV32 QEMU (C3)**（`OUT=$A/rv32/verified`，`scripts/prepare_rv32.sh` + `scripts/verify_rv32.py`）：`r01` **22/22 PASS**（1.021 s），`r02 --icount-shift 4` **22/22 PASS**（1.345 s）。涵盖 P4（360 MHz / 16 MiB / bootloader `0x2000`，`own.elf` `134691668039`，.text/.data/.bss 12152/1072/17760 B）、C6（160 MHz / 4 MiB，`own.elf` `660328449f1f`，12136/1072/17760 B）与 C3（`own.elf` `041de5275480`）的 FreeRTOS 基线、闭环链接与负控（拒绝 `ilp32f` 硬浮点对象与归档注入 `vTaskStartScheduler`），以及 `qemu-system-riscv32` (`esp32c3`) 上的 FreeRTOS 冷启对照、自研同步让出/长临界区补偿/130 周期分批追赶/54 位回绕和 7 项运行时负控。
  - **ESP32-S3 (Xtensa) 保留回归**（`OUT=$A/s3-regression/verified`，`scripts/prepare.sh` + `scripts/verify.py`）：`r01` **24/24 PASS**（3.173 s），`r02 --icount-shift 4` **24/24 PASS**（4.630 s），自研 `own.elf`/`batch.elf`/`wrap.elf` 摘要（`762f0ae03a65` / `d58be3429e0d` / `e84066d9ed88`）逐字节不变。
- **边界与下一步**：官方 `qemu-system-riscv32` 仅提供 `esp32c3` 机型，P4/C6 的运行态与 MIPI-DSI 屏/触控/LVGL（后续计划经 `a2c` 生成 LVGL 代码）及实机量测待接入 Tab5 USB-C 后在真机验证。

### 2026-12-27 · M-03/M-04 仿真切片与 OS126-A2C 工具侧去债

`stage: work` · `PLAN-126 r1` · `status: executing` · `current_step: 1/6`。完成 [MCU RTOS 与 LVGL 路线](../roadmaps/autoos-mcu-rtos-lvgl.md) 的 M-03（同源应用与 `OS126-A2C` 工具侧去债）及 M-04 宿主仿真段：

- **M-03/M-04 同源应用与 LVGL v9.2.2 仿真（`60655d7`）**：新增 [core/app_shell.at](../../experimental/auto-kernel/core/app_shell.at)（8 槽 FIFO、`app_next_deadline` 休眠定时、启动/调节/熄屏状态机与带校验和的 4 字固定记录设置）与 [ui/](../../experimental/auto-kernel/esp32/ui/) 下的纯 C 无 FreeRTOS LVGL v9.2.2 适配器与 1280×720 宿主仿真器，自动验证触控切页/调亮度/切主题/写入持久化/冷启回读/单比特损坏回退、100 次 Light-sleep 唤醒、丢事件负控，以及 P4/C6 裸机 `ilp32` 交叉编译。
- **OS126-A2C 工具侧闭环（`auto-lang` `6857e0fbb0`）**：修复 `crates/a2x-c/src/runtime.rs` 与 `foreign.rs`，使 `a2x_c_runtime.h`（`75a9e394c6b7`）与 `foreign_imports.h`（`618765f2d13d`）原生通过 Host GCC、Xtensa GCC 14.2.0 与 RISC-V GCC 14.2.0 的 `-std=c11 -ffreestanding -Wall -Werror`（`ace-a2x-c` 19/19 通过）。`auto-os` 删除 `port/compat/intrin.h` 并在三个 `prepare*.sh` 中固化 `-Werror` 门禁。
- **去债后三套全绿复验**（`A=/home/zpm/autostack/plan-artifacts/plan-126/out/`）：
  - **ESP32-S3 Xtensa**（`a2c-s3-r01`）：`r01` **24/24 PASS**（3.039 s），`r02 --icount-shift 4` **24/24 PASS**（4.808 s）。
  - **Tab5 P4/C6 & C3 RV32 QEMU**（`a2c-rv32-r01`）：`r01` **22/22 PASS**（0.999 s），`r02 --icount-shift 4` **22/22 PASS**（1.421 s）。
  - **Tab5 LVGL v9.2.2 仿真 + P4/C6 交叉编译**（`a2c-ui-r01`）：`r01` **PASS**（0.293 s，4 帧 1280×720、100 次唤醒、丢事件负控与 6 个 `ilp32` 目标文件全部通过）。
  - 生成 C 逻辑体（内核 `b97b864f33c7` / 应用 `562e957d6fc8`）逐字节不变；[OS126-A2C](DEBTS.md#os126-a2c) 仅保留 Windows 原生与实物板平台缺口。

### 2026-12-27 · M-05 `a2lvgl` 编译器后端与 Tab5 声明式 UI 自动生成闭环

`stage: work` · `PLAN-126 r1` · `status: executing` · `current_step: 1/6`。推进 [MCU RTOS 与 LVGL 路线](../roadmaps/autoos-mcu-rtos-lvgl.md#m-05) M-05，用编译器输出完全替换手写 LVGL 控件树：

- **`auto-ui` 编译器后端（分支 `plan-126-a2lvgl` `2757d6a7`）**：新增 `crates/auto-ui-compiler/src/ui_gen/lvgl/{mod,expr,style}.rs` 与 `src/bin/a2lvgl.rs`，支持将 AURA `widget`（`screen` / `col` / `row` / `card` / `text` / `button` / `progress` / `slider` / `switch`、`style` recipe、深浅色条件样式、f-string 插值与多屏切换）编译为静态零重建 LVGL v9 C11（`struct <Name>Ui` + 精确 `DIRTY_*` 掩码 + 整数事件回调）。`tests/a2lvgl.rs` **4/4 PASS**，`auto-ui-compiler --lib` **1,231/1,231 PASS**。
- **Tab5 声明式 UI 接入**：新增 [core/tab5_ui.at](../../experimental/auto-kernel/core/tab5_ui.at)，由 [prepare_app.py](../../experimental/auto-kernel/esp32/ui/generator/prepare_app.py) 调用 `a2lvgl`（耗时 0.312 s）无修改发射 `tab5_ui_gen.h`（`73ea02a72845`）与 `tab5_ui_gen.c`（`7ef868037746`）；[tab5_ui.c](../../experimental/auto-kernel/esp32/ui/tab5_ui.c) 缩减为纯状态桥接层（`_Static_assert` 校验事件枚举与 `app_shell.at` 对齐，零手写 LVGL 控件代码）。
- **验证证据（`OUT=$A/out/a2lvgl-ui-r01`）**：
  - 严格 `-std=c11 -ffreestanding -Wall -Werror` 检查：`tab5_ui_gen.c` 零告警通过 Host GCC、Xtensa ESP32-S3 GCC 14.2.0 与 RISC-V ESP32-P4/C6 GCC 14.2.0。
  - `verify_ui.py r01`：**PASS**（0.335 s，4 帧 1280×720 PNG 视觉复核清晰无溢出、100 次 Light-sleep 唤醒、冷启 NVRAM 恢复、单比特损坏回退、丢事件负控及 8 个 P4/C6 `ilp32` 软浮点目标文件全绿）。
- **M-05 Wave 2 第二类 20 族 LVGL 控件补齐与 Widgets Gallery 闭环**：在 `auto-ui`（`plan-126-a2lvgl`）补齐 `checkbox`、`input`/`textarea`、`select`/`dropdown`、`roller`、`tabs`/`tab`、`list`/`list-item`、`scroll`、`grid`、`separator`/`spacer`、`badge`/`avatar`/`icon`、`dialog`/`modal`/`toast`、`table`、`calendar`、`chart`（line/bar/scatter）、`arc`/`gauge`/`spinner`、`radio-group`/`toggle-group`、`accordion`（`tests/a2lvgl.rs` **6/6 PASS**）；在 `auto-os` 新增 [core/widgets_gallery.at](../../experimental/auto-kernel/core/widgets_gallery.at) 与 [prepare_gallery.sh](../../experimental/auto-kernel/esp32/scripts/prepare_gallery.sh) / [verify_gallery.py](../../experimental/auto-kernel/esp32/scripts/verify_gallery.py)，1280×720 LVGL v9.2.2 仿真 **PASS**（0.204 s，4 帧 PNG 视觉复核无截断/溢出，`lv_mem` 53.6 KiB，碎片率 1%），生成物通过 Host / Xtensa S3 / RISC-V P4 & C6 `-std=c11 -ffreestanding -Wall -Werror`（P4/C6 `widgets_gallery_gen.o` 21,082 B `.text`、0 B `.data/.bss`），且原 Tab5 应用复验（`a2lvgl-ui-r02`）逐像素不变。

## 10. 待澄清事项

- **T-01 板级负责人**以库存板、量测设备和基线测点为依据固定板号、预算及实验模式。Light-sleep 首期指定 RTC 定时唤醒，触摸只验活动与恢复后的交互。
- **T-02 工具／移植负责人**用最小片段证明 Xtensa 链接能力和独立入口。若失败，给出缺失的 Auto 构造、符号或板级依赖，以及关联修复的关闭条件。
- **T-03 UI 负责人**：2026-12-27 已裁定嵌入式图形先走 **AURA / `a2c` + LVGL v9** 路线（见 [设计 06 §4.3](../design/06-low-power-devices-and-kernel-roadmap.md#43-自研-mcu-rtos-架构裁定与候选里程碑) 与 [MCU RTOS 与 LVGL 路线](../roadmaps/autoos-mcu-rtos-lvgl.md)）。首期先以薄 C LVGL v9 适配器在宿主仿真与 Tab5 上闭合应用和休眠验收（M-04），`a2lvgl` 编译器后端在 M-05 独立立项并替换手写适配层。
