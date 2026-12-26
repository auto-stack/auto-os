# 下载 FeaturePack 的桌面托管

状态为 active，由 AutoOS PLAN-082 交付，并由 [PLAN-130](../../plans/archive/130-acs-downloads-reconciliation.md)（ACS-01）完成跨仓策略与契约对账。

## 应用和版本

AutoGet 是桌面下载中心和下载服务的提供者。Explorer 在文件管理器中使用 AutoGet 的
`downloadsfp` 构建时组件。两者的 Vue 界面共用 `downloads.fpack/1` 服务与任务库。

| 组件 | 版本或桌面端口 |
|---|---|
| AutoGet 发布源码 | GET-004 交付 `a37d90e145c77fe2bc85a3dc5a58a30dd63d6635` |
| AutoUI 受管 VM 后端基线 | UI-133 交付 `9e6ef8e12f75450825f229360eea6bd9f716dd70` |
| AutoUI 按 App 授权 | UI-134 发布 `2fe9d5192497e108edd9ab8069a3a8f873942ed7` |
| AutoUI 严格受管服务身份核验 | UI-141（`strict_identity: true`、`AUTO_GET_DAEMON_PID` 与拒绝时陈旧继承键剔除） |
| Explorer 交付 | `e58488df84a1cb6fb10a77445e35cbfc3e07a78f` |
| AutoGet | 前端 17852，独立 VM 代理 17853，下载服务 17854 |
| Explorer | 前端 17840，独立 VM 代理 17841，注册 ID `027-file-manager` |

`apps.manifest` 中的 `auto-get` 条目是唯一服务声明，并启用 `"strict_identity": true`。下载服务由已核对
gitlink 的 AutoGet 发布清单安装到子模块 `dist/downloads-service.exe`。同一清单的桌面 API 客户端
随服务一起校验并安装。Explorer 随自己的 gitlink 交付由 API 契约生成的项目客户端。消费 AutoScape 浏览器下载交接（`autoscape.handoff/1`）时，`dist/downloads-service.exe` 须刷新至含 GET-007 `/api/handoff/*` 路由的版本（如 `auto-get c3ff7e2` 及以上；当前 `dist/` 内 Nov 30 旧发布件仅含 GET-004 路由）。

桌面用 `GET /api/health` 确认 `downloads.fpack/1`。任务与签发文件保存在
`%APPDATA%/auto-get/data`。更新或重新签发时重启受管服务与桌面代理。

## 身份和权限

| 消费 App 注册 ID | 主体 | 任务来源 | 权限 |
|---|---|---|---|
| `auto-get` | `auto-get-center` | `auto-get` | 管理全局任务和来源，本人提交范围为 `Downloads/AutoGet` |
| `027-file-manager` | `auto-explorer` | `explorer` | 提交到授权 Downloads 目录，仅查看和操作自己的任务 |
| `auto-scape` | `auto-scape` | `autoscape` | **默认直提（unified direct-submit）**：向 `Downloads/AutoScape` 直接提交任务（`submit`），并仅查询、控制与查回执本人任务（`get`、`list`、`pause`、`resume`、`cancel`、`retry`、`receipt`）。旧 `/api/handoff/*`（`autoscape.handoff/1`）仅保留为存量机器兼容协议；Explorer 的目录范围覆盖整个 `Downloads`，其自己提交的任务可以落在该子目录，但不可读/控 `auto-scape` 任务 |

### 默认调用路径、兼容协议与存量升级（ACS-01 对账定稿）

1. **默认调用路径（unified direct-submit）**：当前组合 pin（`auto-get 0b49579`、`auto-scape c53af8d`、`auto-explorer 62ed98b`）统一使用 `downloads.fpack/1` 的直接提交接口（`POST /api/submit` + `get`/`list`/`pause`/`resume`/`cancel`/`retry`/`receipt`）。`scripts/fp_provision_downloads_policy.ps1`（Windows，自 `8cef867` 起）与 `scripts/fp_provision_downloads_policy.py`（Linux/跨平台）均默认向 `auto-scape` 签发该权限集。
2. **兼容协议（legacy handoff）**：`downloads-service`（`auto-get 0b49579`）继续保留 `/api/handoff/{prepare,confirm,get,abandon}`（`autoscape.handoff/1`），以便尚未升级策略或旧客户端的机器不发生协议断裂；若存量机器仍为旧 handoff-only 策略，新版 `auto-scape` 直提 `/api/submit` 会被服务具名拒绝（`403 permission_denied`，服务侧 0 新建任务），浏览器按规格释放回退。
3. **存量机器升级路径**：执行 `scripts/fp_provision_downloads_policy.ps1`（Windows）或 `scripts/fp_provision_downloads_policy.py`（跨平台；支持 `--check` 审计与可选 `--keep-legacy-handoff` 过渡）原地原子升级 `fp-policy.json`。升级脚本保留既有三主体合法 64 位十六进制凭据不变，仅补齐 `auto-scape` 的直提与自有任务管理权限；`downloads-service` 的 `PolicyLoader` 逐请求热读策略文件，升级后同一既有凭据立即具备直提能力。
4. **幂等重试与提交未知边界**：`/api/submit` 丢失回复后，以同一 `(owner_principal, request_id)` 重试严格收敛至同一 `task_id`（`created=false`、总任务数 1、落盘数 1）；同 `request_id` 异参返回 `409 conflict`。若客户端在超时窗口（60s）后仍未获知结果而放行浏览器回退：浏览器先落盘时服务以 `destination_exists` 不覆盖失败（磁盘 1 文件）；服务先落盘后再由浏览器回退自动改名时可能产生第二份文件（已按实测单列产品缺陷 `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP`，见 `docs/plans/DEBTS.md`）。
5. **组合对账验证入口**：`DOWNLOADS_SERVICE_BIN=<path> python3 scripts/tests/verify_acs_downloads.py --case all`（Spark Linux ARM64 已对真实 `downloads-service` 验证 V-01..V-06；Windows AMD64 原生 WebView2 真实点击与 `GetExtendedTcpTable` 监听核验保持在目标主机签收边界内）。

宿主通过 `daemon.host.consumer_credentials` 按可信的注册 ID 读取三个
独立的凭据，并在 `"strict_identity": true` 约束下先核验本机 IPv4 回环端口的实际监听进程属于当前受管 `downloads-service.exe` 实例（含 `GetExtendedTcpTable` 唯一回环监听 PID、存活、创建时刻与映像路径），随后与地址一起投递 `AUTO_GET_DAEMON_PID`。各代理进程通过 `AUTO_GET_DAEMON`、`AUTO_GET_DAEMON_PID` 和 `DOWNLOADS_FP_CRED`
接收自己的配置。AutoScape 原生进程同样以 `AUTO_GET_DAEMON` 与 `AUTO_GET_DAEMON_PID` 取得地址与受管监听 PID，凭据键为
`AUTOGET_HANDOFF_CRED`；并在每次带凭据请求前按 TCP 监听表复核该 PID。当服务身份核验失败、冲突或不可达时，受管 VM 代理被桌面启动器具名拒绝，AutoScape 原生进程则经宿主 `host_strip_env` 剔除陈旧继承的地址/PID/凭据键后允许启动并退回浏览器原下载。签发脚本重新运行时复用已存在的有效凭据。未知消费 App
拒绝启动代理。Notes 的旧 `host.credential` 仍可使用。

文件管理器在当前目录提交链接。服务执行目录及任务授权，下载完成后，文件管理器
查询自己的任务并切换到真实保存目录，选中有效的已下载文件。下载中心显示原始任务
ID 并允许按 Explorer 来源筛选。两个代理互不共享进程，服务负责存储与恢复任务。

健康接口会检测不兼容版本和不符合协议的端口占用；相同接口版本下的本机进程身份绑定已由 AutoUI PLAN-141 与本装配联合交付，`OS082-DAEMON-IDENTITY` 已关闭，证据见 `docs/plans/DEBTS.md`。AutoScape PLAN-017 T-03 可消费交付后的 AutoUI/AutoOS 提交、由 `scripts/fp_provision_downloads_policy.ps1` 签发的三主体 `fp-policy.json` 与含 GET-007 交接路由的 `downloads-service.exe`（`auto-get c3ff7e2` 及以上）执行正式桌面产品验收（含 `AUTOSCAPE_REAL_INPUT=1` 真实点击与无受管配置下的原下载落盘）。
