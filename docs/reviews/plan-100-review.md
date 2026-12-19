# OS-100 r4 · Aunix 桌面候选最终复审

2026-12-20 · review_scope: final · outcome: pass · T-09 / AC-06

独立复审人 Codex / os100_review，03:23:17～03:26:01 +08 在独立上下文只读核对。主办人按其结论登记。复审人核对原始来宾证据，未重新连接来宾或执行部署。后续由主办人在 Aunix 复跑冻结并集。现场采用仍由 OS-102 验 H4。

## 冻结范围

- [批准计划 r4](https://github.com/auto-stack/auto-os/blob/17e4d3d96f5ca7995c5efba8e206f9c878f207b1/docs/plans/100-m35-aunix-desktop-release-adoption.md) 全文 SHA-256 `2bffc32463471873e61d16e79045ac0896e51b970572d96320af344ccddda325`。从 §0 到 §8 标题按 LF 取样，与 `5b82222` 相同，SHA-256 `c8a602109f8c44b9be157392a84797feeb9a1331b1781ca28a0e135f453d5d25`。
- `/home/zpm/.codex/worktrees/os-100/auto-os`，`plan-100-dev`，reviewed_commit `a3c84ad7dd4c4780a45221eec927865929e52f95`。有效基线 `53eeab63578b18e55b3dcecff27c060543517034`，实际共同祖先 `4f76447db205961a33b8bf424a4ef50d4ca39e4e` 至基线只有 OS-100、103 的旧计划簿记。复核前后 HEAD 不变，工作树干净。合入仅重放有效基线后的四个实施提交。
- H2 生产 `41f4479bcbb3da1a16b09d648cbee2cce324d512`，发行 `6151fbd72a5c5162f44d02f5760a7b2a1819c9f6`。六仓和五锁、应用 gitlink、编译器、SDK、H2 两代与 H3 的完整摘要见批准计划 §9 的 H2、H3 表。H3 采用发行候选分支的两个输出，未声称发行 main 已合入。

## 判据与独立证据

| 条目 | 复核结果 |
|---|---|
| AC-01 · T-01～03 · V-01 | H1 对上 `6874d50`。核 X1 指纹、X2 146 件，按 Git 原字节重算 Counter 5 项、真实 Notes 28 项含 Todo 4 项。仅加号增量一字节不同，A 加号再上键应为 0→1→2，B 为 0→2→3。每代两种工具 117+56 件，独立 H2 入口各验 16/16。 |
| AC-02 · T-04、05 · V-02 | 相对 H1 仅 7 文件。核 Git 归档、锁、requireFile、双代输入交叉核对与无 fixup 的 runCommand。独立解码导出流 31 个 NAR、1855 文件、168 链接记录，逐项核引用、大小、摘要、drv 和会话原字节。每代 30 个路径，44 件中 32 件原样，其余为两套索引、会话与菜单。16 ELF 保持 H2 身份，无 RPATH、RUNPATH、直接或 loader 解析的 X11。14 个动态候选在闭包，实际映射留 H4。核缺输入、缺 provider 和单字节破坏的拒绝记录。 |
| AC-03 · T-03、05、06 · V-03、04 | 核 `main.rs` 经 `linux_pkg.rs` 的预检、启动路径、`ace_host.rs` 反例和 Notes 的 `repository.at`。`015-notes` 和 `notes` 共用 notes 目录，缺或空 NOTES_DATA_DIR 时注入，非空保留。两包均无外部服务。对 H3 的 26 件及两份实际日志独立核 16 格、四项默认与服务控制。漏格、重复、同数换键、错代均拒，另改首格 target，rc1 指向 A/notes/menu/rq。两轮各 12 项 B05 rc1，均无 spawned。另错菜单拒绝，前后阳性通过。保留首轮缓冲写误判。 |
| AC-04 · T-07 · V-05 | 核 `select` 的暂存、fsync、replace 与清理。独立重算两轮六步索引、文件表、翻位和半写摘要，检查替换处注入 EIO。每轮 A/A/A/A/B/A，12 次入口回读正确，SQLite 哨兵不变且完整性通过。真实 Notes 保存、重开与回退仍待 H4。 |
| AC-05 · T-08 · V-06 | 核 r03 压缩回执 82 件、33 条命令，复用实包 7/7、发行 2/2、安装预检每代 8 项、配置 23/23、ace_host 9/9（含 linux_pkg 四项及 p064/075）。无隐式编译，正式制备另计。W3a 交 UI-278，非图形接手与 W3b 归 OS-102。 |

## 反例、时间与限制

无新增用例或构建，等待 0 秒。以下为复审人实跑墙钟秒，发现和清理未单计。`git diff --check` 0.003，14 项摘要 0.634，发行 `git archive` 0.080，H2 A/B 1.013/0.792，来源、工具和两轮恢复复算 1.458，流式 NAR 1.452，H3 双日志和 8 项负控 0.041，错 target 0.038，压缩回执核对 0.028。漏格、重复、换键、错代在 A 各 68/59/56/58 微秒，在 B 各 57/56/54/57 微秒。工作轮新增用例均有计时，最终 Spark 实包最长 7.591304 秒。真实构建和交互没有用只读核验代签。

未发现丢项、放宽验收、绕过生产入口或新警告。旧 rustfmt 差异、编译警告与 Live 的 `boot.zfs.forceImportRoot` 仍在。`OS102-APP-LINKS` 的 auto-get URL 拒绝仍为 rc1，两个实际产品来源已独立核准。H4、W4、D04/D06/J02 未签。没有修改旧 specs.json。

## 冻结规范增量与下一步

- SD-01 修改 `docs/specs/release/linux-app-launch.md`，补包外发行记录与菜单、旧拒绝门、从 XDG 根派生的两个应用子目录和 Notes 覆盖规则。
- SD-02 新建 `docs/specs/release/m35-desktop-adoption.md`，固化 H1～H3、外部封印、前后字节、闭包和会话、隔离恢复与 H4 待验。H3 的 `closure` 指向 NAR 明细，`closure_sha256` 对应路径列表，分别校验后比较集合。
- `touched_goals: []`。AC-07 交 T-10 核依赖采用、重放等价、冻结并集、规范落地、路线状态与三端清理或具名持有。
