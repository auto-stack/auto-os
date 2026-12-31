# PLAN-159 独立终审报告：Spark ARM64 上的 zCore Counter 独立窗（K-05 D）

<a id="review-01"></a>

## 终审结论：**PASS**

- **复审日期**：2026-12-31（Review 01，独立只读复审子代理执行）
- **锁定提交**：`52db1e183ce10b28b57025f4c50592428243c5cf`（`plan-159-dev`，复审前后工作树干净）
- **锁定清单**：`P159/formal01-kernel/manifest.json`（SHA-256 `8ff7b6cd211ad1ad19139c2036eb898100e6e219d60891b44af98da93181fbb1`）
- **独立复测产物**：`P159/review159-01/batch`（`0700`，Batch ID `b42d0ecaa94ae5766691bef1c71ce306`，门禁日志 `P159/review159-01/gate.log`）

## 1. 审计核实要点

1. **补丁与制品**：全部 24 份补丁（`0001`～`0014` 基线 + `0015`～`0024` 增量）从上游 `8de51f4` 独立 `--whitespace=error` 重放通过，全量 diff SHA-256 精确吻合 `c6c7da94ea82f25859b8cb13b314430d2ed37510dafaea103d4bcbbf9bb7e3dd`。`readelf -d` 独立扫描全部 6 份冻结 ELF 及 SFS 内全部 `.so*` 确认零 X11（`libX11`/`libxcb`/`libxkbcommon-x11`）依赖。确认 `run.py`/`check.py`/`controls.py`/`profile159.py`/`kernel.py:verify()`/`tests/test_zcore_arm64_window.py` 均零隐式编译。
2. **内核补丁安全性**：确认 `0020` 仅对 `memfd` 固定 VMO，保持普通文件 F-02 弱引用释放语义；`0018`/`0023` 严格只读 VirtIO-Blk SFS；`0015` 修正上游 `InputCapability::from_bitmap` 移位溢出与 ARM64 KVM MMIO `ESR_EL2.ISV=0` 中止；`0022` 补齐 `UserPtr::as_c_str` 空指针校验；`0024` 在 `exit_group`/`kill` 时唤醒阻塞兄弟线程并移除过早 `vmar().clear()`。
3. **阻断项**：**0 项**。非阻断观察（`AUNIX_RAM` 未引用常量、直接交叉校验 `record["rounds"]` 与 `serial.log`、补测 `close_cancel`、限制 `sendmsg`/`recvfrom` 控制/缓冲长度及在 `eventfd`/`timerfd` 阻塞路径增加 `Dying` 检查）留待 K-05 E 顺带加固。

## 2. 独立复测与离线验证结果

### 2.1 离线复算与反例（严格 ≤ 10.000 s）

| 命令 | 对象 | 内部耗时（秒） | 墙钟（秒） | 结果 |
|---|---|---:|---:|---|
| `check.py --batch` | 实施批次 `formal01/batch` | 0.719 | 0.776 | 通过（5/5） |
| `controls.py --batch` | 实施批次 `formal01/batch` | 1.354 | 1.409 | 通过（14/14） |
| `unittest tests/test_zcore_arm64_window.py` | 仓内单测 | 0.173 | 0.229 | 通过（5/5） |
| `check.py --batch` | 独立复测 `review159-01/batch` | 0.721 | 0.760 | 通过（5/5） |
| `controls.py --batch` | 独立复测 `review159-01/batch` | 1.401 | 1.441 | 通过（14/14） |

### 2.2 全新五轮串行复测（`review159-01/batch`，门禁 `gate_rc=0` 放行，总墙钟 94.991 s）

| 轮次 | 模式 | QMP `query-kvm` | QEMU PID | 两轮应用 PID | Setup (s) | Handshake (s) | Guest (s) | Cleanup (s) | Total (s) | §10 预算 |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
| `aunix` | `aunix` | `present=true, enabled=true` | 2442566 | 796 / 807 | 6.291 | 0.283 | 12.807 | 0.000 | 19.380 | 通过 |
| `tcg` | `tcg` | `present=true, enabled=false` | 2444734 | 1424 / 1646 | 0.205 | 0.047 | 35.741 | 0.000 | 35.993 | 通过 |
| `kvm1` | `kvm` | `present=true, enabled=true` | 2447765 | 1424 / 1643 | 0.223 | 0.047 | 9.852 | 0.000 | 10.122 | 通过 |
| `kvm2` | `kvm` | `present=true, enabled=true` | 2448228 | 1424 / 1645 | 0.235 | 0.048 | 11.499 | 0.000 | 11.782 | 通过 |
| `kvm3` | `kvm` | `present=true, enabled=true` | 2448472 | 1424 / 1646 | 0.213 | 0.047 | 11.326 | 0.000 | 11.586 | 通过 |

独立视觉目检 `review159-01/batch/kvm1/` 全部 7 张 PNG（`probe_fb.png`、`frame_0.png`、`frame_1.png`、`frame_2.png`、`frame_reset.png`、`frame_closed.png`、`frame_reopen.png`），确认四象限色块、Counter `0 → 1 → 2 → Reset 0 → 空白桌面 → 新 PID 1643 重开 0` 全部真实有效。全部 AC-01～AC-06、V-01～V-07 与 §10 门禁均已满足，同意合入与归档。
