# Spec: ACS 系统日志统一接入与首批 P0 联合验收（`acs.syslog/1`）

状态：已交付（[PLAN-129](../../plans/archive/129-acs-syslog-and-p0-joint.md) · ACS-14）
适用对象：AutoOS 桌面宿主（`host/desktop/src/acs_syslog.rs`、`main.rs`）、ACS-12 剪贴板、ACS-13 截图、Notes、`auto-syslog` 查看器与系统设置
设计依据：[ACS 设计 11 §8.3 / §8.4](../../design/11-autoos-capability-system.md#83-系统日志-syslog)

## 1. 部署边界与既有日志环兼容

- 随 `os-desktop` 桌面会话提供，不新增常驻后台 daemon；关闭查看器或禁用 APE 插件均不影响业务与写入。
- 保留既有 [AutoUI 日志环](../../../auto-ui/crates/auto-ui-runtime/src/ui/syslog.rs)（1000 条）与 `auto-syslog` 查看器；每条获准写入的 `acs.syslog/1` 结构化事件自动以精简允许字段摘要镜像入环。

## 2. 最小允许字段清单与隐私红线

每条结构化事件 `SyslogEvent` 仅允许以下固定字段，且 `source` 由宿主依据 `CallerContext.app_id` 强归因，调用方不可伪造：

| 字段 | 约束 |
|---|---|
| `seq` / `timestamp_ms` / `duration_ms` | 单调序号、UTC 毫秒时间戳与操作耗时 |
| `level` | `info` / `warn` / `error` |
| `source` | 宿主归因的真实应用 ID |
| `capability` / `op` / `result_code` | ASCII 白名单标识符，禁止路径分隔符、查询参数、凭据字样与正文 |
| `correlation_id` | 无内容单调关联 ID（严禁由内容哈希派生） |
| `task_id` | 可选不透明任务 ID（业务回执仍归服务持有） |

- 不合规字段自动脱敏替换为安全回退码并标记 `field_sanitized = true`，严禁将剪贴板正文、图片内容、文档正文、完整文件路径、带参数 URL 或凭据写入日志环或导出文件。
- 旧自由文本日志经 `record_legacy_free_text` 显式标记 `requires_review = true`，默认从导出结果中排除并在导出预览报告 `legacy_excluded_count`。

## 3. 非阻塞写入、限速与按用户本地轮转

- **非阻塞写入**：写入失败、单来源限速丢弃、环满弹头或本地轮转磁盘故障均计入 `WriteOutcome` 与 `SyslogStats`，绝不阻塞或中断业务调用方。
- **高频限速**：按来源维护滑动时间窗（默认 `1000ms` / `64` 条），超限丢弃并累计 `rate_dropped_total` 与 `rate_dropped_by_source`。
- **本地轮转默认关闭**：会话内仅驻留有界 FIFO 内存环；具备 `ManageRetention` 权限的宿主/设置按用户开启后，强制 `max_segment_bytes`、`max_total_bytes` 与 `max_age_ms` 淘汰，并提供 `clear_persisted_logs()` 一键清空。

## 4. 主体隔离、跨能力关联与导出前预览

- **权限分离**：普通应用仅具 `Write` / `ReadOwn`（`caller.app_id` 须为规范白名单标识符，拒绝空白填充绕过）；系统查看器获授 `ReadCrossApp`；跨应用导出需独立 `Export` 权限；轮转配置需 `ManageRetention`；跨能力审计接入与关联登记仅授予可信宿主主体（`HostIngest`）。
- **跨能力关联**：直接截图收存 Notes 传播同一 `correlation_id` 并由可信宿主调用 `link_participant_correlation` 为 Notes 登记有界关联参与权（普通应用自填他人 `correlation_id` 或 `corr-redacted` 绝不获得跨主体读权）；经外部剪贴板重新粘贴开启新 `correlation_id`，不靠内容哈希追踪。
- **导出前预览**：导出必须先调用 `preview_export` 核对范围与条目数（含主体隔离的旧自由文本排除计数），取得绑定调用方、具容量与 TTL 上限的单次 `preview_token` 后再执行 `commit_export`（拒绝路径 `..` 穿越与写入成功后令牌重放）。

## 5. 验证入口与平台边界

- Rust 单元测试：`cargo test -p os-desktop -- acs_syslog`
- 宿主 CLI：`ui-desktop --acs-syslog-verify --work-dir <dir>`、`ui-desktop --acs-p0-joint-verify --work-dir <dir>`
- 专项与联合验收脚本：`python3 scripts/tests/verify_acs_syslog.py --case all`
- **平台签收边界**：Spark Linux ARM64 完成 ACS-14 专项与 Design 11 §8.4 联合验收全量自动化验证（无 APE 插件）；Windows AMD64 原生桌面组合与 Aunix Wayland 实机组合待目标主机签收。
