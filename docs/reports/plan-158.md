# PLAN-156 r1 · Spark ARM64 GNU 与进程通信执行记录

[计划](../plans/156-spark-zcore-arm64-linux-abi.md) · [K-05 C](../roadmaps/autoos-kernel-ports.md#k-05)

在 Spark 的 `~/autostack/.wt/os-156/auto-os`、`plan-156-dev` 基于 `71997c5c9e83deaa71b4066aa193f3cb210374a8` 执行。本报告以 P 指 `~/autostack/plan-artifacts/plan-156/auto-os`，A 指相邻 PLAN-153 的只读来源。P/logs 下同名 .cmd 和 .time 分别记录参数和含启动、收尾的墙钟纳秒。未拆分计时的阶段不单列。整机时限按用户批准的 §10。

## T-01 · 恢复归档输入

2026-12-30。Spark AArch64，系统 6.11.0-1014-nvidia，内存 121 GiB，可用盘约 2.5 TiB。当前账号已有 /dev/kvm 读写权限，未改 ACL。P 已在保留清单登记。19:12:47 起等 auto-lang 三个任务的 m8-aace-cli 构建，19:14:38 全机复查未见竞争任务。经过 110.47 秒，期间完成路径校验和测试编写。见 idle01～06。

[复算入口](../../experiments/zcore/arm64/abi/replay153.py) 固定 A/batch02/manifest.json 身份。39 项输入中只重定位已失效的实施树 tools.sha512，锚定原路径与文件摘要，逐项保留旧检查。原清单及证据未改。以下为本轮对旧原件的复算，没有发起新的冷启动。

| 日志 | 实际检查 | 墙钟秒 | 结果 |
|---|---|---:|---|
| paths01 | 当前文件、伪摘要、改一字节、其他缺项 | 0.068964570 | 4/4，逐项 0.000129083、0.000046574、0.000388559、0.000035647 秒 |
| replay-native02 | 原执行 10 轮 | 7.765750378 | 10/10 |
| replay-review153-01 | 第一次独立重跑 | 6.477979577 | 10/10 |
| replay-review153-02 | 修复后重跑 | 6.616083680 | 10/10 |
| replay-delivery153 | 合入验收 | 6.706569575 | 10/10 |

均为独立离线命令，未跳过。旧输入版本与 §3 一致，ARM64 七补丁目录 Git 树 9c9c11e265e7ef7b6992bb23ef75d1be26d278b3。区分早期执行证据和新版内核的验证结果。
