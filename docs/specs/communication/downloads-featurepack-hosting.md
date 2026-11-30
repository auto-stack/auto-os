# 下载 FeaturePack 的桌面托管

状态为 active，由 AutoOS PLAN-082 交付。

## 应用和版本

AutoGet 是桌面下载中心和下载服务的提供者。Explorer 在文件管理器中使用 AutoGet 的
`downloadsfp` 构建时组件。两者的 Vue 界面共用 `downloads.fpack/1` 服务与任务库。

| 组件 | 版本或桌面端口 |
|---|---|
| AutoGet 发布源码 | GET-004 交付 `a37d90e145c77fe2bc85a3dc5a58a30dd63d6635` |
| AutoUI 受管 VM 后端基线 | UI-133 交付 `9e6ef8e12f75450825f229360eea6bd9f716dd70` |
| AutoUI 按 App 授权 | UI-134 发布 `2fe9d5192497e108edd9ab8069a3a8f873942ed7` |
| Explorer 交付 | `e58488df84a1cb6fb10a77445e35cbfc3e07a78f` |
| AutoGet | 前端 17852，独立 VM 代理 17853，下载服务 17854 |
| Explorer | 前端 17840，独立 VM 代理 17841，注册 ID `027-file-manager` |

`apps.manifest` 中的 `auto-get` 条目是唯一服务声明。下载服务由已核对
gitlink 的 AutoGet 发布清单安装到子模块 `dist/downloads-service.exe`。同一清单的桌面 API 客户端
随服务一起校验并安装。Explorer 随自己的 gitlink 交付由 API 契约生成的项目客户端。

桌面用 `GET /api/health` 确认 `downloads.fpack/1`。任务与签发文件保存在
`%APPDATA%/auto-get/data`。更新或重新签发时重启受管服务与桌面代理。

## 身份和权限

| 消费 App 注册 ID | 主体 | 任务来源 | 权限 |
|---|---|---|---|
| `auto-get` | `auto-get-center` | `auto-get` | 管理全局任务和来源，本人提交范围为 `Downloads/AutoGet` |
| `027-file-manager` | `auto-explorer` | `explorer` | 提交到授权 Downloads 目录，仅查看和操作自己的任务 |
| `auto-scape` | `auto-scape` | `autoscape` | 只能交接浏览器下载意图（准备、确认、查询、放弃），交接目标限 `Downloads/AutoScape`，仅查看自己的任务；Explorer 的目录范围覆盖整个 `Downloads`，其自己提交的任务可以落在该子目录 |

宿主通过 `daemon.host.consumer_credentials` 按可信的注册 ID 读取三个
独立的凭据。各代理进程通过 `AUTO_GET_DAEMON` 和 `DOWNLOADS_FP_CRED`
接收自己的配置。AutoScape 原生进程同样以 `AUTO_GET_DAEMON` 取得地址，凭据键为
`AUTOGET_HANDOFF_CRED`。签发脚本重新运行时复用已存在的有效凭据。未知消费 App
拒绝启动代理。Notes 的旧 `host.credential` 仍可使用。

文件管理器在当前目录提交链接。服务执行目录及任务授权，下载完成后，文件管理器
查询自己的任务并切换到真实保存目录，选中有效的已下载文件。下载中心显示原始任务
ID 并允许按 Explorer 来源筛选。两个代理互不共享进程，服务负责存储与恢复任务。

健康接口会检测不兼容版本和不符合协议的端口占用。相同接口版本下的本机进程
身份绑定由 `OS082-DAEMON-IDENTITY` 跟踪，见 `docs/plans/DEBTS.md`。
