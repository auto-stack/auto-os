---
plan_id: PLAN-108
status: drafting
feature_name: "M3 D06 · 首发应用与两代发行候选冻结"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-20
plan_revision: 1
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 0
total_steps: 6
---

# PLAN-108 · M3 D06 · 首发应用与两代发行候选冻结

## 0. 变更摘要

**Windows 主办。** 冻结可重建的首代发行候选，给 J01 语言和 J02 安装签收提供同一份输入。

## 1. 目标

从候选标识能逐项定位 ISO、系统代、仓库版本、依赖锁、包和服务，能从旧代恢复。

## 2. 架构方案

本文件为 AutoOS 持有的跨仓联合计划。Windows 发行负责人主写 auto-os-distro，AutoOS 负责应用清单与验收交接，不在 Spark 修改发行配置。开工先核发行仓主线、锁和 OS-100 所用 `6151fbd` 的祖先关系及实质差异，未核实前不复用旧包。

## 3. 技术栈

Git、NixOS、离线包索引、ELF、SHA-256、启动和恢复项。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-5) · [状态与执行顺序](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../specs/release/m3-release-app-scope.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-098](archive/098-m3-release-scope-freeze.md) 固定五款首发，Counter 是平台样本。C08～10 只在采用决定同步到 C01 及候选后进入分母。S5b 的其他产品不自动进入 D06。

**前置和交接。** 接 D02、D03、[OS-106 · D04](../../../auto-os/docs/plans/106-m3-first-integrated-image.md)、[D05](../../../auto-man/docs/plans/007-install-app-and-featurepack.md)、B06～09、A09 的采用版本和 C02～07 的正式结论。先预审身份，齐备后冻结。交 [J01](../../../auto-lang/docs/plans/1418-m3-language-candidate-acceptance.md) 和 [OS-109 · J02](../../../auto-os/docs/plans/109-m3-installed-system-acceptance.md) 并行。

## 5. 详细设计

1. 逐仓记录真实提交、锁、宿主、目标、工具、包 ID、运行时、服务、安装位置、菜单、关联、旧代和回退输入。核 `apps.manifest`、`git ls-tree` 与包内来源。
2. 对 Nix 包装前后做独立摘要和装载检查，列保留的 COSMIC 软件及替代方案。实际发行以包装后安装字节为准。
3. 冻结后任何输入变化都须列影响集。仅等价输入可复用；更换包、工具链、库、ABI、服务或配置要重冻并通知 J01 与 J02，旧结果不覆盖新版本。

### 规范增量

SD-01 · 沿用 `docs/specs/release/m3-release-app-scope.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

运行 `git ls-tree HEAD apps/`，按 `scripts/m35_release_candidate.py --help` 和 [OS-100](archive/100-m35-aunix-desktop-release-adoption.md) 的实际发行流程复核包记录。在专树运行 `python3 -B -m unittest discover -s scripts/tests -p test_m35_release_candidate.py`，在 Aunix 以 `nix flake metadata --offline`、`sha256sum` 和 `readelf -h` 核独立输入。

- **V-01**　比对 C01 清单与实际应用、宿主、安装项和两代输入，人工复核任何范围变化。
- **V-02**　从干净源复建并核选中产物、依赖、清单、启动与用户数据路径，独立核对两代身份。
- **V-03**　在隔离副本换一份旧包、漏一个服务、错架构、改锁或缺回退项，均须阻止冻结且原候选可用。
- **V-04**　向 J01 和 J02 交同一候选及哈希集合，双方独立比对。故意混用两代报告必须拒绝。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 候选逐项可重建、可追踪，旧代恢复输入齐备。
- AC-03 · work · V-03、04 错件不能进入已冻清单，两条签收线接收完全相同的身份。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-108/auto-os`，分支 `codex/os-108`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-108/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [ ] T-01 · work · 核 §4 前置，核入选范围和依赖。 V-01，AC-01。
- [ ] T-02 · work · 接 T-01，核两代构建与包装后身份。 V-02，AC-02。
- [ ] T-03 · work · 接 T-02，执行缺件、变更与旧代恢复反控。 V-02、03，AC-02、03。
- [ ] T-04 · work · 接 T-03 和 §4 现场条件，冻结并分别交 J01、J02。 V-04，AC-03。
- [ ] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-108.md`。AC-04。
- [ ] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-108.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

## 10. 待澄清事项

由发行与 C01 负责人核定选配清单、两代起止版本、候选命名与未关闭问题。未完成冻结前不发布或改默认入口。
