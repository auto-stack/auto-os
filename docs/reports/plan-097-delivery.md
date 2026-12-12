# PLAN-097 Aunix 品牌与 Live 安装入口交付

2026-12-13，PLAN-097 r1 已快进到发行仓本地 `main` 的 `d9c4104ca0a337a5179ddce3710a65e1d2b46b37`。保留 PLAN-001 的归档及此前交接记录。标准 Auto 标志、两张原始壁纸、Aunix 引导和介质标识，以及 Live 登录时自动打开的唯一 Install Aunix 入口均已纳入主线。

| 工作分支提交 | 主线对应提交 | 内容 |
| --- | --- | --- |
| `d88bb21` | `a27bb08` | 品牌、启动链及 Live 安装入口 |
| `97d325f` | `738696c` | X11 测试夹具 |
| `fbfd3cd` | `eb1920a` | 忽略 ISO 导出临时文件 |

三笔补丁由 `git range-diff` 判定等价。重放后的配置检查（8.13 秒）及 `nix flake check --no-build`（23.97 秒）通过，最终合入源码与候选构建指向同一 ISO derivation `/nix/store/83402lmwjypimfxyx5svlsv8346vjn7p-aunix-26.05-x86_64-linux.iso.drv`。合入后，品牌规范 blob 为 `c143bbed76145e411ac3027db4961cb370f57936`，ISO 构建规范 blob 为 `a0bfb6a3f3d5b314821f6c0be53006b14038468f`。

实际候选由原提交 `d88bb21287598cf2985b10818864aa32a892ccdc` 构建，ISO 共 3,813,998,592 字节，SHA-256 为 `57d794f570063baeeb983bc6d8d681e3ad6fedc323b70b79d12b1515a1a48757`。复核见品牌清单 30/30、启动包装器 5/5 和安装器脚本 4/4。候选在 QEMU/KVM UEFI 来宾通过 Live 自动打开和手动重开检查。空盘安装、硬盘启动及 VMware 复验由发行验收跟踪。 [验证台账](../plans/DEBTS.md#os097-aunix-install-recheck--aunix-修正候选的安装复验待发行验收)

ISO 和导出清单位于工作区外。保留原开发分支及其工作树，供候选实际构建提交追溯。用户决定清理时先确认原构建提交有持久 Git 引用，再验证工作树清理条件。本次合入未发布新标签，发行仓远端 main 仍为 `48e7b77`。

[归档计划](../plans/archive/097-aunix-branding-corrections.md) · [正式复审](../reviews/plan-097-review.md)
