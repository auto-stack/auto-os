# ESP32 单核 RTOS 诊断（M5Stack Tab5 P4+C6 / RV32 与 ESP32-S3）

[PLAN-126](../../../docs/plans/126-esp32-rtos-phase1.md) 的 T-01～04 入口。当前同时维护两套硬件架构，共用同一份 [Auto 核心](../core/kernel.at) 与 `a2c` 生成物 `generated.c`：

- **M5Stack Tab5（主目标，RISC-V 32 位）**：主控 **ESP32-P4**（`ESP32-P4NRW32`，16 MiB Flash / 32 MiB PSRAM / 5" 1280×720 MIPI-DSI 触控屏）+ 无线协处理器 **ESP32-C6**（`ESP32-C6-MINI-1U`，SDIO 互联），配置见 [baseline/tab5.json](baseline/tab5.json)。Spark Linux ARM64 已配置完整 `riscv32-esp-elf` / `gdb` / `openocd` / `qemu-system-riscv32` 工具链。因官方 QEMU RV32 目前仅支持 `esp32c3` 机型，RISC-V 运行态仿真在 `esp32c3` 上完成冷启动、抢占、同步让出、分批追赶与 54 位回绕验证，同时对 `esp32p4` 与 `esp32c6` 完成 FreeRTOS 单核基线、裸机自研 ELF/ROM 镜像及闭环链接审计。
- **ESP32-S3（保留，Xtensa LX7）**：配置见 [baseline/target.json](baseline/target.json)，保留全部 24 项 Linux 宿主、闭环链接与 `qemu-system-xtensa` 验证。

## 目标与工具

| 依赖 | Spark Linux ARM64 复建输入 |
|---|---|
| ESP-IDF | [v5.5.2](https://github.com/espressif/esp-idf/releases/tag/v5.5.2) · `30aaf64524299d3bde422ca9a2848090d1bc5d0f`，包含子模块 |
| RISC-V 工具链（Tab5 P4+C6 / C3） | `riscv32-esp-elf` `esp-14.2.0_20251107`、`riscv32-esp-elf-gdb` `16.3_20250913`、`openocd-esp32` `v0.12.0-esp32-20250707`、`qemu-system-riscv32` `esp_develop_9.2.2_20250817`（`esp32c3-rom.bin`） |
| Xtensa 工具链（保留 S3） | `xtensa-esp-elf` `esp-14.2.0_20251107`、`qemu-system-xtensa` `esp_develop_9.2.2_20250817`（`esp32s3_rev0_rom.bin`） |
| 构建宿主 | Linux AArch64，GCC 13.3，Python 3.12，ESP-IDF Python 环境含 pyelftools 0.33、esptool 4.14.0，CMake 3.28、Ninja 1.13.2 |
| Auto → C | 共用 [优先级选择](port/generator/choose.at)、[内核主体](../core/kernel.at) 和 [外部发码器](port/generator/emit.rs)，两端生成同一份 `generated.c`，不改语言仓。 |

## 准备与复验

在本目录执行。`activate-local.sh` 已统一导出 ESP-IDF v5.5.2、Xtensa 与 RISC-V 编译器、GDB、OpenOCD、双架构 QEMU、ROM ELF 路径与 `LD_LIBRARY_PATH`：

```bash
A=/home/zpm/autostack/plan-artifacts/plan-126
source "$A/sdk/activate-local.sh"
export AUTO_LANG_ROOT=/home/zpm/autostack/auto-lang
```

### 1. M5Stack Tab5（ESP32-P4 + ESP32-C6）与 RISC-V QEMU（ESP32-C3）

```bash
OUT_RV="$A/rv32/rebuild-01"
bash scripts/prepare_rv32.sh "$OUT_RV"
python3 -B scripts/verify_rv32.py "$OUT_RV" r01
python3 -B scripts/verify_rv32.py "$OUT_RV" r02 --icount-shift 4
```

- 覆盖 22 项检查：`B-{p4,c6,c3}-config`（三目标单核 FreeRTOS 基线与合并镜像，含 P4 的 `0x2000` bootloader 偏移与 16 MiB Flash）、`L-{p4,c6,c3}-closure` 与 `N-*-archive` / `N-*-abi`（RV32 `ilp32` 软浮点闭环审计，拒绝硬浮点 `ilp32f` 与归档注入的 `vTaskStartScheduler`）、`Q-base-c3` / `Q-own-c3` / `Q-batch-c3` / `Q-wrap-c3`（`qemu-system-riscv32` 冷启、TG0/T0 抢占、同步让出、130 周期分批追赶与 54 位计数器回绕）以及 7 项运行时负控（`N-irq-c3`、`N-yield-c3`、`N-soft-frame-c3`、`N-frame-c3`、`N-loss-c3`、`N-double-c3`、`N-stale-c3`）。
- 移植层位于 [port/riscv32/](port/riscv32/)：`soc.h` 按芯片分别对接 C3 INTC、C6 PLIC 与 P4 CLIC 阈值屏蔽；`entry.S` 使用 144 B RV32 上下文帧与 `mret` 统一切换；`boot_{p4,c6,c3}.ld` 避开各芯片 ROM 共享缓冲区并将 `os126_elf_hash` 置于镜像偏移 `0x20`。

### 2. Tab5 同源 Auto 应用与 LVGL v9.2.2 全栈验证（M-03 ～ M-05）

使用官方 LVGL v9.2.2（`LV_USE_OS = LV_OS_NONE`，零 FreeRTOS 依赖）与 `a2lvgl` 声明式编译器，已打通从官方单组件 Demo、6 应用桌面套件到 **AutoOS 内核 (`kernel.at`) + LVGL 多任务融合** 及 **M5Stack Tab5 实板可烧录固件** 的完整链路：

- **M-03 / M-04 基础仿真**（[app_shell.at](../core/app_shell.at) + [tab5_ui.c](ui/tab5_ui.c)）：
  ```bash
  bash scripts/prepare_ui.sh "$A/ui/verified" && python3 -B scripts/verify_ui.py "$A/ui/verified" r01
  ```
- **路线 1：官方 8 个无修改 AutoUI Demo（`001-helloworld` ～ `008-pricing-table`）**：
  ```bash
  bash scripts/prepare_demos.sh "$A/out/a2lvgl-demos" && python3 -B scripts/verify_demos.py "$A/out/a2lvgl-demos"
  ```
- **路线 2：Tab5 6 应用声明式套件（[tab5_suite.at](../core/tab5_suite.at)）+ 原生 X11 桌面实时交互预览**：
  ```bash
  bash scripts/prepare_suite.sh "$A/out/a2lvgl-suite" && python3 -B scripts/verify_suite.py "$A/out/a2lvgl-suite"
  bash scripts/run_x11.sh tab5-suite "$A/out/x11-preview"   # 支持 001..008 / gallery / tab5-suite
  ```
- **路线 3 & 方向 3 + 方向 C：AutoOS v2 实用级微内核（[core/kernel_v2.at](../core/kernel_v2.at)）+ 4 任务 Tab5 多任务统一运行时（[rtos_ui_bridge_v2.c](unified/rtos_ui_bridge_v2.c)）+ RV32 4 任务裸机抢占 QEMU 实证（[v2_baremetal.c](port/riscv32/v2_baremetal.c)）**：
  - 保留 Phase-1 2 任务诊断内核（[core/kernel.at](../core/kernel.at)）及全部 RV32/S3 QEMU 回归不变，新增纯 Auto 编写的 **AutoOS v2 微内核**（`a2c` 同一发码链生成，512 字 / 2 KiB 静态槽位，零 libc/FreeRTOS）：支持 **16 静态任务 + 优先级位图调度、8 个多槽位 IPC 队列（最高 16 槽）、8 个计数信号量、8 个可重入优先级继承（PIP）互斥锁、8 个单次/周期软件定时器（支持直投 IPC 队列）以及 O(1) `k2_next_deadline` / `k2_advance` 无滴答空闲**。
  - Tab5 固件运行 **5 个真实 AutoOS v2 微内核任务**：Task 4（优先级 24，LVGL UI 渲染与事件）、Task 3（优先级 18，背光/音频/PPA/C6 指令分发）、**Task 5（优先级 14，ESP32-C6-MINI-1U SDIO2 无线协处理器管理，经 `K2_Q_WIFI_REQ` 队列唤醒并受 `MTX_MODEL` PIP 保护）**、Task 2（优先级 10，1 s 软件定时器驱动传感器轮询，与 Task 4 共享 PIP 互斥锁防优先级反转）、Task 1（优先级 4，信号量驱动后台 NVS 持久化），并通过 [stress_v2.c](unified/stress_v2.c) 完成 **10,000 次事件连续压测**（稳态 1% 碎片率、零异常/零丢包）。
  - 方向 C 新增 `-nostdlib` 零 FreeRTOS / 零 libc / 零 ROM 调用的 **RV32 4 任务裸机镜像**（仅链接 `entry.o + v2_baremetal.o + observe_v2.o + generated.o`，代码体积 `11.7 KiB`，支持 `esp32p4`/`esp32c6`/`esp32c3`），在 `qemu-system-riscv32` 冷启动实证真实 TG0/T0 硬件中断抢占、16 位时钟回绕、软件定时器自动投递与 **硬件抢占下的 PIP 防优先级反转**（`pip_boosts=1 pip_beat_mid=1 guards=ok`）：
  ```bash
  # v2 微内核单测 + 5 任务中文 Tab5（含 C6 Wi-Fi）仿真 + 10,000 次零泄漏压测 + 四架构零泄漏闭环审计：
  bash scripts/prepare_kernel_v2.sh "$A/out/kernel-v2-full"
  # 方向 C：RV32 4 任务裸机镜像 (P4/C6/C3 -nostdlib) + QEMU esp32c3 实时硬件抢占与 PIP 验收：
  bash scripts/prepare_rv32_v2.sh "$A/out/rv32-v2-r01"
  # v1 2 任务诊断统一运行时保留回归：
  bash scripts/prepare_unified.sh "$A/out/unified-r01" && python3 -B scripts/verify_unified.py "$A/out/unified-r01"
  ```
- **路线 4 & 方向 1+2+A+B：中文生产级 Tab5 OS 桌面外壳（[core/tab5_os/](../core/tab5_os/tab5_os.at)）+ ESP32-C6 SDIO2 无线协处理器（[tab5_c6_wifi.c](tab5_fw/main/tab5_c6_wifi.c)）+ 上板 Bring-up 诊断控制台 + 一键全栈 CI 门禁（[ci_all.sh](scripts/ci_all.sh)）**：
  - `a2lvgl` 新增 `--font-prefix`（对接离线 4-bpp Noto Sans CJK SC 子集裁剪脚本 [gen_cjk_font.py](scripts/gen_cjk_font.py)，自动扫描 `.at` 与 C 动态提示字并 `.fallback` 回退 Montserrat / FontAwesome）、`--keyboard`（`textarea`/`input` 聚焦自动弹出底部 `lv_keyboard` 软键盘）、`--anim`（`lv_anim_t` 180 ms 缓出淡入+位移动画）与模块化 `// @include` 多文件组合。
  - Tab5 桌面外壳拆分为 8 个独立应用模块（计算器、秒表、多城市天气、系统遥测、5×5 扫雷、软键盘记事本、系统设置 + **ESP32-C6 Wi-Fi 网络管理页（扫描列表/SSID与密码软键盘输入/板载与外置 MMCX 天线切换）**、硬件外设）+ 顶部状态栏实时 Wi-Fi 状态 + 下拉快捷控制中心 + 锁屏休眠界面。
  - 实板 BSP（[tab5_bsp.c](tab5_fw/main/tab5_bsp.c) + [tab5_c6_wifi.c](tab5_fw/main/tab5_c6_wifi.c)）已覆盖完整 ILI9881C 720×1280 2-lane MIPI-DSI 初始化表、I2C0 开机全总线扫描、MIPI-DSI 硬件彩条自检（`esp_lcd_dpi_panel_set_pattern`）、**ESP32-C6 SDIO2 4-bit 主机握手（`SDMMC_HOST_SLOT_1`, GPIO 12/13/11/10/9/8 + GPIO 15 复位 + PI4IOE2.P0 电源 + PI4IOE1.P0 天线切换 + SDIO CIS MANFID 读取）**、PI4IOE5V6408（`0x43`/`0x44`）、PPA 90°/270° 自动旋转、ILI9881C+GT911 / ST7123 自动探测、BMI270 IMU（`0x68`）、RX8130CE RTC（`0x32`）、INA226 电池监测（`0x41`）、ES8388 音频（`0x10`）与 NVS 持久化；[main.c](tab5_fw/main/main.c) 内置 USB Serial/JTAG 交互式 Bring-up 诊断控制台（支持 `help | scan | bar | hbar | ui | rot | bl <10..100> | vol <0..100> | wifi on|off|probe|scan|status | ant int|ext | info | reboot`）：
  ```bash
  # 一键全栈离线 CI 门禁（5 阶段：a2lvgl单测 -> v1回归 -> v2+10k压测 -> RV32裸机QEMU -> Tab5 P4固件）：
  bash scripts/ci_all.sh
  # 1. Host + 四架构 freestanding + 6 张 1280x720 中文 PNG 验收 & X11 桌面实时交互预览：
  bash scripts/prepare_tab5_os.sh "$A/out/tab5-os-r01"
  bash scripts/run_x11.sh tab5-os
  # 2. 离线构建 M5Stack Tab5 ESP32-P4 生产固件 (ELF + 合并 16 MiB flash.bin)：
  bash scripts/prepare_tab5_fw.sh "$A/out/tab5-fw-v2"
  # 3. 接 USB-C 后单命令烧录并打开交互式 Bring-up 串口控制台：
  esptool.py --chip esp32p4 -p /dev/ttyACM0 -b 460800 write_flash 0x0 "$A/out/tab5-fw-v2/flash.bin"
  ```

### 3. ESP32-S3（Xtensa 保留回归）

```bash
OUT="$A/rebuild-01"
bash scripts/prepare.sh "$OUT"
python3 -B scripts/verify.py "$OUT" r01
python3 -B scripts/verify.py "$OUT" r02 --icount-shift 4
```

已有制备目录可跳过构建，轮次须未占用。检查 `prepared.json` 中的源、工具、ROM 与制品身份以及 `generator/receipt.json` 的发码输入输出。每轮保留 `summary.json`、串口 `*.uart`、执行轨迹 `*.trace` 和进程日志。模拟器用只读 Flash 冷启，收到末标再终止并等待退出，超时和异常退出均失败。自研镜像用 QEMU `-icount` 驱动虚拟时钟。`--icount-shift` 默认 5，可换用 4。周期回归镜像直接使用该值，较长周期的主镜像和配套负控分别使用 7、6。Q-batch 与 Q-wrap 各覆盖 394 个周期，分别使用 10、9。对照镜像沿用原时钟参数。宿主及链接检查结束后，最多并行 3 个模拟器，各用独立进程和输出文件。单例与整组都检查 10 秒上限。

| 检查 | 条件 |
|---|---|
| B-config、Q-base | [单核对照](baseline/main/control.c) 用 IDF 启动链。bootloader、分区表、应用分别位于 0、0x8000、0x10000。高任务优先级 4，在空队列等待 20 tick。低任务优先级 2，忙循环无让出。高任务超时后写入 11、22，拒绝 33。低任务恢复并核验活跃值、栈哨兵和 FIFO。 |
| H-i32、N-return | Linux 宿主对同一生成物验证 6 组优先级、回调次数与返回结构。保持 C 回调副作用，仅将其返回值加一，首例必须退出 1。 |
| H-replay、N-dispatch | [宿主重放](host/replay.c) 保留 8 个原场景，增加批量推进、发送竞争、非法参数及硬件计数计算，逐字节比对两次结果。强制把高任务选择改成低任务时，首个优先级断言必须失败。 |
| L-closure、N-archive、N-abi | 检查小端 ELF32、输入对象和最终 ELF 的 call0 标记、未定义与已定义符号、map 来源、入口和调用边。静态归档注入已解析的 `vTaskStartScheduler`，另把真实的 `windowed` 对象送入同一对象检查，两者必须拒绝。 |
| Q-own | 同步让出 10 次，物理 IRQ 和 ACK 各 8 次，累计逻辑 tick 19 次，8 次等待均只唤醒一次。 |
| Q-batch | 第 131、132 期之间发生硬件回绕。首段由 3 个真实 IRQ 依次结算 64、64、2 个 tick。两次发送都在分批期间，核验截止点与队列唯一性。 |
| Q-wrap | 第二段屏蔽期间硬件回绕。检查低任务非阻塞轮询触发的同步切换，以及第 197 期已到期的等待与第 262 期发送的消息。 |
| N-yield、N-soft-frame | 首次阻塞跳过让出，或破坏高任务软件帧的 a13，分别要求 `FAIL NO YIELD`、`FAIL SOFT FRAME`，两次均在启动计时器前被捕获。 |
| N-loss、N-double、N-stale | 首批漏补一个 tick、重复结算已由发送路径消费的边界、把过期消息先于历史超时发送。分别核对首次错误位置及 `FAIL TICK LOSS`、`FAIL TICK DUP`、`FAIL RACE`。 |
| Q-periodic | 复位、ELF 全摘要、CPU0、16 字节栈对齐、39 个二级 IRQ 和应答、31 次跨任务切换、8 次原任务继续运行、两种竞争顺序各 4 次。 |
| N-irq | 屏蔽 IRQ19。定时器请求挂起，ISR 未执行，计数为零且输出 `FAIL IRQ`。 |
| N-period | 首次应答后漏置报警使能。计数器仍开，只有 1 次 IRQ，忙循环超时报 `FAIL PERIOD`。 |
| N-critical | 内层退出时错误恢复外层 PS。ISR 检出未结束的队列事务，在应答前报 `FAIL EARLY IRQ`。 |
| N-race | 在第 7 次 IRQ 颠倒发送和 tick 的顺序。出现超时和队列残留，高任务报 `FAIL RACE`。 |
| N-frame、N-frame-high | 分别在第 3、15 次 IRQ 返回前翻转低、高任务帧内 a13 的最低位。要求完整前序轨迹和独立的 `FAIL CONTEXT LOW A13` 或 `FAIL CONTEXT HIGH A13`。 |

## 两端共用的 Auto 核心

发码器把选择函数和内核正文组合为 `combined.at`。宿主和 Xtensa 各自编译同一份 `generated.c`。CPU0 串行执行状态迁移，C 端的 32 个静态字只提供有界读写。Auto 维护两个固定优先级任务（低 2、高 4）、接收等待与定时阻塞、16 位逻辑 tick、截止时间、唤醒时刻与次数、空闲标记和容量 2 的 FIFO。消息为非负 i32，发送允许任务级或中断级 2。返回码 −1 表示空或满，−2 表示阻塞，−3 表示到期，−4 表示参数或状态错误。

Linux 重放覆盖优先级、FIFO 首尾回绕、计时回绕时消息先到和超时先到、多个接收者、定时睡眠、取消等待、无效操作。宿主时钟由用例推进，休眠状态仅表示调度决策。快进检查将 14 个跨度与 3 组双任务截止点组合，逐 tick 执行后还原快照、运行 `fn_advance`，比较全部 32 个槽位。包含相同截止点、先后次序互换、65536 和 131073 tick。另测 64/65/66 期发消息、4 种非法快进参数，以及 4128 个硬件计数除余样本和 30 组跨零／半圈比较。

## 独立镜像边界

[芯片 ROM](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-guides/startup.html) 从 Flash 0 加载自研的两个 RAM 段，直接跳到 `os126_start`。镜像自带向量表，设置栈、PS 和 VECBASE，禁用协处理器，清零 BSS，接管启动看门狗。采用 ROM 的初始时钟与 UART 配置。主镜像链接清单限 `entry.o spin.o boot.o context.o blocking.o schedule.o observe.o generated.o`，周期回归用 `switch.o` 替换 `blocking.o`，无外部库、ROM 函数调用、IDF 应用入口或宿主运行时。esptool 在首个数据段写入 ELF 摘要，串口与校验器逐字节比对。

- 启动先跑 T-02 双向 ABI 自检，`DISPATCH=2,1,idle` 仅为该自检标记。[os126_run](port/context.c) 建立两个 4 KiB 任务栈，初始 tick 65534，由 Auto 选择高任务启动。IRAM 自 0x40378000 起 32 KiB，DRAM 自 0x3fc90000 起 64 KiB，另保留至少 8 KiB 启动栈。
- [定时器](port/boot.c) 使用 TG0/T0，分频 40、从指定初值向上计数，路由到 CPU0 IRQ19、二级向量 +0x180。报警使能位由硬件清零。ISR 写 1 应答并回读。
- [汇编入口](port/entry.S) 在当前任务栈保存 128 B call0 帧，转至 8 KiB IRQ 栈。Auto 处理计时、唤醒、消息和派发，ISR 经 `rfi 2` 恢复选定帧。[忙循环](port/spin.S) 不访问定时器，无调用、让出或等待指令。每次使用随 tick 改变的寄存器值，核验 a0、a8、a12～a15、PS、SAR、SCOMPARE1、循环寄存器、栈及进度连续性。
- 任务态的内核操作保存 PS 并用 `rsil` 将中断等级提高到 2，逐层恢复。支持嵌套临界区，未启用中断嵌套或任务 FPU/DSP。

### 同步让出与跨周期补偿

[主镜像](port/blocking.c) 的接收、睡眠和发送在 PS 等级 2 内提交。若接收或睡眠返回阻塞，当前任务在解屏蔽前直接调用 `os126_yield`。软件帧保存原 PS、`yield_resume`、原返回地址、栈和寄存器。共用的 [context.c](port/context.c) 在 IRQ 栈上调用 Auto 派发，再经 `rfi 2` 进入选中任务。软件路径不清硬件中断，也不推进时钟。恢复后检查 a0、a3、a13、PS、本地哨兵和原 SP，再取最终唤醒结果。嵌套发送将派发延至最外层，已有待决定时 IRQ 时由该 IRQ 统一派发。

主镜像使用 54 位自由运行计数器，逻辑周期为 240000 个计数。任务发布等待或发送前以及 IRQ 内共用 `settle`。先按锁存时刻结算已经到达的边界，再提交当前操作。到期边界上的发送先处理超时。初装后不重载计数器，正常报警沿用原相位。

| 累计逻辑 tick | 主镜像观测 |
|---|---|
| 0 | 定时器尚未启动。高任务两次等待，低任务直接发送 41、嵌套发送 45，高任务收到后继续阻塞，最后睡眠。5 次软件切换后低任务从原上下文恢复。 |
| 3 | 跨 65535 → 0 的长临界区退出，第一次 IRQ 补 3 tick，睡眠仅唤醒一次。 |
| 5、7 | 消息 42 在截止点 6 之前直接投递，退出时已过原截止点。补到 7 仍仅唤醒一次，队列无副本。 |
| 10 | 消息 43 晚于截止点 9，先超时后入队。IRQ 应答时无需再补，取回 43 后队列为空。 |
| 12、13 | 高任务仍阻塞，低任务原地继续。下一次绝对报警到 13 时抢占低任务。 |
| 16、18、19 | 消息 44 取消截止点 17。新的等待跨过旧截止点仍阻塞，至 19 才唤醒。 |

[主镜像验证器](scripts/blocking.py) 独立比对各阶段的硬件计数、TG0/T0 写入、实际 Auto 调用顺序、软件与硬件返回目标、结果码、唤醒次数及队列深度。UART 的 `Y` 记录实际软件保存帧，`M` 记录任务发送，`I` 记录硬件中断。具体调度分工与机器码映射见每轮 `summary.json` 和 `own.trace`。

### 分批追赶与硬件回绕

[计数换算](port/clock54.h) 用 54 位模差从上个已结算边界算经过时间。固定 5 次基数 4096 的除余运算给出完整周期数和余数，避免在裸机上依赖 64 位除法库。要求计数快照距上个已结算边界小于半圈（2⁵³ 个计数）。超过这个可判别范围无法唯一还原时间。未覆盖任意长度的中断屏蔽。重设报警连续 4 次错过目标会显式失败，该重试极限未实测。

- 每个 IRQ 只结算一个快照，最多 64 tick。欠账未清时，另设短报警后退出中断，保留最早未结算边界。下一次按新快照计算，因此任务中途结算过的周期不会被重复计算。普通 1～4 tick 逐次调用 `fn_tick`。
- 更长的跨度交给 Auto 的 `fn_advance`。在单核锁内，两个静态任务最多各有一个未决截止点。按先后处理这些截止点，同一时刻先高后低，再推进到目标。传入跨度的低 16 位及是否已跨完整一圈，整圈后时钟值相同仍会处理历史到期。任务发送或轮询要先追到自身快照，所以能在一次有界操作中处理超过 64 tick。低任务保证常就绪。
- 两组长屏蔽镜像都从 ROM 启动，初值写入 TG0/T0 的两个装载寄存器，仅触发一次装载。Q-batch 的初值距 2⁵⁴ 还有 131.5 期，续补间隔为 1/10 期。Q-wrap 距回绕还有 196.5 期，续补间隔为 1/3 期，给完整的任务往返留出时间。每组均有三次跨 130 个边界的嵌套屏蔽。

| 累计逻辑 tick | Q-batch | Q-wrap |
|---|---|---|
| 130 | IRQ 分三次补 64、64、2，睡眠在 129 到期。 | 首次 IRQ 补 64，低任务轮询空队列时再补 66。睡眠在 129 到期，高任务先恢复并重新阻塞，低任务才从轮询返回，续补 IRQ 结算 0。 |
| 131、132 | 跨零的绝对报警在 132 抢占低任务。 | 131 仍阻塞，132 到期。 |
| 262 | 先由 IRQ 补 64，发送 71 前再补 66，恰在 262 到期，先超时后入队。 | 屏蔽中越过硬件零点。先补至 196，再由发送路径补到 262。首个未结算边界 197 唤醒高任务，迟到的 71 仅入队一次。 |
| 392～394 | 发送 72 先于截止点 393 直接交付。旧截止点不会唤醒下一次等待，到 394 才超时。 | 与 Q-batch 同序。两个发送之后的续补 IRQ 均只应答和派发，未重复计时。 |

[长屏蔽检查器](scripts/batches.py) 用 UART 中的原始高低字展开硬件时间线，逐项核对未结算边界、续补目标、逻辑时钟、唤醒时刻、唤醒总数与 FIFO。`P` 为任务轮询。再以 QEMU 的 TG0/T0 写入、CPU0 执行块及返回地址交叉验证。Q-batch / Q-wrap 分别为 11 / 10 次 IRQ、5 / 6 次同步切换，各结算 394 tick，5 次阻塞各唤醒一次。硬件计数由固件锁存并报告，执行轨迹独立验证写入和控制流。此处未用 QEMU 推断实板时延。

### 周期回归镜像

[周期回归](port/switch.c) 继续使用阈值 10000 的自动重载和定时中断退出派发，保留高任务在忙循环中被打断的原观测点。第 39 次应答才停表。每轮从高任务开始。最后一轮在第 4 步完成队列检查后停表。

| 轮内 tick | 要求 |
|---|---|
| 1 | 高任务在两层临界区内暂存 99，等到真报警挂起。内层退出仍屏蔽 IRQ。取回 99，登记两 tick 的空队列等待。外层恢复 PS 后才进入 ISR，切到低任务。 |
| 2 | 在同一接收截止点交替执行 `tick → send` 或 `send → tick`，高任务仅唤醒一次并抢占低任务。前者返回 −3，消息留队。后者直接返回消息，队列为空。首次截止点跨 65535 → 0。 |
| 3 | 超时路径由高任务填满队列并验证第三条被拒绝。高任务登记三 tick 睡眠，退出中断后恢复低任务，按序取出两条消息或核对直接交付后无副本。 |
| 4 | 高任务尚未到期，低任务从本次被打断的位置继续，唤醒计数不变。 |
| 5 | 高任务睡眠到期，从原高任务忙循环恢复，开始下一轮。 |

[轨迹校验器](scripts/periodic.py) 将 QEMU 的 `EXC_IRQ`、CPU0 实际执行块、TG0/T0 寄存器写入、ELF 符号和 UART 帧逐项对齐。首个高任务帧与首次切到低任务使用合成入口，其后 38 次返回逐次匹配对应任务最近的 EPC2。每次 IRQ 内还核对生成的 `fn_tick`、`fn_send` 与 `fn_dispatch` 的执行次序。该证据仅覆盖无屏诊断工作负载，不提供实物频率、时延或功耗结论。

### 生成物边界

- a2c 的 import manifest 使用发码宿主 ABI，Xtensa 与 RISC-V 证据来自实际交叉编译和客户机执行。只用原始 `generated.c` 与生成头（`a2x_c_runtime.h` / `foreign_imports.h`），保留 `foreign_runtime.c` 用于验源并排除出链接。私有 `a2x_result` 在两端均为 8 字节、4 字节对齐。自 `auto-lang` `6857e0fbb0` 起生成头已原生支持 `-std=c11 -ffreestanding -Wall -Werror`（无 `<intrin.h>` / `<pthread.h>` / `INT64_MIN` 告警），已移除原 `port/compat/intrin.h` 兼容头并在 `prepare.sh` / `prepare_rv32.sh` / `prepare_ui.sh` 中强制门禁检查；当前仍不扩展到异步运行时或语言层目标认证。

## 仍需独立验收

- **Windows**　以同一 Auto 源和显式虚拟时钟运行原生核心与 LVGL。T-03 还须在 Windows 上验证重放、触摸、设置恢复及负控。
- **板卡**　登记板号、Flash 识别结果、屏触版本、线序和明确串口。对照按 `baseline/build/flash_args` 装配，自研诊断从 0 启动且不使用 IDF 分区表。两个镜像会占用同一启动区，当前脚本不刷写。双镜像都需同一实物冷启动并核验串口 ELF。
- **记录预算**　对照 app 分区 1 MiB。自研诊断按上述 IRAM/DRAM 边界和链接断言检查，Flash 记录有效段与填充镜像各自字节。应用阶段另测每任务栈余量和 RAM 峰值。对照 CPU 160 MHz，自研沿用 ROM 默认值，应用、时钟和睡眠模式对齐前暂停性能横比。
- **测点**　GPIO1 标记 ISR，GPIO2 标记高任务首个观测点。每镜像至少 10,000 次，保留原始时间戳、P50、P99 和观测最大值。分别记录相同供电下活动、熄屏空闲和 RTC 定时 Light-sleep 的整板电流，至少 100 个睡眠循环，对每周期积分电压乘电流。单列芯片测点，记录背光、刷新、串口与仪器误差。仪器、带宽、量程和延迟／功耗预算须在库存实测后签收，当前无性能结论。
