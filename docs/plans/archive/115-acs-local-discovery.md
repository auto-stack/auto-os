---
roadmap_id: ACS-16B
plan_id: PLAN-115
status: archived
feature_name: acs-local-discovery
author: [Codex]
created_at: 2026-12-25
updated_at: 2026-12-26
plan_revision: 1
lead_repo: auto-os
depends_on: ["auto-os/PLAN-114"]
supersedes_spec_components: []
new_spec_components: ["docs/specs/shell/acs-discovery.md"]
touched_goals: ["ACS-16B"]
affects: [auto-os/shell, auto-os-config/settings, auto-launcher/launcher]
current_step: 3
total_steps: 3
---

# [PLAN-115] ACS-16B · 本机可用性、设置与启动定位

## 0. 变更摘要

v0.6 实施计划 r1 · AutoOS、auto-os-config、auto-launcher。[登记与交接](../plans/acs-studio/README.md) · [交付范围](../roadmaps/autoos-capability-system.md#acs-16)

## 1. 目标

用户离线区分系统支持情况和当前应用权限，从设置或 Launcher 到达正确的能力详情。

## 2. 架构方案

宿主合并随包快照与已有的安装、授权和健康信息。设置与 Studio 同用只读结果。将导航请求与业务调用分离，在首启和再次激活时传送稳定键。

## 3. 技术栈

桌面 Rust 宿主、AutoUI 桌面通信、设置和 Launcher 的 Auto 源码，沿用原有应用启动与单实例机制。

## 4. 需求分析与背景调查

`host/desktop/src/ace_host.rs` 有单实例激活链路。`auto-launcher/src/front/app.at` 按标题和 ID 搜索，发送 `launch` 加应用名。Spark 的 AutoUI `5245b313` 在 `crates/auto-ui-runtime/src/ui/ace_node_desktop/surface_client.rs` 的 `SurfaceClient::publish` 检查 `launch_seq`，只转发应用 ID。AutoUI 远端 master 的同一适配层将命令交给 [desktop_surface_client.rs](https://github.com/auto-stack/auto-ui/blob/master/crates/auto-ui-runtime/src/ui/desktop_surface_client.rs) 的 `publish_cmd`，按 `launch_seq=1` 协商序号。光注册应用无法将已有窗口定位到某一项。参见[启动声明](../specs/shell/desktop-app-launch.md)、[ACE 宿主](../specs/shell/ace-desktop-and-app-compatibility.md)、设计 11 §9.2。

依据 [设计 11 r7](../design/11-autoos-capability-system.md#capability-directory) 和 [设计 12 r2](../design/12-acs-capability-center.md)。AutoOS 调研基线为 `c08acdf`。用户已确认 ACS Studio 采用 AutoUI、独立交付和 ACS-16～18 的版本范围。按 [AutoOS 6954e49 · ACS-16B §0～10](https://github.com/auto-stack/auto-os/blob/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio/ACS-16B-local-discovery.md) 登记。仅授权取号、文档回填及提交推送。功能、注册和装配均未启动。

前置为[ACS-16A · auto-os/PLAN-114](114-acs-release-catalog.md)。

实施时从最新已核对的 main 建立 `~/autostack/.wt/os-115/auto-os`（`plan-115-dev`）。协作产品在各自独立 clone 的 main 上交付，组合检出只核对已交付版本。

适用平台与时点见 [M8.5 分站验证](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#m85) 与 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)。M4～M8 的 AACE 验收仅在 Spark Linux ARM64 进行，不改变生产替换顺序。

## 5. 详细设计

1. 用目标版本和平台选本机快照。按支持、安装、策略、实例分栏。未安装、按需待机、实例故障、仅当前应用缺权、未知或过期互不替代。缺资料显示待检查，不以进程存活推断权限。
2. 设置在系统概要旁增加系统能力，提供全部、可用和需处理筛选。列出限制、处理建议、获准查看的日志和前往 Studio 的入口。打开列表不唤醒提供方、不弹授权、不探测用户数据。
3. Launcher 搜索增加别名和动作。按能力键与目标视图向 ACS-17A 提供测试数据，避免两个团队各自定义入口。仅向已登记的目标转发经校验的能力键和视图。沿用请求序号去重，不向旧命令尾部盲拼字段。接收方缺席时保留设置说明，未知键退回目录。

### 规范增量

- SD-01 · 拟在 AutoOS 新增 `docs/specs/shell/acs-discovery.md`。现有启动链能打开应用。记录按能力定位、只读本机状态、旧客户端兼容和无副作用的列表查询。对应 AC-01～03。

**文档回填。** 按实测范围更新[ACS 路线](../roadmaps/autoos-capability-system.md#acs-center)中本案的状态、正式编号与证据。产品行为差异需同步设计，保留原始验收范围。

## 6. 测试设计

命令从 AutoOS 根目录运行。ACS 专项脚本和夹具待本案新增。涉及真实桌面启动或合入，先运行 `pwsh -File scripts/check-app-submodules.ps1`，Linux 用 `bash scripts/check-app-submodules.sh`。**均未执行。**

- V-01 · `python3 scripts/tests/verify_acs_discovery.py --case states`。用两个合成账号和两个测试应用分别回放缺权、待机、未安装、故障、过期和回滚。对照独立状态表，比对查询前后进程、授权弹窗和敏感操作计数，增量为零。
- V-02 · `python3 scripts/tests/verify_acs_discovery.py --case routes`。使用接收端测试应用捕获首启、重复序号、切换能力、未知键、无接收方和旧式启动。检查同窗聚焦一次，非法参数不触发业务动作。
- V-03 · `python3 scripts/tests/verify_acs_discovery.py --case desktop`。子模块健康检查后以真实输入从设置和 Launcher 搜索下载、剪贴板、日志，核对筛选与目标键。与正式 Studio 的闭环交 RC。

## 7. 验收标准

下列 AC 由 work 提交对应 V 项结果，review 独立复核，merge 核验冻结版本与实际采用范围。

- AC-01 · 只读结果按主体和版本隔离，未知与故障可区分，打开列表无额外业务操作。（V-01）
- AC-02 · 新旧启动协议可共存，重复激活不重复执行，路由缺失可恢复。（V-02）
- AC-03 · 设置和 Launcher 的真实交互到达预期目标，并保留历史启动行为。（V-03）

## 8. 执行步骤

- [x] T-01 · owner_stage: work · 依赖 §4 · 核查 `host/desktop/src/ace_host.rs` 及 AutoUI 的 `SurfaceClient::publish` 与 `desktop_surface_client.rs`（核对实际采用版），确定只读状态与路由的已有承载方式。新增 `host/desktop/src/acs.rs` 和 `scripts/tests/verify_acs_discovery.py` 的状态对照。V-01 / AC-01
- [x] T-02 · owner_stage: work · 依赖 T-01 · 在桌面启动与激活处理处接入键校验、版本协商和去重，必要的 AutoUI 接口修改由其主办仓认领。补测试接收端。V-02 / AC-02
- [x] T-03 · owner_stage: work · 依赖 T-02 · 在 `auto-os-config/auto/src/front/sidebar.at`、`auto-os-config/auto/src/front/app.at` 和 `auto-launcher/src/front/app.at` 接入列表及导航，交付稳定路由样本供 Studio 复验。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · `stage: new` · `plan_id: PLAN-115` · `roadmap_id: ACS-16B` · `plan_revision: 1` · `outcome: pass` · `next: 待 §4 前置交付后进入 work`。仅完成正式立项。T-01 尚未开始，无执行、复审或发行结论。
- 2026-12-26 · `stage: work` · `plan_id: PLAN-115` · `roadmap_id: ACS-16B` · `plan_revision: 1` · `outcome: execution_done` · 完成 T-01～T-03 与 SD-01（`docs/specs/shell/acs-discovery.md`）。经核查 Spark AutoUI `5245b313` 采用 `ace_node_desktop/surface_client.rs` + `iced/renderer/desktop_surface_io.rs`（旧 `autoos.launch\t<id>` 仅收单 ID），新协议 `acs-route/1` 与旧 `launch/1` 显式分离；新增 `host/desktop/src/acs.rs`、接入 `main.rs`/`ace_host.rs`，新增测试接收端 `scripts/tests/acs_route_receiver.py`、共享导航样本 `scripts/tests/fixtures/acs/navigation-samples.json` 与 `scripts/tests/verify_acs_discovery.py`，并在独立产品仓 `auto-os-config`（`sidebar.at`、`app.at`、`modules_store.at`、`acs_capabilities.at`）与 `auto-launcher`（`app.at`）完成系统能力面板和能力别名/动作搜索接入。实测：`cargo test --offline -p os-desktop -- acs` 2/2 PASS；`verify_acs_discovery.py --case all` 5/5 PASS（`10.03s`，单用例 `0.06s`～`3.91s <= 10.000s`，0 超时）；`auto-launcher` `gen-vue` 通过。`next: review`。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-115` · `roadmap_id: ACS-16B` · `plan_revision: 1` · `reviewed_commit: 4bed3ec02b1d0ffc3286dfe319a3c1bfa66f83ba` · `outcome: pass` · 独立复审复验 `verify_acs_discovery.py --case all` 5/5 PASS（`8.82s`，`0 overruns`）、`cargo test -p os-desktop -- acs` 2/2 PASS 及全部对抗用例（篡改目录摘要、跨平台/缺时间戳、14 项非法路由注入、Settings 整窗点击与 Launcher 17 项别名/旧启动共存），详见 [plan-115.md](../reviews/plan-115.md)。`next: merge`。
- 2026-12-26 · `stage: merge` · `plan_id: PLAN-115` · `roadmap_id: ACS-16B` · `plan_revision: 1` · `landed_commit: 4fc18640b23d511a751db182b226e0bfc052cf12` · `outcome: archived` · 已合入 `auto-os/main`（协同提交 `auto-os-config@b319f16`、`auto-launcher@0d445a2`），沉淀规范 [acs-discovery.md](../../specs/shell/acs-discovery.md)、交付报告 [plan-115.md](../../reports/plan-115.md) 并归档，就绪交接 PLAN-116。

## 10. 待澄清事项

AutoOS 与 AutoUI 在 T-01 用往返实验确认已开窗口的消息通道，若旧客户端仅接受 ID，就明确协商新通道并保留普通启动。不得把路由参数交给命令解释器。
