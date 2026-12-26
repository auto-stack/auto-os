# ESP32-S3 单核 RTOS 诊断

[PLAN-126](../../../docs/plans/126-esp32-rtos-phase1.md) 的 T-01～04 入口。Linux 先确定性重放 [Auto 核心](../core/kernel.at)，随后在 Espressif QEMU 的 ESP32-S3 模型中分别冷启单核 FreeRTOS 和自研镜像。自研镜像用两次 TG0/T0 中断验证低任务被抢占、高任务独立运行、低任务从原栈恢复。Windows 原生、实体板和量测仍待验。

## 目标与工具

[固定配置](baseline/target.json) 选用 [ESP32-S3-DevKitC-1-N8 v1.1](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html) 和 [Adafruit 2090 EYESPI 版](https://www.adafruit.com/product/2090)。GPIO 表是拟接线，库存、修订号和实接均待核验。两镜像使用 CPU0、8 MiB Flash、DIO 40 MHz、内部 RAM、UART0 115200，无 PSRAM、无线或显示负载。LVGL 版本为后续接入目标。

| 依赖 | Spark 复建输入 |
|---|---|
| ESP-IDF | [v5.5.2](https://github.com/espressif/esp-idf/releases/tag/v5.5.2) · `30aaf64524299d3bde422ca9a2848090d1bc5d0f`，包含子模块 |
| Xtensa GCC、[Espressif QEMU](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-guides/tools/qemu.html) | 按 IDF 的 `tools/tools.json` 校验工具包，GCC 14.2.0，QEMU 9.2.2 的 `esp32s3` 机型和随包 rev0 ROM |
| 构建宿主 | Linux AArch64，GCC 13.3，Python 3.12，ESP-IDF Python 环境含 pyelftools 0.33、esptool 4.14.0，CMake 3.28、Ninja 1.13.2 |
| Auto → C | auto-lang `32d2834c37940be5d380e52e73812e3649592f80` 的 source-query、foreign-contract、a2x-core、a2x-c。Rust/Cargo 1.100.1，dev 模式，离线 Cargo 依赖须已缓存。使用[优先级选择](port/generator/choose.at)、[内核主体](../core/kernel.at) 和[外部发码器](port/generator/emit.rs)，不改语言仓。 |

## 准备与复验

在本目录执行。使用另一台 Linux 机器时先激活同版 IDF、将对应编译器和 QEMU 加入 PATH，并显式设置 `AUTO_LANG_ROOT`。Spark 此轮环境如下。

```bash
A=/home/zpm/autostack/plan-artifacts/plan-126
source "$A/sdk/activate-local.sh"
export AUTO_LANG_ROOT=/home/zpm/autostack/auto-lang
export PATH="$A/tools/mirror/xtensa-esp-elf/bin:$A/tools/qemu/bin:$A/tools/esp32ulp-elf/bin:$A/tools/local/usr/bin:$PATH"
export LD_LIBRARY_PATH="$A/tools/local/usr/lib/aarch64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
```

构建使用仓外独立目录。首次执行 `idf.py set-target esp32s3`，之后在该配置上做增量构建。变更配置时用空目录。验证只读制备结果，另写一个新轮次，不触发编译。

```bash
OUT="$A/rebuild-01"
bash scripts/prepare.sh "$OUT"
python3 -B scripts/verify.py "$OUT" r01
```

已有制备目录可直接运行第二条命令，轮次须未占用。检查 `prepared.json` 中的源文件、工具、ROM 与制品身份，及 `generator/receipt.json` 的发码输入和四件套。每轮保留 `summary.json`、串口 `*.uart`、翻译块 `*.trace` 和 QEMU 日志。模拟器用只读 Flash 冷启，收到末标再终止并等待退出，超时和异常退出均失败。用翻译块检查启动路径，用 QEMU 的 `EXC_IRQ` 明细独立核对中断次数、级别、使能位和两次 PC，逐一匹配串口保存帧。启用 `exec` 记录 CPU0 实际执行的块，逐次核对含 `rfi 2` 的块返回至低任务入口、高任务入口、第一次 IRQ 保存的低任务 PC。

| 检查 | 条件 |
|---|---|
| B-config、Q-base | [单核对照](baseline/main/control.c) 用 IDF 启动链。bootloader、分区表、应用分别位于 0、0x8000、0x10000。高任务优先级 4，在空队列等待 20 tick。低任务优先级 2，忙循环无让出。高任务超时后写入 11、22，拒绝 33。低任务恢复并核验活跃值、栈哨兵和 FIFO。 |
| H-i32、N-return | Linux 宿主对同一生成物验证 6 组优先级、回调次数与返回结构。保持 C 回调副作用，仅将其返回值加一，首例必须退出 1。 |
| H-replay、N-dispatch | [宿主重放](host/replay.c) 固定 8 个场景，逐字节比对两次结果。强制把高任务选择改成低任务时，首个优先级断言必须失败。 |
| L-closure、N-archive、N-abi | 检查小端 ELF32、输入对象和最终 ELF 的 call0 标记、未定义与已定义符号、map 来源、入口和调用边。静态归档注入已解析的 `vTaskStartScheduler`，另把真实的 `windowed` 对象送入同一对象检查，两者必须拒绝。 |
| Q-own | 复位、ELF 全摘要、CPU0、16 字节栈对齐、两次二级 IRQ 和应答、忙循环 PC、切栈、低任务原地恢复及队列。 |
| N-irq | 屏蔽 CPU 中断 19 后只接受定时器到期、请求挂起、计数为 0、未进入 ISR 且输出 `FAIL IRQ`。 |
| N-frame | 第二次返回前翻转低任务帧内 a13 的最低位。要求两个中断与栈证据仍成立，低任务恢复检查报告 `FAIL CONTEXT`。 |

## 两端共用的 Auto 核心

发码器把选择函数和内核正文组合为 `combined.at`。宿主和 Xtensa 各自编译同一份 `generated.c`。CPU0 串行执行状态迁移，C 端的 32 个静态字只提供有界读写。Auto 维护两个固定优先级任务（低 2、高 4）、接收等待与定时阻塞、16 位逐次递增的 tick、截止时间、唤醒次数、空闲标记和容量 2 的 FIFO。消息为非负 i32，发送允许任务级或中断级 2。返回码 −1 表示空或满，−2 表示阻塞，−3 表示到期，−4 表示参数或状态错误。

Linux 重放覆盖优先级、FIFO 首尾回绕、计时回绕时消息先到和超时先到、多个接收者、定时睡眠、取消等待、无效操作。宿主时钟由用例逐步推进，休眠状态仅表示调度决策。

## 独立镜像边界

[芯片 ROM](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-guides/startup.html) 从 Flash 0 加载自研的两个 RAM 段，直接跳到 `os126_start`。镜像自带向量表，设置栈、PS 和 VECBASE，禁用协处理器，清零 BSS，接管启动看门狗。采用 ROM 的初始时钟与 UART 配置。链接清单限 `entry.o spin.o boot.o switch.o schedule.o observe.o generated.o`，无外部库、ROM 函数调用、IDF 应用入口或宿主运行时。esptool 在首个数据段写入 ELF 摘要，串口与校验器逐字节比对。

- 启动先跑 T-02 双向 ABI 自检，`DISPATCH=2,1,idle` 是该自检的独立标记。随后 [os126_run](port/switch.c) 建立两个 4 KiB 任务栈，在 tick 65535 让高任务等待空队列 1 tick。Auto 的 `fn_dispatch` 选择低任务，经初始帧启动。
- [忙循环](port/spin.S) 启动单次 TG0/T0 闹钟，循环里无调用、让出或等待指令。路由至 CPU0 IRQ19、二级向量 +0x180。[汇编入口](port/entry.S) 在任务栈压入 128 B call0 帧，保存 a0～a15、EPC2、EPS2、SAR、循环和其他特殊寄存器，切换至 8 KiB IRQ 栈。ISR 检查来源、清除并回读挂起位，再执行 Auto 计时与派发。
- 首次中断的 tick 回绕使高任务超时就绪，ISR 入队 11，`rfi 2` 在高任务栈上启动它。高任务验证只唤醒一次，写 22、拒绝 33，阻塞 2 tick 并在第二个忙循环等待下一次中断。第二次 tick 时高任务仍阻塞，返回路径从低任务保存帧恢复原 PC 与 SP。低任务校验活跃寄存器、PS、循环寄存器、栈哨兵与进度连续性，再取出 11、22 并验空。
- IRAM 自 0x40378000 起 32 KiB，DRAM 自 0x3fc90000 起 64 KiB，保留至少 8 KiB 启动栈。仅 CPU0、无嵌套、无任务 FPU/DSP。此诊断使用两次单发定时器，进入任务态内核操作期间定时器停止，未覆盖连续周期时钟下的任意指令抢占。
- a2c 的 import manifest 使用发码宿主 ABI，Xtensa 证据来自实际交叉编译和客户机执行。只用原始 `generated.c` 与生成头，保留 `foreign_runtime.c` 用于验源并排除出链接。私有 `a2x_result` 在两端均为 8 字节、4 字节对齐。非 MSVC 的 [intrin.h](port/compat/intrin.h) 仅声明未用的 64 位乘法函数，无替代实现。生成头仍有 i64 最小值常量告警，不扩展到 i64、异步、通用 freestanding 或语言层 Xtensa 认证。

## 仍需独立验收

- **Windows**　以同一 Auto 源和显式虚拟时钟运行原生核心与 LVGL。T-03 还须在 Windows 上验证重放、触摸、设置恢复及负控。
- **板卡**　登记板号、Flash 识别结果、屏触版本、线序和明确串口。对照按 `baseline/build/flash_args` 装配，自研诊断从 0 启动且不使用 IDF 分区表。两个镜像会占用同一启动区，当前脚本不刷写。双镜像都需同一实物冷启动并核验串口 ELF。
- **记录预算**　对照 app 分区 1 MiB。自研诊断按上述 IRAM/DRAM 边界和链接断言检查，Flash 记录有效段与填充镜像各自字节。应用阶段另测每任务栈余量和 RAM 峰值。对照 CPU 160 MHz，自研沿用 ROM 默认值，应用、时钟和睡眠模式对齐前暂停性能横比。
- **测点**　GPIO1 标记 ISR，GPIO2 标记高任务首个观测点。每镜像至少 10,000 次，保留原始时间戳、P50、P99 和观测最大值。分别记录相同供电下活动、熄屏空闲和 RTC 定时 Light-sleep 的整板电流，至少 100 个睡眠循环，对每周期积分电压乘电流。单列芯片测点，记录背光、刷新、串口与仪器误差。仪器、带宽、量程和延迟／功耗预算须在库存实测后签收，当前无性能结论。
