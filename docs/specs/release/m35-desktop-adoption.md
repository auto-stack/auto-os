# M3.5 Aunix 桌面候选的包装、核验与恢复

本契约覆盖 [OS-100 r4](../../plans/archive/100-m35-aunix-desktop-release-adoption.md) 的非图形交付，沿用 [B05 安装态门禁](linux-app-launch.md)。目标为 Aunix 26.05、x86-64 GNU。H4 尚待 [OS-102](../../plans/102-m35-aunix-wayland-acceptance.md) 在真实 COSMIC/Wayland 会话中核验。D04 只能预审。

## 交付与信任依据

| 交接 | 生产与消费 |
|---|---|
| H1 | 发行负责人记录目标代际、锁文件、构建机和旧版恢复方法。候选使用独立测试属性，保持系统、用户 profile 和软件目录不变。 |
| H2 | Spark 从固定源、SDK 和工具制备两代完整 X4。每代包括普通和 checked-av 两套工具、ui980、桌面启动器、Counter、真实 Notes 及包外发行记录。接收方先从独立交接表核压缩包长度与 SHA-256，再安全解包到空目录，核对 `handoff/h2.json` 的外部摘要、两代完整文件集、每件摘要、权限、来源和入口预期。缺任一必需项或来源失配即拒绝。 |
| H3 | Windows 负责[发行仓和复建命令](https://github.com/auto-stack/auto-os-distro/blob/6151fbd72a5c5162f44d02f5760a7b2a1819c9f6/docs/plans/OS-100.md)，Aunix 本地离线构建 `packages.x86_64-linux.m35-desktop-a` 和 `m35-desktop-b`。接收方分开核对外部回执、实际 store 与原始 H2。冻结版本、锁、各代 drv/OUT、NAR 和回执摘要见 [H3 表](../../plans/archive/100-m35-aunix-desktop-release-adoption.md#h3-windows)。 |

Nix 固定原包，构建时校验两代。每个 OUT 的 `payload/` 有 16 个原文件，允许时间与权限规范化，禁止擅自改写 ELF、包或发行清单。另有 `h2.json`、`bin/m35-session` 和四个外层菜单，合计 22 件。若任何候选字节改变，须重新形成来源、交接和适用验证，旧摘要不可顺延。

核对 H3 外部索引及 `receipt_files` 的完整集合。对每代 G，`generations[G].closure` 指 `G.nar.json`，用 `receipt_files` 中该文件的摘要核 NAR 明细。`closure_sha256` 对应 `G.closure` 的路径列表。两者路径集合必须相同，再以 `nix-store -qR`、`nix path-info`、`nix store verify` 和实际 drv 核引用、大小、摘要与依赖闭包。原 H3 每代 30 个路径，合计去重 31。闭包导出供离线复算，不放宽导入信任策略。

## 同代启动与验证

选唯一已核 OUT，`ROOT=$OUT/payload`。在新建的隔离 HOME 和 XDG 根内使用 `"$OUT/bin/m35-session"` 启动命令或测试菜单消费者。会话先核 nix-ld，再设置加载器、库路径与菜单搜索目录。逐件核解释器、NEEDED、RPATH/RUNPATH 及真实 loader 解析。GL 传递依赖可能含 X11，实际进程、库映射和 Wayland 连接必须现场查验。

每代 `counter` 和 `015-notes → notes` 各有 cli/menu 与 independent/rq 的四种组合。安装菜单 `$OUT/share/applications/autonix-$app-$mode.desktop` 的 Exec 必须对应下面的启动参数。预检追加 `--verify-only`。

```bash
"$ROOT/bin/ui-desktop" --launch-installed "$app" --render-mode "$mode" \
  --packages-root "$ROOT/share/autoos/packages" \
  --release-manifest "$ROOT/share/autoos/releases/$app.release.json"
```

两包 `services=[]`。Notes 使用内置 Rust 后端和 SQLite，不要求单独的 notes-service。rq 使用同代 `"$ROOT/libexec/autoos/tools-checked-av/bin/auto-ui-tool" rqhost --pipe "$AUTO_RQHOST_WELLKNOWN"`，客户端共享独占短名。用 [入口核对脚本](../../../scripts/check_m35_h3_matrix.py) 按 [复核命令](../../plans/archive/100-m35-aunix-desktop-release-adoption.md#h3-spark) 对照 H2、两份审计和实际日志，拒绝漏格、重复、同数换键和错代。

## 隔离选择与恢复

只向全新可写的 `PAIR/A`、`PAIR/B` 各复制对应 OUT 的完整 payload，在 PAIR 根放入同一枚已核 `h2.json`。独占此目录。`SEAL` 取 H2 外部索引 SHA-256。

```bash
python3 -B scripts/m35_release_candidate.py select --pair "$PAIR" --sha256 "$SEAL" --generation A
python3 -B scripts/m35_release_candidate.py current --pair "$PAIR" --sha256 "$SEAL"
```

[选择器](../../../scripts/m35_release_candidate.py)核目标与原选择，在同目录写临时索引、刷新并原子替换 `current.json`。基准 A、B 摘要翻位、B 清单半写、替换失败、有效 B、恢复 A 六次重新读取应为 A/A/A/A/B/A。每步核索引、完整文件集、入口和隔离数据库。不能确认旧件时保留故障现场，从原 OUT 在新目录重建 A，禁止改写 store 或真实用户数据。

H4 逐格核实际菜单和命令启动、包只读、数据可写及宿主失联恢复。Counter 点击加号再按上键，A 和恢复 A 为 0→1→2，B 为 0→2→3。Notes 须在同一隔离测试库上验证中文保存重开、写失败重试、坏件保旧、升级和回退回读。合成哨兵仅证明切换过程保留了副本。
