# OS-103 r1 · Spark ARM64 来宾最终复审

2026-12-20 · review_scope: final · outcome: pass

独立复审人 Codex / os103_review。执行者依据其只读复核结论整理本记录。复审在独立上下文核对同一实施树 `/home/zpm/.codex/worktrees/os-103/auto-os`、分支 `plan-103-dev`，基线 `4f76447db205961a33b8bf424a4ef50d4ca39e4e`，reviewed_commit `c678307c0f71bf4ee8bee08ae310de74615dfe5d`。主检出计划 a2dbed6 的 SHA-256 为 `58e96f4f8e47ff814382b8f1f4d2b158217cd6a4817e8889198f1222031c58ac`。§5～7 与批准基线一致，摘要 `1519718010218ffb19954a4e0447508465cfc33bc290ded372c88bb2e6e1e6f8`。

发行方为 auto-os-distro 1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee，锁 aef717f9，Counter 输入来自 auto-ui d6eb4009、auto-lang b37be3ae、auto-down 48cd962f、auto-web 10db1317。实验源 87162c6，运行侧修订 be0a372、0104769、8165e4a。完整输入和命令见 [OS-103 §9](../plans/archive/103-m35-aunix-arm64-kvm-feasibility.md#9-复审记录)。

## 分层核验

| 条件 | 独立复核 |
|---|---|
| AC-01 · V-01/02 | 核发行提交、24 个包、可执行文件和输入身份。两份无盘和五次有效来宾记录逐条核对 QMP 请求、响应 ID、KVM 布尔值、进程及关机。设备权限和合成测试未计入实测。 |
| AC-02 · V-03～05 | 35/36 份导出、Nix 清单和 593/1191 条闭包路径。对两个启动包分别执行 sha256sum -c SHA256SUMS，各 4/4，含两份原盘。核串口和五个独立 boot ID。查看登录、双终端、输入、切焦、窗口尺寸变化、注销和重登画面，确认本机 Weston 不参与。Nix 增量模块只签求值。 |
| AC-03 · V-06～08 | 直接读 22 张关键截图的摘要和交互记录。原环境两次 101，单补 Wayland 报 XKBNotFound。双库后两次新写层和一次应用重开，三次都为 0 → 1 → 2 → 0。核 ELF、三个客户端与合成器 inode 对、协议和退出。读 qcow2 头确认父盘，标记为空、首次随机数、空。确认无本案存活进程、临时明文口令或 socket。 |
| AC-04 | 复算协议间隔和到屏观察时间。保留最初重复挂载故障及修复。原开发包直接使用的限制已登记 [OS103-ARM64-LOADER](../plans/DEBTS.md)。无未获批准的降级、发行改动或有效性替代。硬件图形、日常长期使用和 x64 均未签收。 |

## 复核成本及边界

- 只读 Python 核来源、工具、清单、闭包、ELF 和截图摘要 0.614225941 s，原盘在内的两包摘要 3.622215700 / 6.750111207 s，QMP、串口、写层、残留 0.019734437 s。9 个指南命令块、两脚本 Bash 语法及版本、合同、时间核对 0.037092322 s。没有重编译或重启 VM，图形判定基于原始现场画面与日志。
- 复核占用空闲，等待 0，Python 3.12.3 -B -Werror unittest 定向 6/6，未选 12，跳过 0，发现 0.037315696 s，执行含回收 0.276806905 s，计时器合计 0.314122601 s，命令 0.352557509 s。工作轮完整 18 项均低于 10 s。

| test_arm64_guest 下用例 | 秒 |
|---|---:|
| Bundle.test_old_serial_or_host | 0.001044922 |
| Bundle.test_pinned_output | 0.002561512 |
| Export.test_counter_binding | 0.001249084 |
| Handshake.test_guest_shutdown_and_kvm | 0.102613098 |
| Handshake.test_no_fallback | 0.168261127 |
| Paths.test_root_from_initrd | 0.000826729 |

本案为隔离可行性调查，现行发行、包和启动合同未变，无 SD。OS101-SOURCES 既有组合检出缺项仍在，未改 gitlink。AC-05 交 merge 核冻结并集、主线落点、L2 回填、归档引用、守卫和清理。
