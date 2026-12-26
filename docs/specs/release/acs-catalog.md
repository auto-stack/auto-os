# ACS 版本目录与发行快照规范

状态：已交付（[PLAN-114](../../plans/archive/114-acs-release-catalog.md) · ACS-16A）
适用对象：AutoOS 发行流水线、系统设置与桌面宿主（PLAN-115）、中英文官网（auto-lang/PLAN-1465）、ACS Studio（auto-acs-studio/PLAN-001）
设计依据：[11 · ACS 体系设计 §9.3](../../design/11-autoos-capability-system.md#capability-directory)、[12 · ACS Studio 产品设计](../../design/12-acs-capability-center.md)

## 1. 产物与 Schema

生成器入口：`scripts/build_acs_catalog.py`。每次成功构建产出两份结构化文件：

| 产物 | Schema | 用途 | 分发边界 |
|---|---|---|---|
| `acs-catalog.public.json` | `acs.catalog.public/1` | 官网、系统设置与 ACS Studio 共同读取的离线公开快照 | 可随发行包与网站公开分发，仅含白名单公开字段 |
| `acs-catalog.internal.json` | `acs.catalog.internal/1` | 发行构建来源、提供方提交、证据报告与公开文件 SHA-256 映射 | 仅留发行内部审计，不随公开渠道分发 |

输入文件采用 `acs.release-input/1`。`data_class` 仅允许 `release`（正式构建默认唯一接受值）或 `fixture`（仅显式 `--allow-fixture` 允许）；`planning`、`prototype`、`draft`、`sample_only` 一律拒绝。

## 2. 记录唯一身份与分类

公开快照中的每条能力操作记录由九元组唯一标识：

`(version, target_os, target_arch, host, capability_key, operation, contract_version, provider, access_mode)`

- `access_mode` 枚举：`service`、`static_link`、`dynamic_link`、`ape`、`ui_brick`。
- `delivery_model` 枚举：`platform_delegated`（平台代办，如 `screenshot`、`clipboard`）、`builtin`（宿主内置，如 `syslog`、`settings`）、`optional_install`（可选安装，如 `notes`、`work-items`、`quick-lookup`、`install`）、`on_demand_service`（按需服务，如 `downloads`）。
- 没有独立桌面应用的能力允许 `app_id: null`（例如 `clipboard`、`screenshot`、`install`）；非空 `app_id` 必须存在于冻结的 `manifest_apps` 活跃集合中，否则作为孤立入口拒绝。
- 冻结的提供方和能力键均须有操作声明。一个能力可有多个提供方，取操作本身的 `provider` 确认身份。未提供的操作要显式声明并给出原因。
- 外部旧键与中文/英文别名通过 `legacy_names` 和 `studio_search_terms` 保留兼容（例如 `todo` 检索 `work-items`）。

## 3. 支持状态判定规则

声明输入严禁预设 `status`、`support_status`、`supported`、`force_supported` 或 `support_override`（伪造支持标记一律拒绝）。支持状态仅由生成器按同版验收证据计算：

| 条件 | 生成的 `support_status` | 约束 |
|---|---|---|
| 声明 `availability_declared: "not_provided"` | `unsupported` | 必须附非空 `unsupported_reason` |
| 存在同版本九元组 `verdict: "pass"` 证据，且 `interface_tier: "general"` | `supported` | 记录 `evidence_digest` |
| 存在同版本 `verdict: "pass"` 证据，且 `interface_tier: "preview"` | `preview` | 不得标记为通用 `supported` |
| 存在同版本 `verdict: "pass"` 证据，且 `interface_tier: "host_only"` | `host_only` | 不得标记为通用 `supported` |
| 存在同版本 `verdict: "fail"` 证据 | `unsupported` | 附失败原因 |
| 缺少同版本证据或 `verdict: "pending"` | `pending_verification` | 正常构建成功，`evidence_digest: null` |

跨版本证据（`evidence.version != release.version`）与无对应声明的孤立证据均直接阻止构建。

## 4. 隐私边界与确定性重建

- **白名单与扫描**：公开记录仅允许固定公开字段集合；任何敏感键名（如 `token`、`credential`、`secret`、`host_path`、`local_path`、`internal_notes`、`pid` 等）及本机绝对路径（`/home/...`、`/Users/...`、`C:\...`、`D:/...`、`file://`、`\\...`）均在构建和读回校验时拒绝。制品与契约仅使用无 `..`、无 URI scheme 的相对 POSIX 引用。读取时还核对能力、目标、操作及嵌套字段，拒绝状态与接口层级或摘要冲突的记录。示例以 `(id, ref)` 去重检查，`verified` 只接受布尔值。
- **确定性编码**：所有列表按规范键排序，输出为 UTF-8、LF 换行、键排序的规范 JSON，不包含生成时间戳或构建机标识。倒序输入重建必须产生逐字节一致的 SHA-256。
- **完整性与原子替换**：公开文件内含 `integrity.content_sha256`（对非 `integrity` 主体规范字节计算），并伴随整文件 SHA-256 摘要。写入使用同目录临时文件 + `fsync` + `os.replace`；输入与各输出必须分开。单写者先暂存所有文件、备好旧伴随文件，再依次替换内部清单、摘要和公开 JSON。校验或暂存失败不替换旧版，替换报错时回滚已写伴随文件。每次替换只保证单文件原子性。异常断电或并发读取时需要用可信摘要验证同版文件，失败则保留已验证版本。

## 5. 消费者投影与样本交接

`scripts/build_acs_catalog.py` 提供无硬编码能力常量的三端投影函数：

- `project_for_website`：双语能力项、锚点、全量支持矩阵、限制及基于正式制品可用性的 `install_button_allowed`。
- `project_for_settings`：按 `(target_os, target_arch, host)` 过滤的平台支持、交付形态、限制与 Studio 跳转路由。
- `project_for_studio`：离线图鉴模型、多语言与旧名检索词、接入方式与操作明细。

三端投影都保留 `data_class`、操作级提供方、交付形态、接口层级、支持判定和限制。样本中的安装资格仅供测试，生产展示还要核实正式制品。读取示例默认核对同目录同名 `.sha256`，缺失、空白或不匹配即退出。生产使用经发行渠道确认的版本和整文件摘要，内嵌摘要仅作内容一致性校验。

双版本可分发测试样本位于 `scripts/tests/fixtures/acs/snapshots/{v0.5.0,v0.6.0-rc1}/`，配套读取示例见 `scripts/examples/read_acs_catalog.py`，定向验证入口为 `scripts/tests/test_acs_catalog.py`。
