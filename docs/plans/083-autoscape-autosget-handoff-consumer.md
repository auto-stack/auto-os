---
plan_id: PLAN-083
status: executing
feature_name: AutoScape 作为 AutoGet 交接消费 App
author: [Codex]
created_at: 2026-12-01
updated_at: 2026-12-01
plan_revision: 1
current_step: 1
total_steps: 2
depends_on: ["PLAN-082", "auto-get/PLAN-007", "auto-scape/PLAN-015"]
supersedes_spec_components: [docs/specs/communication/downloads-featurepack-hosting.md]
new_spec_components: []
touched_goals: []
---

# [PLAN-083] AutoScape 作为 AutoGet 交接消费 App

## 0. 变更摘要

AutoOS 把 AutoScape 登记为共享下载服务的第三个消费 App：启动前确保 `auto-get` daemon 就绪，按注册 ID 向 AutoScape 原生进程投递服务地址和 `auto-scape` 主体的凭据。AutoScape 只能交接浏览器下载意图。

## 1. 目标与授权

本计划是 [AutoGet PLAN-007](../../../../auto-get/docs/plans/007-browser-download-handoff.md) T-03 的联合前置。2026-12-01 用户在 PLAN-007 的交付目标中选择扩展授权，由同一目标在各仓立项交付；目标、验收与预算不变。

## 2. 改动

- `apps.manifest`：`auto-scape` 条目声明 `"daemon": "auto-get"`；`auto-get` 的 `daemon.host.consumer_credentials` 增加 `auto-scape`（键 `AUTOGET_HANDOFF_CRED`，主体 `auto-scape`）。
- `scripts/fp_provision_downloads_policy.ps1`：签发第三个主体 `auto-scape`（来源 `autoscape`，仅 `handoff_*` 与只读任务操作，目录 `Downloads/AutoScape`），三个凭据互不相同。
- 规范增量 SD-01：`docs/specs/communication/downloads-featurepack-hosting.md` 的身份表与投递键。

## 3. 证据

- 2026-12-01：`fp_provision_downloads_policy.ps1` 以临时路径运行，三个主体齐全，`auto-scape` 的操作为 `handoff_prepare/confirm/get/abandon` 加 `get/list/receipt`；重跑后三个凭据不变。`apps.manifest` 可解析。投递依赖 AutoUI [PLAN-135](../../../../auto-ui/docs/plans/135-native-child-consumer-daemon-config.md)：桌面的原生子进程启动路径此前不带消费 App 身份解析 daemon 配置，对声明了 `consumer_credentials` 的服务一律判为 Invalid。PLAN-135 让该路径以 App 注册 ID 解析（分支 `plan-135-dev`，提交 `b6b5879f`）。AutoScape 读取 `AUTO_GET_DAEMON` 与 `AUTOGET_HANDOFF_CRED` 的实现见 AutoScape [PLAN-015](../../../../auto-scape/docs/plans/015-browser-download-handoff.md)（`codex/plan-015-dev`）。本计划的生效以两者合入为前提。

## 4. 未关闭

- `OS082-DAEMON-IDENTITY`（服务进程身份绑定）仍开放，是 PLAN-007 生产启用的门槛。
- AutoScape gitlink 的组合 pin 随 AutoScape PLAN-015 合入后更新（PLAN-007 T-07）。
