# OS-100 r4 · M3.5 S4e 桌面候选交付

2026-12-20 · [计划与接手命令](../plans/archive/100-m35-aunix-desktop-release-adoption.md#h3-spark) · [独立复审](../reviews/plan-100-review.md) · [安装门禁](../specs/release/linux-app-launch.md) · [包装与回退](../specs/release/m35-desktop-adoption.md)

AutoOS main 已快进至 `1c17c41ffb26922396eef1da989f5e2288746166`。交付 B05 的 Notes 子进程数据目录修正、H2 双代制备和校验、H3 入口核对及隔离回退。H3 在真实 Aunix x86-64 做了非图形核验。**正式采用待 OS-102 的 H4**。未改默认系统、安装器、用户 profile 或发行配置。

## 版本与复现

- 发布输入仍取 H2 生产提交 `41f4479bcbb3da1a16b09d648cbee2cce324d512`。已核对应主线 `563415b0d4aac1e8e5bc224d22124675d49f5c3f`。独立复审提交 `a3c84ad7dd4c4780a45221eec927865929e52f95` 对应 `dd24d8b948c295ef018898736a1ffdac3e7f328f`。实施提交四对补丁完全等价，落地后只另加两项规范。
- X1、X2、X4 与 B05 的六仓五锁、工具、SDK、两应用固定源和外部摘要见 [H2](../plans/archive/100-m35-aunix-desktop-release-adoption.md#h2-spark)。发行基线为 `1097f41c`，实际构建和复核取 [Windows 发行分支](https://github.com/auto-stack/auto-os-distro/blob/6151fbd72a5c5162f44d02f5760a7b2a1819c9f6/docs/plans/OS-100.md) `6151fbd`，该提交尚未进入发行 main。发行仓的合并权归 Windows。两代安装路径、drv 和 NAR 取 [H3 表](../plans/archive/100-m35-aunix-desktop-release-adoption.md#h3-windows)。
- 原件按计划 §9 的独立 SHA-256 收取。H2 解至空目录，H3 同时核完整回执和实际 store。变更制备输入、锁、包装字节或版本映射时须重算受影响项，重建产生的新批次单独出具凭据。原包损坏时拒收，按相同来源重新制备。

## 冻结验收

| 本次实际范围 | 结果 | 墙钟秒 |
|---|---|---:|
| Spark 实施树的 Rust test 程序，强制真实 B03 | ace_host 9/9，含 linux_pkg 4 项，33 过滤、0 忽略。Notes 目录映射另点验 1/1，41 过滤 | 3.550 / 0.007 |
| Spark X4 的 test_aunix_batch | 7/7，0 跳过，体内 0.006 | 0.063 |
| Spark 两代 preflight 与真实生成菜单 | 各 16 件，4 个入口，显式和环境两种解析均通过 | 4.736 / 4.774 |
| Aunix 实包 test_m35_release_candidate | 7/7，0 跳过，发现 0.115312，体内 2.343 | 2.629 |
| Aunix 发行 check-m35.py 与 test-m35.py | A、B 各 4 菜单和 8 项 B05，包装 2/2 | 0.769 / 0.818 / 0.107 |
| 两机 check_m35_h3_matrix.py | 各 16 格日志对照、8 项负控，无排除 | Spark 0.031 / Aunix 0.130 |

两机无重编，Spark 复用同字节 test/dev 程序和 H2，摘要前检 0.103 秒。03:24:17～03:29:19 +08 避开 Launcher-004 与 UI-280，同期完成复审和 x64 复测。来宾等待 0。未分列的发现、准备和清理包含在各命令内。本轮没有新增测试。既有真实 Nix 重建、配置 23/23、flake check、双代 30+30 条闭包去重 31 条、错误拒绝和六次恢复证据均按同一冻结输入复核，未重复构建。

子模块补齐后，25 项仓内登记的实际 pac.at 和 gitlink、Notes 的嵌套 pin 均核准。旧脚本浅层计数仍红，兄弟仓 auto-musk、jade-edit 在本机缺失，auto-get 的 SSH 地址仍被旧元数据校验拒绝。见 [OS101-SOURCES 和 OS102-APP-LINKS](../plans/DEBTS.md#os102-app-links)。两项检查均未计通过，不属于 H2 的两款产品来源变更。

## 下游与清理

[OS-102](../plans/102-m35-aunix-wayland-acceptance.md) V-09 从 H3 接收非图形结果，V-05/06 实测两代菜单和 CLI、进程与库、Notes 中文读写、宿主失联和业务数据回退。UI-278 核 Windows 原生兼容。D04、D06、J02 待现场证据，不能据此发布。归档提交 `91adb16`。Spark 已移除六棵专树和约 31.03 GB 临时文件，Aunix 已移除本轮约 1.10 GB 隔离副本。OS100-H4 持有 Spark 的 H2 原包、H3 与复核回执，以及来宾回执。Windows 负责其发行分支和 W/V 原件，未代签清理。详见计划 §9 的取件位置、复核摘要和释放条件。
