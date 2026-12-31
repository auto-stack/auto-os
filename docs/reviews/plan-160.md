# PLAN-160 独立终审报告：Spark ARM64 上的 zCore Counter RQ 窗与 K-05 闭环（K-05 E）

<a id="review-01"></a>

## 终审结论：**PASS**

- **复审日期**：2026-12-31（Review 01，独立只读复审子代理 `7324a69b-a86b-4e00-8c90-bbb38e89aacd` 执行）
- **锁定提交**：`807338f27eb5df395e180941209f0dabf6e09bd7`（`plan-160-dev`，复审前后工作树完全干净，0 改写）
- **锁定清单**：`P160/formal01-kernel/manifest.json`（SHA-256 `5a92028c2d5542cf9a9e88c0940f0ececc908fc554e261068d16d6594c65408f`，28 补丁干净 diff `7c56d7ba…`）
- **独立复测产物**：`P160/review160-01/suite`（`0700`，`suite_id=11013be430bf472c884346727289e59d`，23 次独立冷启动，总墙钟 `124.02 s`，0 错误）

## 1. 代码、补丁与文档审计要点

1. **增量内核补丁（`0025`–`0028`）**：
   - `0025-rq-hardening.patch`：`gnu.rs` `checked_mul`/`checked_add`、阻塞 `eventfd`/`timerfd` `ThreadState::Dying` 检查、`recvfrom` 1 MiB / `sendmsg` 4 KiB 控制上限、`RoPageCache::MAX_PAGES` 扩至 65,536（256 MiB），边界严谨。
   - `0026-unix-shutdown-and-wait4-log.patch`：`UnixStream::shutdown(SHUT_RD/WR/RDWR)` 校验 `how <= 2` 并在释放 `lanes` 锁后唤醒两端等待者，`State::drop` 同步唤醒本地等待者，`wait4` 降级为 `info!`，无持锁唤醒或死锁隐患。
   - `0027-unix-dying-wakeup.patch`：`accept_until`/`recv_until` + `wake_waiters()` 先释 `state` 锁再锁 `lanes`、锁外唤醒；`LinuxProcess::release()` 记录 `Weak<UnixStream>` 并在 `proc.exit()` 后经 `wake_all_futexes()` 唤醒多线 `rqhost`，避免提前破坏跨进程共享 fd 语义并自然触发 `HostLost`。
   - `0028-virtio-blk-multiblock.patch`：64 KiB 连续 DMA 多扇区 split-virtqueue `VirtIoBlk`（`#[repr(C)]` 页对齐环、独立状态字节 `req_paddr + 64`、`SeqCst` 内存屏障、单页回退），在当前单核轮询块路径下安全可靠。
2. **宿主桌面包校验（`host/desktop/src/{linux_pkg.rs, ace_host.rs}`）**：x86_64 常量与校验路径在 `#[cfg(not(target_arch = "aarch64"))]` 下逐字保留；AArch64 启用 `aarch64` / `aarch64-unknown-linux-gnu` / `EM_AARCH64 (0x00b7)`。
3. **防造假与零隐式编译**：确认 `run.py`/`check.py`/`controls.py`/`unittest` 零隐式编译、全部 7 份冻结 ELF 零 X11 `DT_NEEDED`、`case_total >= boot_sum - 0.05` 且 `<= 10.000 s`、23 组 QEMU PID/nonce 全局唯一、`adopt` 后代 PID == 自动拉起 `rqhost` PID == 合成器 `SO_PEERCRED` PID != `autonix-counter` PID、跨平台条带像素逐像素一致、报告数据与冻结制品 100% 吻合。
4. **阻断项**：**0 项**。3 项非阻断观察（`controls.py:24` 注释 `25-patch` 已在归档提交顺手修正为 `28-patch`；计划正文旧文件名 `run_case.py` 说明；若未来启用 SMP 或 VirtIO-blk 中断驱动则需在锁内复检 `cancel()` 与 IRQ-safe 锁）均不影响闭环，已记录于[受测边界](../plans/DEBTS.md#zcore-arm64-160)。

## 2. 离线验证与独立全量复测结果

### 2.1 离线核验、16 项反例与单测（均 ≤ 10.000 s）

| 命令 | 对象 | 内部耗时 | 墙钟 | 结果 |
|---|---|---:|---:|---|
| `check.py --suite` | 提交批次 `formal02/suite` | `0.916 s` | `0.97 s` | `OK suite boots=23` |
| `controls.py --suite` | 提交批次 `formal02/suite` | `2.689 s` | `2.72 s` | `OK controls 16/16` |
| `unittest tests/test_zcore_arm64_rq.py` | 仓内单测 | `0.001 s` | `0.04 s` | `7/7 OK` |
| `check.py --suite` | 独立复测 `review160-01/suite` | `0.975 s` | `1.01 s` | `OK suite boots=23` |
| `controls.py --suite` | 独立复测 `review160-01/suite` | `2.768 s` | `2.81 s` | `OK controls 16/16` |

### 2.2 独立复测 `review160-01/suite`（Aunix + TCG + 连续 2 轮 KVM / 共 23 冷启）

- **Aunix KVM**（PID `2742289`）：setup `6.552 s`、QMP `0.162 s`、guest `18.480 s`（≤ 180 s）、total `31.414 s`，auto-RQHost 监听 **`181 ms`, `51 ms`**。
- **zCore TCG**：`rq`（PID `2749568`）guest `32.010 s` / total `32.435 s`（auto-RQHost **`1246 ms`, `1396 ms`**）；`explicit`（PID `2764051`）guest `18.631 s` / total `19.067 s`（均 ≤ 60 s）。
- **zCore KVM 连续两轮 × 9 例 / 20 冷启动**（`round1 bid=88f66050…`，`round2 bid=2d5fccff…`）：

| 用例 | R1 PID(s) | R1 guest(s) | R1 case_total | R2 PID(s) | R2 guest(s) | R2 case_total | 预算 |
|---|---|---|---:|---|---|---:|---:|
| `native` | `2771157` | `0.799 s` | `1.104 s` | `2776787` | `0.748 s` | `1.045 s` | ≤ 10.000 s |
| `ipc`（2 冷启） | `2771612`, `2771923` | `0.851 s`, `0.941 s` | `2.398 s` | `2777040`, `2777310` | `0.816 s`, `0.742 s` | `2.145 s` | ≤ 10.000 s |
| `verify-independent` | `2772309` | `1.716 s` | `2.007 s` | `2777561` | `1.151 s` | `1.438 s` | ≤ 10.000 s |
| `verify-rq` | `2772728` | `1.530 s` | `1.810 s` | `2777860` | `1.309 s` | `1.599 s` | ≤ 10.000 s |
| `bad-independent` | `2773130` | `1.410 s` | `1.716 s` | `2778321` | `1.171 s` | `1.457 s` | ≤ 10.000 s |
| `bad-rq` | `2773503` | `1.175 s` | `1.509 s` | `2778623` | `1.108 s` | `1.400 s` | ≤ 10.000 s |
| `independent` | `2773868` | `3.164 s` | `3.482 s` | `2778893` | `3.627 s` | `3.959 s` | ≤ 10.000 s |
| `rq` | `2774793` | `4.104 s` | `4.422 s` | `2779940` | `4.172 s` | `4.493 s` | ≤ 10.000 s |
| `explicit` | `2775974` | `2.264 s` | `2.558 s` | `2781245` | `2.187 s` | `2.496 s` | ≤ 10.000 s |

- **4 次 KVM 自动 RQHost 监听实测**：Round 1 **`83 ms`, `71 ms`**，Round 2 **`84 ms`, `68 ms`**（全部 ≤ `5000 ms`）；全部 18 次 KVM 用例 `1.045～4.493 s`（远低于 `10.000 s`）。
- **目检 5 张 PNG**（`aunix/rq_frame_2.png`、`tcg-rq/frame_0.png`、`round1/rq/frame_2.png`、`round2/explicit/frame_0.png`、`round2/explicit/frame_closed.png`）：确认 `Counter: 0`、`Counter: 2` 真实渲染跨平台逐像素一致，且 F8→`SIGTERM`→`HostLost` 后窗口彻底消失为空白 `#182538` 桌面。

全部 AC-01～AC-06 与 §10 门禁均已满足，同意合入、归档并正式闭环 K-05 A～E 路线。
