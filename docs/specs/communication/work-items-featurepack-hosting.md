# Work Items FeaturePack 的桌面托管

状态为 active，由 AutoOS [PLAN-092](../../plans/archive/092-autotodo-assembly-and-kanban-retirement.md) 交付（交付 `19a26682fc406ca031e8524e7ff3569b205c40f2` / 复审 `b05450c749567eab973a57189516c7e30c8e7972`）。

## 应用和版本

AutoTodo（`013-todo`）是工作项工作台与 `work-items.fpack/1` 受管服务的提供者。AutoNotes（`015-notes`）通过构建期组件包 `workitemsfp 0.1.0` 与服务端代理接入同一工作项实例与数据根。

| 组件 | 版本或桌面端口 |
|---|---|
| AutoTodo 交付源码 | `cb99beb651491ad0b637c6e6ccbd8f579dd0fb61`（TODO-006 交付 `35104d4eb2d87c05b4ac19f91f3c7e4eaaf43c2e` / 复审 `85c0a98d4aa971795b868b09d937010d62a54cd3`） |
| AutoNotes 交付源码 | `bda3279dfde91a260bb62cc14986f3c85adc49e8`（TODO-006 交付 `41cb5330c8c368f062241815f1152ae24483079d`） |
| UI 构建期组件包 | `workitemsfp 0.1.0`（`auto-todo/src/front/components/`） |
| 服务发布件 | `D:/autostack/auto-todo/target/release/work-items-service.exe`（`sha256: 9c2d66ea260e2e786cac0f3e962cd242aa7ca540316d2c78a20c37c8c5b7efab`） |
| AutoTodo | 前端 17814，受管服务端口 17815，注册 ID `013-todo` |
| AutoNotes | 前端 17818，后端/代理端口 17819，注册 ID `015-notes` |

`apps.manifest` 中的 `013-todo` 条目为唯一服务声明，并启用 `"strict_identity": true`。构建发布入口为 `scripts/build_work_items_service.ps1`，策略签发入口为 `scripts/fp_provision_work_items_policy.{ps1,sh}`。

桌面通过 `GET /api/health` 核验 `interface == "work-items.fpack/1"` 与 `data_root`（`%APPDATA%/auto-todo/data`）。

## 身份和权限

| 消费 App 注册 ID | 主体 | 允许操作 | 作用域 |
|---|---|---|---|
| `015-notes` | `auto-notes` | `query`, `create`, `link`, `set_done`, `get`, `receipt` | 按策略签发的精确文档键（如 `note:n-1`） |

宿主通过 `013-todo.daemon.host.consumer_credentials["015-notes"]` 读取 `fp-policy.json` 中的 `auto-notes` 凭据并向受管消费方注入 `WORK_ITEMS_FP_CRED` 与 `013_TODO_DAEMON`。策略文件按请求读取，缺席或格式非法时默认全拒绝（`permission_denied`）；`git:` 前缀工作项受只读保护（`source_readonly`）。
