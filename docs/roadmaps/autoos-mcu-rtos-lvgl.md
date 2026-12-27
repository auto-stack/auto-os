# AutoOS MCU RTOS 与 LVGL 演进路线

2026-12-27 · [设计 06 §3～§4](../design/06-low-power-devices-and-kernel-roadmap.md#43-自研-mcu-rtos-架构裁定与候选里程碑) · [AutoUI 系统设计](../../../auto-lang/docs/design/08-ui-systems.md) · [a2c + LVGL 架构分析](../../../auto-lang/docs/design/raw/a2c-lvgl-analysis.md)

**路线定案：M5Stack Tab5（ESP32-P4 + ESP32-C6，RISC-V 32 位）为首期真机主目标，保留 ESP32-S3（Xtensa）；嵌入式图形采用 AURA / `a2c` + LVGL v9 路线（静态控件树 + 脏位增量更新 + 单 UI 任务有界事件队列）。**

## 交付总览

| 阶段 | 交付范围 | 责任仓 | 依赖 / 并行关系 | 当前状态 |
|---|---|---|---|---|
| [M-01](#m-01) | 双架构 RTOS 核心、a2c 闭环与 QEMU 抢占（S3 24/24 + Tab5 P4/C6/C3 RV32 22/22） | `auto-os` | 独立基线 | [PLAN-126](../plans/126-esp32-rtos-phase1.md) T-01～04 QEMU 已绿，待真机收口 |
| [M-02](#m-02) | M5Stack Tab5（ESP32-P4）USB-C 真机冷启、CLIC 抢占与 360 MHz 对齐 | `auto-os` | 依赖 M-01 + Tab5 实物接入 | 待真机执行（PLAN-126 T-01/T-04 真机段） |
| [M-03](#m-03) | 内核服务扩展（多静态任务 / `next_deadline` 休眠 / 同源应用与设置）+ `a2c` 裸机去债（OS126-A2C） | `auto-os`、`auto-lang` | **可与 M-02 并行**，不依赖真机 | **已闭环（仿真与工具侧）**：`core/app_shell.at` 同源应用/8 槽 FIFO/`app_next_deadline`/固定记录设置已完成；`auto-lang` `6857e0fbb0` 修复 freestanding 生成头，移除 `port/compat/intrin.h` 并通过三套 `-Werror` 全绿回归 |
| [M-04](#m-04) | LVGL v9 接入：Linux 软件帧缓冲闭环仿真 → Tab5 720P MIPI-DSI + PPA + 触控 + Light-sleep | `auto-os` | 仿真段依赖 M-03；真机段依赖 M-02 + M-03 | **仿真段已绿**：LVGL v9.2.2 1280×720 触控/持久化/100 次休眠唤醒 + P4/C6 交叉编译已通过；待 Tab5 真机 MIPI-DSI 接入 |
| [M-05](#m-05) | `a2lvgl` 编译器后端（AURA → 静态 LVGL C 树 + dirty bitmask + 事件队列桥接） | `auto-ui`、`auto-lang` | 依赖 M-03 的 `a2c` 合同；**可与 M-04 并行起步** | **原型已闭环（仿真与交叉编译全绿）**：`auto-ui-compiler::ui_gen::lvgl` + `a2lvgl` CLI 已落地，`core/tab5_ui.at` 全自动生成 Tab5 3 屏 UI 并替换手写 LVGL 树，待 Tab5 真机联调 |
| [M-06](#m-06) | Tab5 双芯片协作（P4 + C6 SDIO 无线）、小桌面外壳与按需极简自研渲染器评估 | `auto-os`、`auto-ui` | 依赖 M-04、M-05 | 候选 |

> 候选阶段（M-05、M-06）暂不预分配全局 Plan 编号；跨仓改动由各责任仓独立立项并在接口层冻结产物摘要对接。

---

<a id="m-01"></a>

## M-01 · 双架构 RTOS 核心与 QEMU 抢占基线（进行中）

- **已交付证据（`plan-126-dev` `f19d1d9`）**：
  - Spark Linux ARM64 完整配置 ESP-IDF v5.5.2 双工具链（`xtensa-esp-elf` + `riscv32-esp-elf` + `gdb` + `openocd` + 双架构 QEMU）。
  - 共用同一份 `experimental/auto-kernel/core/kernel.at` 与 `a2c` 生成物 `generated.c` (`b97b864f33c7`)。
  - **ESP32-S3（Xtensa）**：`scripts/prepare.sh` + `scripts/verify.py` 两轮 **24/24 PASS**（含 39 次周期中断、同步让出、130 周期分批追赶、54 位回绕及 11 项负控）。
  - **Tab5 (ESP32-P4 + C6) & RV32 QEMU (ESP32-C3)**：`scripts/prepare_rv32.sh` + `scripts/verify_rv32.py` 两轮 **22/22 PASS**（含 P4/C6/C3 FreeRTOS 单核基线、裸机软浮点闭环审计、归档与 `ilp32f` 硬浮点负控，以及 `qemu-system-riscv32` 冷启、抢占、同步让出、54 位回绕和 7 项运行时负控）。
- **退出条件**：保持双架构回归持续全绿；随 M-02 真机首刷闭合 PLAN-126 T-01/T-04。

<a id="m-02"></a>

## M-02 · M5Stack Tab5（ESP32-P4）真机冷启与抢占见证

- **交付内容**：
  - 通过 USB-C 将 Tab5 接入 Spark Linux（确认 `/dev/ttyACM*` 与 `dialout` 权限），核验实际芯片修订版（rev1 / rev3）、16 MiB Flash、屏幕驱动版本（ILI9881C+GT911 或 ST7123/ST7121）并回填 `baseline/tab5.json`。
  - 先后刷写已构建好的 `baseline/esp32p4/flash.bin`（FreeRTOS 单核对照）和 `port/esp32p4/own.bin`（偏移 `0x2000`，自研裸机 CLIC 抢占镜像），核对串口冷启标记、ELF SHA-256 与 TG0/T0 抢占恢复。
  - 将自研镜像 CPU 时钟对齐至 360 MHz（与对照基线一致），完成至少 10,000 次定时器唤醒采样与基线指标对比。
- **退出条件**：Tab5 真机双镜像冷启与抢占全部通过，无异常复位或栈哨兵破坏，关闭 PLAN-126 AC-01 与 AC-04 真机段。

<a id="m-03"></a>

## M-03 · 内核服务扩展与 `a2c` 裸机去债（仿真与工具侧已闭环）

- **已交付证据（2026-12-27）**：
  1. **Auto 内核与同源应用切片（`auto-os` `60655d7`）**：
     - 完成 [core/app_shell.at](../../experimental/auto-kernel/core/app_shell.at)：支持 8 槽静态有界 FIFO（`event_id + payload`）、`app_next_deadline()` 休眠定时查询、首期同源应用状态机（启动页 / 亮度与主题调节 / 熄屏定时唤醒）及带校验和与单比特损坏回退的 4 字固定记录持久化。
  2. **`a2c` 裸机生成头清理（`auto-lang` `6857e0fbb0`，闭合 [OS126-A2C](../plans/DEBTS.md#os126-a2c) 工具侧）**：
     - 修复 `auto-lang/crates/a2x-c/src/runtime.rs` 与 `foreign.rs`：`<intrin.h>` 与 `_mul128`/`_umul128` 限 `_MSC_VER`，GCC/Clang 使用 `__builtin_mul_overflow` 并提供 C11 回退；`i64::MIN` 改发 `INT64_MIN`；裸机不引入 `<stdio.h>` 与 `<pthread.h>`。
     - `auto-os` 删除 `port/compat/intrin.h`，并在 `prepare.sh` / `prepare_rv32.sh` / `prepare_ui.sh` 接入严格 `-std=c11 -ffreestanding -Werror` 门禁，S3 (24/24)、RV32 (22/22) 与 Tab5 UI LVGL v9 全部通过。
- **退出条件**：已满足仿真与工具侧全部退出条件；后续按 M-04 真机段与 M-05（`a2lvgl`）演进。

<a id="m-04"></a>

## M-04 · LVGL v9 接入与 Tab5 720P 显示/触控/休眠闭环

- **交付内容**：
  - 冻结 **LVGL v9.2.2** 源码，保持纯 C、无 FreeRTOS 依赖，严格运行于单一 UI 任务，通过 M-03 的有界 FIFO 与其他任务/中断通信。
  - **第一段（宿主仿真，无真机可先完成）**：在 Linux（及 Windows 原生，按 AC-03 范围）接入 LVGL 软件帧缓冲/SDL 与模拟指针事件，跑通“启动页 → 触摸调整 → 写入固定记录 → 重开读回 → 熄屏定时唤醒”全链路自动化验证。
  - **第二段（Tab5 真机）**：对接 Tab5 5" 1280×720 MIPI-DSI 面板驱动、触控 I²C 驱动与 ESP32-P4 PPA 硬件 2D 加速（`LV_USE_PPA`）；在非实时窗口验证 Flash 固定记录持久化；实现熄屏后 RTC 定时 Light-sleep 与 ≥100 次睡眠唤醒循环，输出双镜像 Flash/RAM/延迟/功耗对比报告。
- **退出条件**：宿主仿真与 Tab5 真机应用闭环、100 次睡眠循环及独立复审通过，沉淀 `docs/specs/kernel/esp32-rtos-phase1.md`（SD-01）并归档 PLAN-126。

<a id="m-05"></a>

## M-05 · `a2lvgl` 编译器后端（AURA → 静态 LVGL C，原型仿真已闭环）

- **已交付证据（2026-12-27）**：
  - **`auto-ui`（分支 `plan-126-a2lvgl`）**：在 `crates/auto-ui-compiler/src/ui_gen/lvgl/{mod,expr,style,widgets}.rs` 实现 `LvglGenerator`（`BackendGenerator` + `generate_split`）与独立 `a2lvgl` CLI（`src/bin/a2lvgl.rs`）：
    - **首期 + 第二类 20 族控件全覆盖**：`screen` / `col` / `row` / `card` / `center` / `grid`（`LV_LAYOUT_GRID`）/ `scroll`、`text`（含 f-string 与 `text-wrap`）/ `icon`（`LV_SYMBOL_*`）/ `badge` / `avatar` / `separator` / `spacer`、`button` / `checkbox` / `switch` / `slider` / `progress` / `arc` / `spinner`、`input` / `textarea` / `select` / `dropdown` / `roller`、`radio-group` / `toggle-group`、`tabs`（`lv_tabview`）/ `list` / `accordion`、`table` / `calendar` / `chart`（`line`/`bar`/`scatter`）、`dialog` / `modal` / `toast`（浮动零重建浮层）、`style` recipe 与条件深/浅色样式。
    - **静态零重建更新**：编译生成固定 `struct <Name>Ui` 句柄表与编译期精确依赖位掩码 `DIRTY_*`，`<prefix>_apply_dirty()` 原地增量更新，零 `malloc`、零 `lv_obj_clean`、零 `<stdio.h>` / FreeRTOS 依赖。
    - **整数事件桥接**：`msg { ... }` 变体自动生成 `1..=N` 枚举并通过统一回调 `emit_event(event_id, arg, ctx)` 与 `.rodata` 事件-参数对表投递至 `a2c` 有界 FIFO。
    - **编译器回归**：`tests/a2lvgl.rs` **6/6 PASS**（含确定性双跑断言），`auto-ui-compiler --lib` **1,231/1,231 PASS**。
  - **`auto-os`（`plan-126-dev`）**：
    - Tab5 应用：声明式 [core/tab5_ui.at](../../experimental/auto-kernel/core/tab5_ui.at) 自动发射 `tab5_ui_gen.{h,c}` 替换手写 [tab5_ui.c](../../experimental/auto-kernel/esp32/ui/tab5_ui.c)（`_Static_assert` 校验事件对齐）。
    - **Widgets Gallery**：新增 [core/widgets_gallery.at](../../experimental/auto-kernel/core/widgets_gallery.at) + [prepare_gallery.sh](../../experimental/auto-kernel/esp32/scripts/prepare_gallery.sh) + [verify_gallery.py](../../experimental/auto-kernel/esp32/scripts/verify_gallery.py)，在 1280×720 LVGL v9.2.2 模拟器中一次跑通全部 20 族控件交互、4 帧视觉核验与 P4/C6/S3 `-Wall -Werror` 检查（P4/C6 编译仅 21 KiB `.text`、运行时 `lv_mem` 53.6 KiB、碎片率 1%）。
- **剩余退出条件**：接入 Tab5 真机完成 M-04 MIPI-DSI 屏触实机验收，并与 `a2vue` / `a2rust` 交互语义对照收口。

<a id="m-06"></a>

## M-06 · Tab5 双芯片协作与远期渲染扩展（候选）

- **交付方向**：
  - 利用 Tab5 板载 **ESP32-C6-MINI-1U**（SDIO 互联）承接 Wi-Fi 6 / BLE / 传感器与低功耗唤醒，主控 ESP32-P4 聚焦界面与应用调度。
  - 在 Tab5 上演进多页面/小应用切换外壳（Launcher + Settings + 首批轻量 AutoUI 应用）。
  - 若后续扩展至 <64 KiB RAM 的超小 MCU 或需要与桌面 RQHost DrawList 协议统一，再在 AURA 下新增极简自研渲染后端（`a2draw`），上层 AutoUI 应用源码保持不变。
