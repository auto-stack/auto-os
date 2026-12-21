# OS-106 交付报告 · 首份 Counter 与 Notes 集成镜像（D04）

2026-12-21 · PLAN-106 r2 · 发行仓交付 `84f0adde0cc4a585a8ee2c85936989a094289488`（auto-os-distro `codex/os-106-distro`，基面 `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`）

[计划](../plans/archive/106-m3-first-integrated-image.md) · [独立复审](../reviews/plan-106.md) · [合同](../specs/release/m35-desktop-adoption.md) · [发行仓接入说明](https://github.com/auto-stack/auto-os-distro/blob/main/docs/plans/OS-106.md)

首份把 Counter（OS-100 H2/H3 代 A，UI-277 阶段件）与 Notes（Notes-010 候选 `auto-notes@380ee25`，Windows 交叉制备 x86-64）装入无编译工具目标配置的 Aunix 26.05 x86-64 镜像。集成件来自固定离线包，构建期逐件校验，目标机不编译、不访问开发树。SD-01：无新增公共行为，安装菜单与启动参数沿用既有合同。

## 交付物

| 项 | 身份 |
|---|---|
| ISO | `aunix-26.05-x86_64-linux.iso`，4,304,627,712 B，SHA-256 `b0549a801f1133c657cdc812dc62a7903e26158a8c8cb35ae57feb58bdb580b0`；源 `093a141525804bb6192636bb036bc6ccd8294d64`，`flake.lock` `aef717f9…`，nixpkgs `26.05.12297.cd4ea8d57de1`，Nix 2.35.3 |
| D04 离线包 | `os106-d04-r01.tar.zst` 94,589,853 B，SHA-256 `c0ae7ebd8b0f5c4d8456c1af072d994de27c00678599598126847b81790e0a03`；索引 `d04.json` `1a1e703964d22d3aa3dfb6ec2bce8046e17858caebb61478ed2f349f51a9f569` |
| Counter | ELF `407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f`、release `8feb40e2…`、manifest `f7fcf899…` |
| Notes | source `330c26a2…`、ELF `af43b87ef220367fe4d44e158140001cd79c1e302e1982b2fa5a49d75105fbbe`、manifest `e73f8d20…`、release `61f299f2…` |
| 宿主 | `ui-desktop` `6aa42b62…`、checked-av `auto-ui-tool` `d5a2dc02…`（经 `sw/bin/auto-ui-tool` 入口调用） |

交付提交 `84f0add` 相对 ISO 源 `093a141` 另含 `profiles/dev.nix`（不参与 Live 与安装态求值，但随 `autoos-target-config` 进入 payload）与门禁、文案修正；求值出的系统配置与运行行为不变，未据此重建或重装 ISO。

## 安装机（交 OS-107 独立复验）

VMware Workstation UEFI 虚拟机 `E:/AutoOS/vms/PLAN-106/Aunix-D04.vmx`（8 GB、4 vCPU、60 GB VMDK，VNC 5989），空白盘经 Calamares"Erase disk"安装（EFI 1 GiB + ext4 59 GiB），账户 `d04test`。断开 ISO 从硬盘启动：

- 安装代 Generation 1：`/nix/store/bcg1ijhzqsn08g8pw5554d5lpimdmcbp-nixos-system-nixos-26.05.19800101.dirty`（systemd-boot 唯一条目，Linux 6.18.57）；集成 OUT `skl5xfxhsa102kiw7zvjarmlapam3ji6-autonix-m35-integrated`。
- 启动入口：`/run/current-system/sw/share/applications/autonix-{counter,notes}-{independent,rq}.desktop` 四份，Exec 绑定 `/nix/store/<OUT>/bin/ui-desktop --launch-installed <id> --render-mode <mode> --packages-root … --release-manifest …`；RQHost 由 `/etc/xdg/autostart/autoos-rqhost.desktop` 拉起 `auto-ui-tool rqhost`（默认 `autodesk-rqhost`，末窗关闭后退出）。
- 工具链：用户 PATH 无 `rustc`/`cargo`/`zig`/`auto`；`/nix/store` 只读挂载；应用经 nix-ld 解析 wayland、libxkbcommon、libglvnd、vulkan-loader、openssl 等运行库。
- 配置：`/etc/nixos/configuration.nix` 导入 `./autoos/profiles/target.nix`；Generation 2（开发配置 `79fjrjax…`）链接保留。

## 两种配置

| 配置 | 入口 | 实测（同一安装机） |
|---|---|---|
| 用户配置 | `profiles/target.nix` | Generation 1；无编译器；verify-only 4/4；两款应用独立窗与 RQ 可启动 |
| 开发配置 | `profiles/dev.nix`（SHA-256 `26a3f415c9070899819b80e09ead09346ad9e5d5101dd1c0592afd8519eff34b`） | 切换为 Generation 2：`rustc 1.95.0`、`cargo 1.95.0`、`zig`、`git`；集成 OUT、四菜单、autostart 哈希不变；启动仍选只读 store 包，无编译；`--rollback` 回到 Generation 1 后与安装态一致 |

`auto` CLI 不在 Nix 包内，AV 场景由开发树提供。切换与回退命令见发行仓 `docs/plans/OS-106.md`。本机 `/etc/nixos/autoos/profiles/dev.nix` 系以同字节文件手工置入（ISO payload 来自 `093a141`，不含该文件）。

## 验证结果（AC-01～05）

| 验证 | 结果 |
|---|---|
| AC-01 · V-01 | 包身份、索引、ELF 与 H2/H3、Notes-010 输入一致；错架构、坏摘要、缺发行记录、源摘要失配、缺服务绑定均拒绝 |
| AC-02 · V-02 | ISO 启动、空盘安装、断介质启动、普通账户登录；菜单（启动器点选与 `gio launch`）和命令行均选中本机只读包；RQ 经默认 autostart 宿主出首帧 |
| AC-03 · V-03 | 隔离副本上 5 例坏件/缺服务 rc=1，注入 provider 后 rc=0，原件未改且仍有效；无源码回退启动 |
| AC-03 · V-04 | 安装标识、两种配置与菜单回执已交；两款应用在同一代重开 |
| AC-04 | [独立复审](../reviews/plan-106.md)通过：AC-01～04 全部现场重测；冻结 `84f0add` 门禁 check-config PASS、test-config 34/34、test-m35-integrated 6/6、`nix flake check` 通过 |
| AC-05 | 发行仓 `codex/os-106-distro` 合入 `main`，计划归档，专树经守卫清理，本案材料折叠后删除 |

## 集中验收交接

- **B07-A**　OS-106 名下"包、菜单与发行记录"已闭。Counter 键盘计数（0→1→2）、双实例、断连与重开由 OS-107 在本安装机复测。
- **C03-A**　OS-106 名下"装 Notes 并核服务、数据根和库"已闭（`services=[]`，`NOTES_DATA_DIR=$XDG_DATA_HOME/autoos/notes`，`inbox.db` 生成）。四格中文预编辑、取消、保存、搜索、附件、冲突拒写与重启恢复由 OS-107 复测。

## 已知注记

- `--render-desktop-entry` 渲染 `/run/current-system/...`，安装菜单绑定 `/nix/store/<OUT>/...`；按设计只比较参数结构。
- VNC 方向键经 VMware 映射成 `/`，键盘计数未在本案取证。
- Live 的"Unfree software"页显示 Loading failed（离线），不影响安装。
- 首次 ISO 导出的清单步骤因缺 `AUTOOS_PLAN_REVISION` 失败一次后补跑，ISO 本体未受影响。
