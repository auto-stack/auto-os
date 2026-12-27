# PLAN-144 · StarryOS 桌面会话实测

[执行计划](../plans/144-starryos-desktop-session.md) · [复跑入口](../../experiments/starryos/session/README.md) · [K-03](../roadmaps/autoos-kernel-ports.md#k-03)

## 2026-12-27 · T-01 制备前调查

- [PLAN-125](plan-125.md) 的 QEMU 6.2.0、q35、KVM、2 vCPU、3 GiB、1024×768、OVMF 和 Alpine 离线包仍可用。EFI `139fa3c1…`、a8.deps.sha256 `d97eedf3…`，基础盘 `fa10d5b0…`。沿用 Weston DRM/pixman。上游 [Wayland 样例](https://github.com/rcore-os/tgoskits/tree/79fe50912188a2067acfe85d2a0b1c706cb39c96/apps/starry/wayland)提供合成器和输入基础，实际桌面验收以本计划取证为准。
- [D06 r05](plan-109-freeze.json) 有 35 个载荷，含 ui-desktop、auto-ui-tool、六个应用、PTY 库和设置后端。冻结版本的宿主以 `--launch-installed` 早分派，必须另启完整宿主确认工具子进程和桌面绘制。
- [Aunix 对照](plan-109.md) 的 Notes 保存重开、Explorer 文件操作、AutoTerm 交互、Launcher 搜索和配置保存分别有记录。独立窗内容空白、Explorer 工作目录传递及主题高亮尚有限制。这里只复用分项对照。单应用 K-01 和 zCore K-02 的验证结果不计入本会话。
