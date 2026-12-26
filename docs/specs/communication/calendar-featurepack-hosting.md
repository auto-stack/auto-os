# Calendar FeaturePack 的桌面托管（`calendar.fpack/1`）

状态：active（与 [work-items-featurepack-hosting.md](work-items-featurepack-hosting.md) 双向对称，形成 AutoOS 系统级日历与工作项协同网格）。

## 应用和端口

AutoCalendar（`016-calendar`）是系统级日历工作台与 `calendar.fpack/1` 受管服务的提供者。AutoTodo（`013-todo`）与 AutoNotes（`015-notes`）通过 `calendarfp 0.1.0` 构建期 UI 组件包（`MiniCalendarWidget` + `FpCalendarAgendaPanel`）与服务端 fail-closed 代理接入同一系统日历数据根。

| 组件 | 端口与位置 |
|---|---|
| AutoCalendar（提供者） | 前端 `17820`，受管服务端口 `17821`，注册 ID `016-calendar` |
| AutoTodo（消费者） | 前端 `17814`，后端端口 `17815`，注册 ID `013-todo` |
| AutoNotes（消费者） | 前端 `17818`，后端端口 `17819`，注册 ID `015-notes` |
| UI 构建期组件包 | `calendarfp 0.1.0`（`apps/auto-calendar/src/front/components/`） |
| 策略签发脚本 | `scripts/fp_provision_calendar_policy.sh` |

`apps.manifest` 中 `016-calendar.daemon` 声明 `"health_interface": "calendar.fpack/1"` 与 `"strict_identity": true`，桌面通过 `GET /api/health` / `POST /api/fp/v1/health` 核验服务身份与 `data_root`。

## 身份和权限

| 消费 App 注册 ID | 主体 | 允许操作 | 作用域 |
|---|---|---|---|
| `013-todo` | `auto-todo` | `query_range`, `quick_create`, `get`, `receipt` | `calendar:read`, `calendar:write`, `calendar:agenda` |
| `015-notes` | `auto-notes` | `query_range`, `quick_create`, `get`, `receipt` | `calendar:read`, `calendar:agenda` |

宿主通过 `016-calendar.daemon.host.consumer_credentials` 读取 `<data_root>/fp-policy.json` 对应主体凭据，向受管消费方注入 `CALENDAR_FP_CRED` 与 `016_CALENDAR_DAEMON`。策略缺席或非法时 fail-closed 拒绝（`permission_denied`），`recovery_unproven` 状态下拒绝所有写入。
