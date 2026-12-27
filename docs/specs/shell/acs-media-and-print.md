# Shell 规范：ACS-11 媒体焦点与文档打印输出（`acs.media-focus/1` & `acs.print-output/1`）

- **状态**：已交付（`PLAN-137`，Spark Linux ARM64 双轨独立验真通过；Windows SMTC / Linux MPRIS 硬件按键与实体打印机假脱机输出待目标主机签收）
- **责任仓**：`auto-os`（`host/desktop/src/acs_media_print.rs`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-11](../../roadmaps/autoos-capability-system.md#acs-07)

---

## 1. 验收项 A：媒体焦点与会话控制（`acs.media-focus/1`）

面向 `auto-music`、`auto-video` 等媒体应用：

1. **单焦点仲裁**：任意时刻至多一个活跃会话持有媒体焦点；新会话申请焦点时，原持焦点会话自动降为 `paused_by_focus_loss`，防止多会话争抢播放键。
2. **播放键精准归属**：仅宿主（`desktop-host`）分发的媒体按键（`play`、`pause`、`play_pause`、`next`、`prev`、`stop`）严格只控制当前持焦点会话，非焦点会话状态零变化；无焦点时返回 `no_active_focus`。
3. **输出设备变化恢复**：`headphones_unplugged` / `device_removed` 自动安全暂停正在播放的会话（`paused_for_device_change`）并保留原 `position_ms`；`device_restored` / `output_switched` 切到目标输出设备并按原焦点与精确进度恢复播放。
4. **主体隔离**：非所属应用（且非 `desktop-host`）禁止操纵或关闭他人会话（`principal_mismatch`）。

---

## 2. 验收项 B：纯库预览与平台打印队列（`acs.print-output/1`）

面向 `018-book-reader`、`auto-editor` 等文档/图片应用：

1. **图片与文档预览先走纯库**：`render_document_preview` 为纯进程内无副作用计算，校验格式（`pdf`/`markdown`/`plain`/`png`）、页数、纸张规格与方向并返回分页预览布局，不触碰打印队列或持久化状态。
2. **明确作业归属与幂等去重**：打印作业绑定 `owner_principal`、CSPRNG `job_id` 与 `(owner_principal, idempotency_key)`；跨主体查询、取消或重试均以 `principal_mismatch` 拒绝；同一 `idempotency_key` 在在途/已完成状态下幂等返回原作业，不产生重复作业。
3. **未知结果永不自动二次打印**：当假脱机/硬件返回 `outcome_unknown` 时，重放同 `idempotency_key` 或非显式重打（`explicit_user_reprint == false`）一律闭环拒绝（`unknown_outcome_no_auto_reprint`），物理打印计数不增加；仅当用户核对后显式发起 `explicit_user_reprint == true` 且提供新 `idempotency_key` 时，才创建关联 `replaces_job_id` 的新作业。

---

## 3. 安全存储、CLI 与两项独立验收

- 持久化安全：`media-focus-state.json` 与 `print-output-state.json` 彼此独立；`0o700`/`0o600` 私有权限、Unix `(dev, ino)` TOCTOU 校验、内核 `File::try_lock()`、全祖先链防符号链接/`..`、持久化不变量校验 + `.corrupt.bak`、资源上限与无内容审计日志（不记录曲目名、文档标题或路径）。
- CLI 入口：
  - `ui-desktop --acs-media-op --state-dir <dir> --op <...>`
  - `ui-desktop --acs-print-op --state-dir <dir> --op <...>`
  - `ui-desktop --acs-media-print-verify --state-dir <dir> --track <media|print|all>`
- 独立验真脚本：`scripts/tests/verify_acs_media_print.py --track media`（M-01..M-04）与 `--track print`（P-01..P-04）。

---

## 4. 平台签收边界

| 平台 | 已验证范围 | 边界说明 |
|---|---|---|
| **Spark Linux ARM64** | `cargo test -p os-desktop -- acs` 全量单测；`verify_acs_media_print.py` 分 `--track media`（M-01..M-04）与 `--track print`（P-01..P-04）两项独立多进程实测。 | 无物理蓝牙耳机热插拔硬件中断与真实 CUPS/Windows Spooler 纸张驱动输出。 |
| **Windows AMD64 / Aunix 原生桌面** | 媒体焦点仲裁、设备变化恢复、纯库预览与防未知结果二次打印契约已对齐 `acs.media-focus/1` 与 `acs.print-output/1`。 | Windows SMTC / Linux MPRIS 硬件按键桥接与实体打印机假脱机后端接入保持在目标主机签收边界内。 |
