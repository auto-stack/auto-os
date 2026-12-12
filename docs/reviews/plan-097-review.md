# PLAN-097 Aunix 品牌与安装入口复审

2026-12-13，PLAN-097 r1，`review_scope: final`，结论 **pass**。Codex 在合入阶段重新核验了冻结源码和候选介质。本次没有另行指定复审者。

- 计划合同为产品根 `7a5c650:docs/plans/097-aunix-branding-corrections.md`，blob `b9c395e2fa22f12bf840a7eb9dff62dea2b5e5ef`。
- 实施 worktree 为 `D:/autostack/.wt/os-097/auto-os-distro`，分支 `codex/plan-097-aunix-branding`。基线 `48e7b770be6cee72f0edf39f4ac5ca466c34720f`，`reviewed_commit: fbfd3cda02798b392582023e11b352157674a078`。实际 ISO 构建自 `d88bb21287598cf2985b10818864aa32a892ccdc`，后续两笔只改 X11 测试夹具和 ISO 临时文件忽略规则。
- nixpkgs 固定于 `cd4ea8d57de16f4810bc5f14207bac45fbf19f67`，`flake.lock` SHA-256 为 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`。Windows 导出的 ISO 重算 SHA-256 为 `57d794f570063baeeb983bc6d8d681e3ad6fedc323b70b79d12b1515a1a48757`（3.49 秒）。

| 验收项 | 复核结果 |
| --- | --- |
| AC-01 | 品牌清单 30/30（0.14 秒）。两张打包 PNG 分别与原始 `songyu.png`、`purple.png` 的 SHA-256 一致。彩色图标、单色标和启动字标中的一个多边形与两段路径均与 `D:/autostack/docs/icon/auto.svg` 一致。 |
| AC-02 | 回读实际介质（2.02 秒）。卷标为 `AUNIX_26_05_X86_64`，Publisher 和 App ID 均为 `AUNIX`，有 BIOS 和 UEFI 引导条目。实际 Live 闭包的 OS 身份和三张壁纸摘要符合预期。 |
| AC-03 | 介质的 Live 应用菜单只有一个 Install Aunix，图形会话经 XDG Autostart 调用同一包装器。复跑包装器 5/5（3.37 秒，含 WSL 启动）、锁定上游安装器及实际 target payload 4/4（0.21 秒）。执行阶段的 QEMU/KVM UEFI 证据覆盖自动打开、Launcher 搜索和关窗后手动重开。目标装配沿用先前的 payload 隔离检查。 |
| AC-04 | 冻结实施树干净，生产文件与 ISO 源码相同。未跟踪 ISO 及其导出缓存。 |

SD-01 落在发行仓 `docs/specs/branding.md` 的外观和素材约定。SD-02 落在 `docs/specs/iso-build.md` 的 Live 和 target 装配约定。本次是品牌与 Live 修正的源码验收。旧 Xvfb 补充诊断未通过。BIOS 检查覆盖介质条目，完整空盘安装及 VMware 复验留待发行验收。

产品根的子模块体检退出 1，现有应用检出与索引固定点不一致，缺失 pac.at 为 0。PLAN-097 发行仓无 app 子模块，父仓记录仅涉及计划文档。此次复审未变更这些应用检出或固定点。
