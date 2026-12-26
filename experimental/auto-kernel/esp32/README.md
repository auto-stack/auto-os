# ESP32-S3 单核启动与 ABI 探针

[PLAN-126](../../../docs/plans/126-esp32-rtos-phase1.md) 的 T-01、T-02 诊断入口。两个 Flash 镜像分别复位。对照镜像演示 FreeRTOS 的定时抢占和 FIFO，自研镜像验证启动、Auto 任务选择和一次硬件定时器中断。自研任务尚共享启动栈，T-04 才验证抢占切换与原任务恢复。

## 目标与工具

[固定配置](baseline/target.json) 选用 [ESP32-S3-DevKitC-1-N8 v1.1](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html) 和 [Adafruit 2090 EYESPI 版](https://www.adafruit.com/product/2090)。GPIO 表是拟接线，库存、修订号和实接均待核验。两镜像使用 CPU0、8 MiB Flash、DIO 40 MHz、内部 RAM、UART0 115200，无 PSRAM、无线或显示负载。LVGL 版本为后续接入目标。

| 依赖 | Spark 复建输入 |
|---|---|
| ESP-IDF | [v5.5.2](https://github.com/espressif/esp-idf/releases/tag/v5.5.2) · `30aaf64524299d3bde422ca9a2848090d1bc5d0f`，包含子模块 |
| Xtensa GCC、[Espressif QEMU](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-guides/tools/qemu.html) | 按 IDF 的 `tools/tools.json` 校验工具包，GCC 14.2.0，QEMU 9.2.2 的 `esp32s3` 机型和随包 rev0 ROM |
| 构建宿主 | Linux AArch64，GCC 13.3，Python 3.12，ESP-IDF Python 环境含 pyelftools 0.33、esptool 4.14.0，CMake 3.28、Ninja 1.13.2 |
| Auto → C | auto-lang `a1b4432ae1ab77393d219be36b4995deea558f14` 的 source-query、foreign-contract、a2x-core、a2x-c。Rust/Cargo 1.100.1，dev 模式，离线 Cargo 依赖须已缓存。使用 [Auto 源](port/generator/choose.at) 和[外部发码器](port/generator/emit.rs)，不改语言仓。 |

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

已有制备目录可直接运行第二条命令，轮次须未占用。检查 `prepared.json` 中的源文件、工具、ROM 与制品身份，及 `generator/receipt.json` 的发码输入和四件套。每轮保留 `summary.json`、串口 `*.uart`、翻译块 `*.trace` 和 QEMU 日志。模拟器用只读 Flash 冷启，收到末标再终止并等待退出，超时和异常退出均失败。翻译块仅辅助判定执行路径，IRQ 数取自客户机计数。

| 检查 | 条件 |
|---|---|
| B-config、Q-base | [单核对照](baseline/main/control.c) 用 IDF 启动链。bootloader、分区表、应用分别位于 0、0x8000、0x10000。高任务优先级 4，在空队列等待 20 tick。低任务优先级 2，忙循环无让出。高任务超时后写入 11、22，拒绝 33。低任务恢复并核验活跃值、栈哨兵和 FIFO。 |
| H-i32、N-return | Linux 宿主对同一生成物验证 6 组优先级、回调次数与返回结构。保持 C 回调副作用，仅将其返回值加一，首例必须退出 1。 |
| L-closure、N-archive、N-abi | 检查小端 ELF32、输入对象和最终 ELF 的 call0 标记、未定义与已定义符号、map 来源、入口和调用边。静态归档注入已解析的 `vTaskStartScheduler`，另把真实的 `windowed` 对象送入同一对象检查，两者必须拒绝。 |
| Q-own、N-irq | 复位、ELF 全摘要、CPU0、16 字节栈对齐、任务执行顺序、中断应答和返回。屏蔽后只接受定时器已到期、请求仍挂起、计数为 0、未进入 ISR 且输出 `FAIL IRQ`。 |

## 独立镜像边界

[芯片 ROM](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-guides/startup.html) 从 Flash 0 加载自研的两个 RAM 段，直接跳到 `os126_start`。镜像自带向量表，设置栈、PS 和 VECBASE，禁用协处理器，清零 BSS，接管启动看门狗。采用 ROM 的初始时钟与 UART 配置。链接清单限 `entry.o boot.o schedule.o observe.o generated.o`，无外部库、ROM 函数调用、IDF 应用入口或宿主运行时。esptool 在首个数据段写入 ELF 摘要，串口与校验器逐字节比对。

- `os126_boot → os126_schedule → fn_choose → port_observe`。Auto 比较就绪优先级，负数为阻塞，同级选第一个。C 记录回调并按返回 ID 派发两个一次性任务，依次观察 2、1、空闲。无独立任务栈或 ISR 退出派发。
- IRAM 自 0x40378000 起 32 KiB，DRAM 自 0x3fc90000 起 64 KiB，错开别名区并预留 8 KiB 启动栈。TG0/T0 路由到 CPU0 中断 19、二级向量 +0x180。汇编只暂存用到的 a2、a3，查挂起位并清中断，经 `rfi 2` 返回。无嵌套、FPU/DSP 或中断内 C 调用。
- a2c 的 import manifest 使用发码宿主 ABI，Xtensa 证据来自实际交叉编译和客户机执行。只用原始 `generated.c` 与生成头，保留 `foreign_runtime.c` 用于验源并排除出链接。私有 `a2x_result` 在两端均为 8 字节、4 字节对齐。非 MSVC 的 [intrin.h](port/compat/intrin.h) 仅声明未用的 64 位乘法函数，无替代实现。生成头仍有 i64 最小值常量告警，不扩展到 i64、异步、通用 freestanding 或语言层 Xtensa 认证。

## 仍需独立验收

- **Windows**　以同一 Auto 源和显式虚拟时钟运行原生核心与 LVGL。Linux 的 H-i32 只记录 ABI。T-03 还须验证任务、队列、触摸、设置恢复及负控。
- **板卡**　登记板号、Flash 识别结果、屏触版本、线序和明确串口。对照按 `baseline/build/flash_args` 装配，自研诊断从 0 启动且不使用 IDF 分区表。两个镜像会占用同一启动区，当前脚本不刷写。双镜像都需同一实物冷启动并核验串口 ELF。
- **记录预算**　对照 app 分区 1 MiB。自研诊断按上述 IRAM/DRAM 边界和链接断言检查，Flash 记录有效段与填充镜像各自字节。应用阶段另测每任务栈余量和 RAM 峰值。对照 CPU 160 MHz，自研沿用 ROM 默认值，应用、时钟和睡眠模式对齐前暂停性能横比。
- **测点**　GPIO1 标记 ISR，GPIO2 标记高任务首个观测点。每镜像至少 10,000 次，保留原始时间戳、P50、P99 和观测最大值。分别记录相同供电下活动、熄屏空闲和 RTC 定时 Light-sleep 的整板电流，至少 100 个睡眠循环，对每周期积分电压乘电流。单列芯片测点，记录背光、刷新、串口与仪器误差。仪器、带宽、量程和延迟／功耗预算须在库存实测后签收，当前无性能结论。
