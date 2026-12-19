# OS-103 · Spark 上的 ARM64 来宾验证

2026-12-20 · [计划与逐轮记录](../plans/archive/103-m35-aunix-arm64-kvm-feasibility.md) · [独立复审](../reviews/plan-103-review.md) · [复现指南](../guides/aunix-arm64-kvm.md)

**建议 S5d 将本路径用于 ARM64 单应用诊断。** 两次全新写层都能进入真实 COSMIC，注销重登、双窗口切焦和重绘均已验证。图形采用 llvmpipe。开发版 Counter 需要给进程补齐 Wayland 和 libxkbcommon 的动态库搜索路径。没有验证硬件加速、长期稳定性、多产品覆盖或正式发布。

## 可重建范围

| 层 | 现场证据 | 适用范围 |
|---|---|---|
| K | Spark、QEMU 8.2.2、virt、host CPU，私有 QMP 每轮确认 KVM。4 vCPU、8 GiB | 同架构 CPU 虚拟化，无网络或宿主文件共享 |
| N | Nix 2.18.1，同锁 NixOS 26.05，Linux 6.18.57。串口三轮用户态 6.23～7.17 秒，写层复用和替换符合预期 | 独立 ext4 直启。已修复重复 sysroot.mount |
| D | 直接导入 auto-os-distro 1097f41c 的桌面模块。两次到用户态 13.16、9.45 秒，捕获登录界面最迟约 19.6、16.1 秒 | COSMIC 1.2.0、原生 Wayland、virtio GPU。品牌、目录和输入法的增量配置只做求值 |
| P | 原环境两次 NoWaylandLib，补单库后 XKBNotFound。仅为进程补两目录后，原 ELF 在首次、重开、第二次冷启均完成 0 → 1 → 2 → 0，正常退出 | 受限通过。进程及双向 socket inode 已核对。详见 [OS103-ARM64-LOADER](../plans/DEBTS.md) |

S5c 可按本机观测估算成本。最小包重试构建 105.39 秒，桌面增量 343.54 秒，桌面基盘约 10.28 GiB，QEMU 峰值 RSS 3.38～4.00 GiB。首次和二次启动的桌面观测包含人工设置时间。两轮验后原盘未变。原发行仓、主机组和 Nix 信任设置均保持不变。

## 交付与限制

冻结实施 c678307，复审文档 e34abad，变基后等价实施 432b44d，主线快进到 0256754。专项 18/18，执行含回收 0.793481 秒，命令 0.85 秒。独立复审抽测 6/6。组合检出检查沿用 OS101-SOURCES 已知缺口，24 个子模块未初始化，本案未改 gitlink。

x86-64 继续验证 ISO、安装、VMware、更新回退、包 ABI、OS-099 拒绝规则和真实产品窗口。不能用本案签收 OS-100 H3、OS-102 H4 或改写发行目标。
