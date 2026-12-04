# Work Items FeaturePack 的桌面托管

状态为 active，由 AutoOS [PLAN-092](../../plans/archive/092-autotodo-assembly-and-kanban-retirement.md) 交付，并由 [PLAN-094](../../plans/archive/094-autotodo-phase2-hosting-and-calendar-assembly.md) 扩展支持 Phase 2 日程与第二个受管消费方 `016-calendar`。

## 应用和版本

AutoTodo（`013-todo`）是工作项工作台与 `work-items.fpack/1` 受管服务的提供者。AutoNotes（`015-notes`）通过构建期组件包与服务端代理接入，AutoCalendar（`016-calendar`）通过 `workitemsfp 0.2.0` 与服务端代理接入同一工作项实例与数据根。

| 组件 | 版本或桌面端口 |
|---|---|
| AutoTodo 交付源码 | `a46eb629f310edc357a8635be212ca0cfc8de851`（TODO-007～009 交付与归档） |
| AutoNotes 交付源码 | `bda3279dfde91a260bb62cc14986f3c85adc49e8`（TODO-006 交付 `41cb5330c8c368f062241815f1152ae24483079d`） |
| AutoCalendar 交付源码 | `cf3f5a7027da73f5db74fd6c86880e0dd55ad013`（TODO-009 交付 `74e04bdd052c62ff16dea09ff51407490a856341`） |
| UI 构建期组件包 | `workitemsfp 0.2.0`（`auto-todo/src/front/components/`） |
| 服务发布件 | `D:/autostack/auto-todo/target/release/work-items-service.exe`（`sha256: 1625f7e7c02a47d155adf8ae3388fb320adc9d23cb68d01d8fed92947ecb1c60`） |
| AutoTodo | 前端 17814，受管服务端口 17815，注册 ID `013-todo` |
| AutoNotes | 前端 17818，后端/代理端口 17819，注册 ID `015-notes` |
| AutoCalendar | 前端 17820，后端/代理端口 17821，注册 ID `016-calendar` |

`apps.manifest` 中的 `013-todo` 条目为唯一服务声明，并启用 `"strict_identity": true`。构建发布入口为 `scripts/build_work_items_service.ps1`，策略签发入口为 `scripts/fp_provision_work_items_policy.{ps1,sh}`。

桌面通过 `GET /api/health` 核验 `interface == "work-items.fpack/1"` 与 `data_root`（`%APPDATA%/auto-todo/data`）。

## 身份和权限

| 消费 App 注册 ID | 主体 | 允许操作 | 作用域 |
|---|---|---|---|
| `015-notes` | `auto-notes` | `query`, `create`, `link`, `set_done`, `get`, `receipt`, `unlink` | 按策略签发的精确文档键（如 `note:n-1`） |
| `016-calendar` | `auto-calendar` | `query_schedule`, `schedule_create`, `reschedule`, `set_done`, `get`, `receipt`, `unlink` | `calendar:schedule` |

宿主通过 `013-todo.daemon.host.consumer_credentials["015-notes"]` 与 `013-todo.daemon.host.consumer_credentials["016-calendar"]` 读取 `fp-policy.json` 中的对应主体凭据并向受管消费方注入 `WORK_ITEMS_FP_CRED` 与 `013_TODO_DAEMON`。策略文件按请求读取，缺席或格式非法时默认全拒绝（`permission_denied`）；`git:` 前缀工作项受只读保护（`source_readonly`）。
