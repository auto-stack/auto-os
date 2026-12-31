# AACE 迁移与 Aunix 交付路线

2026-12-24 · [语言仓统一顺序](../../../../auto-lang/docs/design/strategy/v06-m4-m13-platforms.md#m85) · [AutoUI 接入](../../../../auto-ui/docs/design/autoui/m3-linux-runtime-and-delivery.md#joint-m4-m13-ui) · [ARM64 环境复建](../../guides/aunix-arm64-kvm.md)

M4～M8 的 AACE 研发与签收只在 Spark Linux ARM64 完成。OS 仓提供首发应用与宿主的本机输入，M8 验独立候选的应用、服务、升级和恢复。现有产品使用 Rust ACE，日常不要求启动虚拟机、交叉制备发行包或 Windows 回签。M3.5 的结果、原债务和非首发应用在 M8 后另排的范围不变。历史桌面阶段号不随本路线调整。

## 迁移顺序与 OS 责任

各站均待执行，主办仓在 Spark 取号。接收同一份候选清单，核各仓提交、应用 gitlink、标准库、SDK、目标、实现、工具来源、依赖锁及产物摘要。应用及系统数据使用独立可恢复副本。未验、排除和失败分别记录。

| 站点 | 前置与实测 | 交接 |
|---|---|---|
| A · Spark 原生 | 语言仓对同源 RACE/AACE 执行显式选择，OS 仓提供同版首发应用、RQHost 和服务样本。核实际后端、错误、性能、切换和缓存隔离 | A 通过才准备 B |
| B · Spark 上 Aunix ARM64 | KVM/QEMU 新写层冷启动，核内核和包确为 ARM64，核目标 ELF、解释器、动态库与服务来源。COSMIC 原生 Wayland 实测 Counter 和五款首发应用的首帧、输入、业务、失联重连、重开、更新保数据与恢复 | B 通过后连同 A 交付统一 Git 候选和复建说明。ARM64 结果不计作 x64 发行通过 |
| C · Windows x64 | Windows 领取已验候选，保留 Rust ACE 可切回，核 Windows 原生编译、双轨应用、工具和安装恢复 | C 通过后核定 Linux AMD64 制备链，交 D |
| D · VMware Aunix x64 | 按 [OS-102](../../plans/archive/102-m35-aunix-wayland-acceptance.md) 的验收入口复建，检查真正装载的 x86-64 发行包、SysV ABI、库和服务、桌面入口、Wayland 事件、持久化、故障恢复与系统回滚。交叉编译成功不能替代实跑 | 连同首次失败、修复与重放记录交 E |
| E · 正式替换 | 四站同版通过并核准恢复后，切换系统构建、宿主与应用，验证默认实际调用及回退，清理旧制备副本、日常 RACE 与过渡桥依赖。冻结源码标签、种子和重建说明保留 | 干净重建复验后进入 M9，仍保留 M13 后发布验收 |

## 复用边界与拒绝条件

- [OS-103](../../plans/archive/103-m35-aunix-arm64-kvm-feasibility.md) 证明来宾可行性。[OS-112](../../reports/plan-112.md) 的 ARM64 来宾矩阵为 10 项 A2R 通过、10 项 AV 排除，另有六款应用的 RQ 测试。复用启动、采样和恢复方法，AACE 的 AAC、AAV、AA2R 各按真实消费路径重新确认适用性。镜像没有 rustc 不能单独证明 AAV 不适用。
- 分列 Spark 本机、KVM ARM64 与 VMware x64 的实际输入、窗口协议、加载路径和执行观察。拒绝旧缓存、错架构库、隐式回落或借用开发目录。ARM64 验证不新增正式 ISO 或来宾原生编译器自举承诺。
- 任一必验项失败，保留上次可用产品，先修复再重放该站与受影响的前站。不得混用版本。E 前不物理删除生产所需 RACE，不提前修改现有应用指针。

## 2026-12-31 进展更新（M8.5 双轨签收 → 桌面真实应用齐平）

- `v0.6-M8.5`（`auto-lang@8fa5460e5f`）四站双轨签收与 `PLAN-1524` 沙箱退役预演已完成；按 2026-12-29 裁定，产品默认暂保留 RACE 双轨并存，直至真实 AutoOS 桌面壳面与真实 AutoUI 首发应用全量在 AACE 上实证齐平。
- 后续桌面与真实应用齐平及最终 RACE 物理退役按 [Design 17 · AACE 桌面与 AutoUI 真实应用齐平架构](../17-aace-desktop-parity.md) 与 [AACE 桌面齐平四波次路线图](../../roadmaps/autoos-aace-desktop-parity.md) 推进，Wave 1 已立项 [PLAN-157](../../plans/157-aace-desktop-wave1-real-app-gap-audit-and-mvp.md)。
