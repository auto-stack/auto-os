# Shell 规范：ACS-02 多依赖服务发现与冷启动协调（`acs.discovery/1`）

- **状态**：已交付（`PLAN-131`，已归档）
- **责任仓**：`auto-os`（桌面宿主协调器 `host/desktop/src/acs_discovery.rs` + 清单 `apps.manifest`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-02](../../roadmaps/autoos-capability-system.md#acs-01)
- **前置依赖**：[下载服务 FeaturePack 托管契约](../communication/downloads-featurepack-hosting.md)、`auto-ui` 单依赖宿主后端（`auto-ui-tools/src/desktop_backends.rs`）

---

## 1. 目标与问题背景

既有 `pac.at`（`daemon: "<id>"`）与 `auto-ui` 注册表仅支持**单一**后台服务依赖，在多能力协作的样本应用中暴露出三个缺口：

1. `015-notes` 声明自身 `015-notes` 后台且依赖 `workitemsfp`，但冷启时无法同时拉起 `013-todo` 并注入 `013_TODO_DAEMON` 与 `WORK_ITEMS_FP_CRED`；
2. `016-calendar` 消费 `workitemsfp`（且已在 `013-todo.daemon.host.consumer_credentials` 登记 `auto-calendar` 主体），但此前未声明任何 `daemon` 依赖；
3. `018-book-reader` 仅声明 `015-notes`，无法同时以可选方式发现 `auto-lookup`（`quick-lookup.fpack/1`，且 `auto-lookup.daemon.host.consumer_credentials` 已登记 `018-book-reader`）。

此外，既有 `scripts/tests/verify_autotodo_assembly.py` 存在两项覆盖边界缺口：
- 硬编码 Windows 路径（`D:/autostack/...`），无法在 Spark Linux 宿主运行；
- 通过 `spawn_exe(...)` **手工预先启动** `work-items-service.exe`，未能验证"桌面直接冷启应用自动拉起多依赖服务并保证单实例复用"的真实冷启动路径。

本规范定义 `acs.discovery/1` 多依赖声明扩展、每作用域单活跃实例协调、可选降级与必填拒启、四类安全护栏以及兼容既有单依赖应用的解析规则。

---

## 2. `apps.manifest` 多依赖声明与向后兼容

### 2.1 可选字段 `daemon_deps`

在 `apps.manifest` 的每个 `apps[]` 条目上，新增向后兼容的可选字段 `daemon_deps`：

```json
"daemon_deps": [
  { "daemon": "015-notes", "required": true },
  { "daemon": "013-todo",  "required": false }
]
```

| 字段 | 类型 | 缺省 | 约束 |
|------|------|------|------|
| `daemon` | `string` | 必填 | 必须对应 `apps.manifest` 中已声明 `daemon` 段的某项 `id`；同一应用内不得重复 |
| `required` | `bool` | `true` | `true` 表示缺席/异常时拒绝启动应用；`false` 表示缺席/异常时按 `optional_degraded` 降级 |

向后兼容保证：
- `auto-ui` 的 `OsManifestApp` 不启用 `deny_unknown_fields`，自动忽略未知字段 `daemon_deps`，既有编译器与单依赖启动路径零回归；
- 样本应用登记：
  - `015-notes`：`[{ "daemon": "015-notes", "required": true }, { "daemon": "013-todo", "required": false }]`
  - `016-calendar`：`[{ "daemon": "013-todo", "required": false }]`
  - `018-book-reader`：`[{ "daemon": "015-notes", "required": false }, { "daemon": "auto-lookup", "required": false }]`
- 原单依赖应用（如 `027-file-manager`、`auto-get` 等）**不修改** `apps.manifest`；协调器按如下回退序解析：
  1. 若 `apps.manifest` 对该应用声明了非空 `daemon_deps` → `mode = "multi_dep"`；
  2. 否则若传入传统 `pac.at` 的 `legacy_pac_daemon` → `mode = "legacy_single_dep"`（单条 `required: true`）；
  3. 否则若应用自身在 `apps.manifest` 声明了 `daemon` → `mode = "legacy_single_dep"`（单条自身 `required: true`）；
  4. 若应用未在 `apps.manifest` 登记且无 `legacy_pac_daemon` → 闭环拒绝（`not_declared`）。

---

## 3. 每作用域单活跃实例协调

### 3.1 作用域标识（`ScopeIdentity`）

每个服务实例的唯一作用域四元组为：

```text
scope = (user_lower, instance_key_or_daemon_id, port, normalized_expanded_data_root)
scope_hash = sha256("user=...|key=...|port=...|root=...")[..16]
```

### 3.2 独占锁 + 二次探活 + 原子标记

协调器对目标端口执行以下串行化协议（位于 `scope_dir`）：

1. **主体授权与凭据预检**：在碰端口或拉起子进程前，先执行静态预检（全量依赖跨键冲突校验、必填依赖清单合法性与主体登记校验），再核验 `consumer_credentials[consumer_app_id]` 与 `fp-policy.json`（拒 `..` 路径穿越、拒符号链接/非常规文件、64 KiB 上限、拒 UTF-8 BOM、拒非法 JSON、拒重复主体、拒非 64-hex 凭据），未授权或静态冲突调用在进入端口锁与任何子进程 spawn 前即快速拒绝（`principal_denied` / `credential_unavailable` / `env_key_collision`）。
2. **获取端口内核独占锁**：在校验 `scope_dir` 无 `..` 且非符号链接后，对 `port-<p>.lock`（拒绝符号链接）使用操作系统内核独占锁（`std::fs::File::try_lock`，即 Linux `flock` / Windows `LockFileEx`），在 `ready_timeout_ms` 内轮询获取；进程退出或崩溃时由内核自动释放锁，彻底消除删锁竞态与陈旧锁误删。
3. **锁内健康探活**：通过同步 `TcpStream` 请求 `GET /api/health`（全流程硬超时、重试 `EINTR`、支持 `Content-Length` 提前结束与 HTTP/1.1 `Transfer-Encoding: chunked` 解码、上限 8 KiB、兼容双层 JSON 字符串信封、严格要求 `status == "ok"` 且 `interface == expected`）：
   - `Ready`：以非常规/符号链接拒绝与 64 KiB 上限读取 `port-<p>.instance.json` 核验：
     - `marker.port != def.port` → 拒绝 `stale_or_unmanaged_instance`；
     - `marker.scope_hash != scope.scope_hash` → 拒绝 `instance_scope_mismatch`；
     - 进程存活与 PID 复用防线：Linux 下读取 `/proc/<pid>/stat` 校验非 `Z`/`X` 态且第 22 字段 `process_start_time` 与标记一致，失配或非存活 → 拒绝 `stale_or_unmanaged_instance`；
     - 若 `strict_identity == true`：缺标记、缺 `process_start_time`、标记 `health_interface` 不一致、或标记 `executable_path` 为空/与清单 `bin` 不一致 → 拒绝 `stale_or_unmanaged_instance`；
     - 校验全部通过 → 复用该活跃实例（`reused = true`，`generation` 不变）。
   - `WrongInterface` → 拒绝 `wrong_interface`（绝不复用、绝不重启覆写、绝不投递凭据）。
   - `NotReady` / `BadBody` → 拒绝 `occupied_elsewhere`。
   - `NoListener`：
     - 读取旧标记的 `generation`（若有），删除残留陈旧标记；
     - 校验 `bin` 存在且为普通文件（Windows 下无后缀自动回退 `.exe`），先注入 `daemon.env` 再以权威顺序注入端口变量（`env_port` 或 `<DAEMON_PREFIX>_BACK_PORT`，清单禁止在 `daemon.env` 中覆写端口键）后冷启动子进程；
     - 在 `ready_timeout_ms` 内轮询子进程存活与 `/api/health`；若提前退出报 `spawn_failed`，若返回错误接口立即终止并回收子进程报 `wrong_interface`，若超时立即终止并回收子进程报 `ready_timeout`；
     - 就绪后以 `create_new(true)` + 原子序号写同目录 `.tmp` 并 `rename` 至非符号链接目标 `port-<p>.instance.json`（记录 `process_start_time` 与 `generation = prev_gen + 1`）；若写标记失败立即 `kill + wait` 终止并回收子进程，杜绝孤儿监听；成功后启动轻量回收线程防止长驻宿主产生僵尸进程。
4. **释放独占锁**：`PortLockGuard` 释放持有的 `File` 句柄，由内核自动解锁（不 unlink 锁文件）。

---

## 4. 环境变量合并、剥离与可选降级

1. **先剥离再注入（`AppLaunchPlan::apply_to_command`）**：
   - 协调器预先收集该应用**全部已声明依赖**（含成功与降级/失败项）的 `<DAEMON>_DAEMON`、`<DAEMON>_DAEMON_PID`、`host.env` 键以及所有凭据 env 键放入 `strip_env_keys`；
   - 启动应用子进程前严格按序执行：`1. env_remove(strip_env_keys)` → `2. env(public_env)`（仅当 `launched == true`）→ `3. env(secret_env)`（仅当 `launched == true`）。
2. **可选依赖降级**：当 `required: false` 的依赖返回任何错误时，记录 `DependencyResolution::OptionalDegraded { daemon, error_code, reason }`，不注入其任何 env/凭据，且其键保留在 `strip_env_keys` 中以清除父环境残留；主应用照常启动（`launched = true`）。
3. **必填依赖拒启**：任一 `required: true` 依赖失败，或跨依赖发生环境变量键冲突（`env_key_collision`）时，立即返回 `launched = false`，清空 `public_env` 与 `secret_env`，并保留全部 `strip_env_keys`。
4. **零明文凭据外泄**：
   - `daemon.env` 与 `daemon.host.env` 禁止出现疑似凭据键名（`cred`/`token`/`secret`/`passwd`/`password`/`apikey`/`api_key`）或长度 ≥ 32 偶数位纯十六进制值（`secret_in_public_env`）；
   - `AppLaunchPlan::secret_env` 标记 `#[serde(skip_serializing)]`，JSON 输出与诊断日志中仅出现 `credential_fingerprints`（`sha256:<12>`）。

---

## 5. 宿主 CLI 与验真入口

`host/desktop`（`ui-desktop`）暴露两条无 GUI 副作用的 CLI 子命令：

1. **静态清单审计**：
   ```bash
   ui-desktop --acs-discovery-audit --manifest <path/to/apps.manifest>
   ```
   校验全部 `daemon` 定义合法性、端口无重复、全部 `daemon_deps` 目标存在、无重复依赖、`consumer_credentials` 主体登记完整，以及同一应用跨依赖无环境变量键冲突。

2. **真实冷启动与单实例解析**：
   ```bash
   ui-desktop --acs-discovery-resolve \
     --manifest <path/to/apps.manifest> \
     --scope-dir <isolated-scope-dir> \
     --app <app-id> \
     [--legacy-daemon <daemon-id>] \
     [--user <user-id>]
   ```
   执行真实端口锁、健康探活、按需冷启动子进程与凭据指纹解析，输出结构化 JSON。

端到端验真脚本：`scripts/tests/verify_acs_discovery_multidep.py`（V-01..V-06，覆盖冷启动三样本应用、并发单实例锁竞争、可选降级与必填拒启、错版本/错主体/未受管/异域实例拒绝与死 PID 陈旧标记回收、原单依赖兼容、真实 `apps.manifest` 审计）。

---

## 6. 平台签收边界

| 平台 | 已验证范围 | 边界说明 |
|------|------------|----------|
| **Spark Linux ARM64** | 全量 `cargo test -p os-desktop -- acs` 单元/护栏测试；`ui-desktop --acs-discovery-resolve` 真实 OS 子进程冷启动、跨进程锁并发、`/proc/<pid>/stat` 存活与僵尸检测、真实 `apps.manifest` 审计（`V-01..V-06`）。 | 无 Windows 桌面会话与 `GetExtendedTcpTable`。 |
| **Windows AMD64 原生桌面** | 清单兼容与跨平台锁/标记协议已对齐。 | Windows 原生桌面 GUI 冷启动窗口拉起、`GetExtendedTcpTable` 端口-PID 反查核验与 `%APPDATA%` 真机实测需在 Windows 宿主完成签收。 |
