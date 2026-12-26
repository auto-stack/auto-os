# Spec: ACS 剪贴板统一服务与会话策略（`acs.clipboard/1`）

状态：已交付（[PLAN-127](../../plans/archive/127-acs-clipboard-service.md) · ACS-12）
适用对象：AutoOS 桌面宿主（`host/desktop/src/acs_clipboard.rs`、`main.rs`）、Notes、Paint、Explorer 与后续截图出口（ACS-13）
设计依据：[ACS 设计 11 §8.1](../../design/11-autoos-capability-system.md#81-剪贴板-clipboard)

## 1. 部署边界

- 随 `os-desktop` 桌面会话提供，不新增常驻后台 daemon。
- 普通复制粘贴在无 APE 插件、无管理面板、无网络时仍可正常工作。
- 复用 `auto-ui-runtime::ui::clipboard` 文本桥（平台侧媒体桥仍按目标平台分列签收）；历史 `ClipboardTextProvider` / `ClipboardMediaProvider` 调用方通过 `LegacyClipboardAdapter` 保留 `Option<String>` / `bool` / `Vec<PathBuf>` 兼容语义。

## 2. 类型化错误模型

`acs.clipboard/1` 显式区分六类结果，不再将所有失败压扁为 `None` / `false`：

| 错误码 | 含义 |
|---|---|
| `empty` | 当前剪贴板无有效条目 |
| `unsupported_format` | 条目存在，但不包含调用方请求的格式（同时返回 `requested` 与 `available`） |
| `permission_denied` | 跨 `(user_id, session_id)` 访问、缺少对应权限或越界访问未选文件/父目录 |
| `platform_unavailable` | 底层平台剪贴板桥不可用（如无显示服务或写入失败） |
| `stale_revision` | 读取/预览与提交粘贴之间剪贴板已变更（`expected != actual`），禁止悄悄粘贴另一条 |
| `invalid_payload` | 空请求、PNG 签名/IHDR/CRC/64MP/32MB 校验失败，或文件引用指向目录/不存在路径 |

## 3. 单条目多格式、版本固定与最小权限

1. **多格式单条目**：单次 `write_entry` 可同时携带 `text`、`image_png`（逐块遍历 PNG 校验签名、首个 IHDR 及 CRC、非零尺寸、≤64MP、≤32MB、至少一个非空 IDAT 块与末尾零长合法 CRC 的 IEND 且无尾随垃圾字节）与 `file_refs`。消费方通过 `read_preferred` 按优先级协商，或通过 `paste_as_plain_text` 显式取纯文本。
2. **严格单调 Revision 固定与外部覆盖感知**：每次写入、外部平台文本覆盖同步及从历史提升均分配严格单调递增的 `revision: u64`。`inspect_preview` 固定当前版本，后续 `read_preferred` / `paste_as_plain_text` / `takeover_image_attachment` 携带 `expected_revision`；若剪贴板已切换（含外部应用覆盖），必须返回 `stale_revision`。
3. **文件引用最小权限（`FileRefGrant`）**：写入时仅接受存在的常规文件并规范化路径；`FileRefGrant::verify_access` 与服务侧 `verify_file_ref_access` 仅放行选中常规文件精确规范路径，拒绝目录、非常规文件、未选同级文件及含 `..` 的穿越路径。
4. **图片短期引用与消费方接管**：图片入剪贴板后写入会话暂存目录（`clip-img-r<rev>-<sha12>.png`）。Notes / Paint 调用 `takeover_image_attachment` 对 `caller.app_id` 做单段安全文件名清洗并校验 PNG 与 SHA-256 后落盘为消费方自有附件。清空剪贴板、覆盖、历史淘汰或会话退出时，未再被引用的暂存文件立即删除，而已保存的消费方附件保持可读完好。

## 4. 历史策略与故障隔离

- **独立授权**：普通应用默认仅具备 `Read` / `Write` / `Clear`；`HistoryManage` 独立授予可信历史面板与系统设置。
- **默认关闭与会话隔离**：`HistoryPolicy::default().enabled == false`，关闭时普通复制粘贴不受影响。启用后严格按 `(user_id, session_id)` 隔离，受 `max_items` 与 `max_total_bytes` 双上限约束，淘汰最旧条目并回收无引用的暂存图片，支持暂停/恢复、单条删除、清空与会话退出全量清理。
- **敏感与私密来源排除**：标记 `Sensitivity::Protected` 或来自已知私密来源（`PasswordField`、`SecretPrompt`、`PrivateBrowsing` 及已登记 `private_apps`）的条目仍可即时粘贴，但绝不进入历史。对不可识别来源不承诺自动识别敏感内容。
- **面板故障隔离**：历史面板观察者返回错误、断开连接或发生 panic（`catch_unwind` 隔离）时仅累加 `PanelHealth.fault_count`，绝不阻塞或失败普通复制粘贴，后续观察者恢复正常后自动恢复健康状态。
- **有界无内容诊断环（衔接 ACS-14）**：所有剪贴板操作（含失败分支）均写入固定白名单、有界容量（`MAX_AUDIT_EVENTS = 1024`，满弹头并计 `audit_dropped_count`）的 `ClipboardAuditEvent`，严禁记录剪贴板正文、图片内容或完整文件路径。

## 5. 验证入口与平台边界

- Rust 单元测试：`cargo test -p os-desktop -- acs_clipboard`
- 宿主 CLI：`ui-desktop --acs-clipboard-verify --work-dir <dir>`
- 端到端验收脚本：`python3 scripts/tests/verify_acs_clipboard.py --case all`
- **平台签收边界**：Spark Linux ARM64 完成全量 Rust 单测与真实 `ui-desktop` 二进制端到端验证；Windows AMD64 原生桌面 `CF_HDROP`/`CF_DIBV5` 跨进程互操作与 Aunix 纯 Wayland 跨进程系统剪贴板粘贴标注为目标主机待签收。
