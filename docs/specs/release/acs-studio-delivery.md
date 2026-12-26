# Spec: ACS Studio v0.6 系统预装与联合验收（SD-01）

- **状态**：实施中（待独立复审与合入 · [PLAN-116](../../plans/116-acs-studio-delivery.md) / `ACS-RC`）
- **适用范围**：AutoOS v0.6 RC 应用组合、桌面宿主启动与路由（`os-desktop`）、发行仓清单（`auto-os-distro`）、中英文官网（`auto-lang`）与独立系统应用（`auto-acs-studio`）
- **前置规范**：
  - [ACS 版本目录与发行快照规范](acs-catalog.md)（PLAN-114）
  - [ACS 本机可用性、设置与启动定位](../shell/acs-discovery.md)（PLAN-115）
  - [Linux 安装态应用包校验与启动规范](linux-app-launch.md)（PLAN-099）
  - [M3 发行应用范围](m3-release-app-scope.md)（历史基线，本规范不回改其签收范围）

## 1. 应用注册与组合约束（AC-01）

- **稳定注册身份**：`apps.manifest` 中登记 `id: "acs-studio"`、`repo: "apps/auto-acs-studio"`、`kind: "repo"`、`launch: "ace"`、`ports: [17858, 17859]`、`status: "active"`；**严禁声明任何业务 daemon**（无 `daemon` 字段）。
- **展示名来源**：应用展示名仅取自 `apps/auto-acs-studio/pac.at`（`title: "ACS Studio"` / `title_zh: "ACS Studio"`），不在清单重复覆盖。
- **组合固定**：`.gitmodules` 仅使用规范远端地址 `https://github.com/auto-stack/auto-acs-studio.git`，`apps.pins.json`、Git index gitlink（`160000`）与 `README.md` 独立产品仓应用表同步登记并保持 `docs/reports/v0.6-app-import.json` 历史导入报告不变。
- **准入门禁**：`scripts/verify-app-links.py`、`scripts/check-app-submodules.sh` 与 `scripts/tests/verify_acs_release.py --case assembly` 必须在候选入列前拦截端口冲突、缺失 `pac.at`、pin/gitlink 漂移以及缺失锁定 Brick 依赖（`downloadsfp`、`lookupfp`）。

## 2. 发行包、渲染模式与离线安装边界（AC-02）

- **发行仓登记**：`auto-os-distro/software/acs-studio-v06.json` 登记 v0.6 RC 产物与依赖锁（`downloadsfp@0.1.0`、`lookupfp@0.1.0`）、同版离线目录/指南/Brick 锁/样本摘要及 `render_modes: ["independent", "rq"]`、`services: []`；`auto-os-distro/software/catalog.nix` 登记只读目录条目；既已封包的 M3.5 D06 镜像归档（`software/m35-release.nix`）保持原样不变。
- **只读包目录与零开发路径**：安装态 `acs-studio` 目录保持只读（无 `docs/`、无开发机绝对路径、无软链），运行期写入仅进入 XDG 派生用户目录（`$XDG_CONFIG_HOME/autoos/acs-studio`、`$XDG_DATA_HOME/autoos/acs-studio`）或用户显式指定的草稿路径。
- **启动门禁**：Linux A2R 候选启动经 `ui-desktop --launch-installed acs-studio --render-mode independent|rq` 在创建子进程前校验 `package-manifest.json`、独立 `acs-studio.release.json`、`elf_sha256`、`.desktop` 入口及 `services: []`。
- **桌面入口与会话隔离**：
  - Launcher 与系统设置经 `acs-route/1` 完成首启、同窗激活（单进程单窗并保留未保存草稿）、重复 `req_seq` 去重与未知键回退目录；旧 `launch/1` 通道保持分离且拒收额外路由字段。
  - 关闭 ACS Studio 窗口或进程不得中断用户已独立发起的下载任务。

## 3. 确定性快照重建与四端公开一致（AC-03）

- **冻结清单**：`release/acs/v0.6.0-rc1/rc-freeze.json` 固定发布输入、仓提交、组件锁、公开/内部目录摘要及分平台签收状态。
- **确定性复现**：在独立临时目录用 `scripts/build_acs_catalog.py` 重建 `acs-catalog.public.json` 与 `acs-catalog.internal.json`，必须与冻结产物逐字节及 SHA-256 完全一致；正式无 `--allow-fixture` 入口继续拒绝 `data_class: "fixture"`，并在跨平台实机验收齐备后晋级 `data_class: "release"`。
- **四端逐项核对**：AutoOS 官方快照、AutoLang 中英文官网（`website/content/acs-catalog/` + `website/scripts/acs-catalog.mjs`）、AutoOS 系统设置（`ui-desktop --acs-eval-status`）与安装态 ACS Studio 必须读到同一批 11 项能力、17 条平台操作记录的公开字段、限制与摘要；本机状态差异仅来源于带证据的本地只读叠加。向任一消费者注入旧版快照（如 `v0.5.0`）必须触发具名版本错配拒绝。

## 4. 升级、故障封闭与无损回滚（AC-04）

- **升级与断网重开**：由不含 Studio 的 `v0.5.0` 升级至 `v0.6.0-rc1` 后，断网启动可完整浏览离线图鉴、五种接入指南、双包真实 Brick 拼装与三条模拟流程，并导出/重开导入 `acs.studio.draft/1`。
- **不兼容资源封闭失败**：损坏目录 JSON、版本错配目录、被篡改摘要的接入指南、以及原型格式草稿（`acs-design-sample/1`）均须具名报错、零回退硬编码样本、且不覆盖既有编辑模型或磁盘原文件。
- **无损回滚**：回滚至 `v0.5.0` 须成套恢复不含 Studio 的原应用集合与 `v0.5.0` 目录快照（8 项能力），同时逐字节保留用户在 `v0.6.0-rc1` 导出的草稿文件并附兼容限制说明。

## 5. 分平台签收口径与禁止越界

- **分平台如实签收**：
  - **Spark Linux ARM64**：原生 ACE 窗口、Vue 代码生成与 `os-desktop` CLI（`--acs-eval-status`、`--acs-route-replay`、`--launch-installed --verify-only`）独立列账。
  - **Windows AMD64**、**Aunix Linux AMD64**、**KVM ARM64**：在目标实机完成安装态会话验证前必须如实标记为待目标平台实机签收（`platform_pending`），严禁以交叉构建、原型或首帧冒充签收。
- **范围边界**：本规范不引入 ACS-19（工程生成、工程改写与真实业务执行）。

## 6. 验证入口

- `python3 scripts/verify-app-links.py --metadata-only`
- `bash scripts/check-app-submodules.sh --self-test`
- `python3 scripts/tests/verify_acs_release.py --case assembly|installed|parity|recovery|all`
- `python3 ../auto-os-distro/scripts/check-acs-studio-v06.py`
