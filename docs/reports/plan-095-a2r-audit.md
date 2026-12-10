# PLAN-095 Windows A2R 应用审计

2026-12-10 19:14:34 +0800 开始。**28/28** 个 active ACE 应用均已运行，**6 个达到 A2R 首帧，22 个未达到**。检查在独立 Windows 桌面子会话中完成，后端拓扑为 merged，媒体和照片目录为空。通过条件为退出码 0、引擎为 A2R、至少一帧且证据无错误。

## 候选 SHA-256 校验

清单的 `artifacts` 字段登记启动器使用的 BLAKE3。新增的 `sha256` 字段由宿主盖章时计算。V-NEG 与审计入口从磁盘重新计算三个文件的 SHA-256。真实宿主探针验证了带旧 Kanban 入口的配置和存储在盖章前后字节一致。

| 产物 | SHA-256 |
|---|---|
| `auto-ui-tool.exe` | `996b0098c8410b5644f7f5caecf3507157c7d316b358a190cad276735f0dc4aa` |
| `ui-desktop.exe` | `721dffe272b1c61f54571a606cbabaf7ed3a81588e8343770b3bf77c9ac816c1` |
| `auto.exe` | `0aa2cfb5e02a700f497a46190772426fa47742c3cadd07361d5809a0443e2d1b` |

| 验证 | 结果 | 总耗时 |
|---|---|---:|
| V-NEG / V-COMBINE / B-A01 | 5/5 通过 | 13.953 s |
| 实际盖章、篡改、缺文件 | 3/3 通过 | 0.183 s |
| 组合子模块健康 | 28 个 manifest repo 条目，0 个缺 pac.at | 12.308 s |

## 冻结提交与候选重建

`Windows-11-10.0.26300-SP0`、`rustc 1.98.0 (88d9e12ae 2026-08-18)`、Python `3.14.2`。

| 仓库 | 提交 |
|---|---|
| `auto-os` | `f7d226d92bbe1cfa6f999efb0b43e4a58bc7648c` |
| `auto-lang` | `d6aa2f1bdf4c461416aaa6fddf1ed130608dbad0` |
| `auto-ui` | `d50a3ac340f99f215f1faf78b2db3511a38866a1` |
| `auto-man` | `43dacdec10643a3d8dce41a108c0ac9e95406a54` |
| `auto-web` | `60ff12fbaaf1d86a3855f9db62eefcee2edc7c64` |
| `auto-down` | `6cdc26304a4c5273a33fe8ab7b13cd5729fd8207` |
| `auto-musk` | `0914286bc23e354cb3a120072cb8253f335b8c46` |
| `jade-edit` | `52fc8fdee6efbda1fdf6747f32441fc96acaef8b` |

以上提交在独立的同级检出中使用。三次 Cargo 都是 dev 构建，共享本计划独立的 target。源码装配、逐应用 pin 和候选文件在审计前后均通过核对。

| 构建仓库 | 命令 | 总耗时 |
|---|---|---:|
| `auto-man` | `cargo build --locked --offline -j 12 -p auto --bin auto --features mpv-widget` | 175.517 s |
| `auto-ui` | `cargo build --locked --offline -j 12 -p auto-ui-tools --bin auto-ui-tool --features auto-ui-runtime/mpv-widget,ace-vue` | 257.092 s |
| `auto-os` | `cargo build --locked --offline -j 12 -p os-desktop --bin ui-desktop --features ace-min` | 185.106 s |

三项构建合计 617.716 s。`apps.manifest` SHA-256 为 `9c4e0f8eb7805bc6c5863edca6b7ca0c786a873a06db06ef4b1c597ee07b8be8`。

## 28 应用冷启动结果

审计总计 **670.131 s**，输入预检 4.869 s，单应用进程预算 240 s，本轮没有进程超时。每个应用使用独立冷缓存、日志、存储和证据目录。模块就绪时刻取 A2R receipt 的写入时间，相对于本应用开始。总时间包含进程退出与日志收集。

| 结果 | 数量 | 应用 |
|---|---:|---|
| ACE/AV 后端 | 7 | auto-musk, jade-garden, auto-term, 036-tetris, 013-todo, 031-paint, os-config |
| 前端源码绑定 | 3 | 037-klondike, 015-notes, 018-book-reader |
| 通过 | 6 | 038-minesweeper, 039-syslog, 011-calculator, 012-clock, 020-music-player, 025-sys-monitor |
| 生成 Rust 编译 | 5 | 028-launcher, 030-video-player, 029-photo-gallery, 026-database, auto-get |
| A2R 降阶或模块 | 7 | jade-edit, 014-weather, 016-calendar, 017-chat, 023-realworld, 027-file-manager, 024-charts |

| 应用 | 组合提交 | 结果 | 总时间 / s | 模块就绪 / s | 帧 | 首个诊断 |
|---|---|---|---:|---:|---:|---|
| auto-musk | `0914286bc23e` | ACE/AV 后端 | 1.995 | 1.762 | — | source.json-unsupported  ·  back::api:95:22: unsupported json value primitive `json.type_of` |
| jade-garden | `6cdc26304a4c` | ACE/AV 后端 | 2.017 | 1.791 | — | source.json-unsupported  ·  back::api:97:22: unsupported json value primitive `json.type_of` |
| auto-term | `241073d2ff1e` | ACE/AV 后端 | 10.088 | 8.724 | — | source.module-missing  ·  module `back::db`: unknown module `auto.term` |
| 037-klondike | `6d545f420f90` | 前端源码绑定 | 4.202 | — | — | source.age.component-unsupported: the component slice supports `int`/`i32`/`bool`/`str`/`f32`/`f64` and `[]T`/`[N]T`/`List` model fields; field `st_col0_cards` is `[]` |
| 036-tetris | `e1629d545731` | ACE/AV 后端 | 8.161 | 8.035 | — | source.module-missing  ·  module `back::db`: unknown module `auto.env` |
| 038-minesweeper | `d73328bc766e` | 通过 | 3.910 | 2.002 | 7 | — |
| 028-launcher | `92ff75c33267` | 生成 Rust 编译 | 175.588 | — | — | E0308  ·  error[E0308]: mismatched types |
| 039-syslog | `42d0b5fe1c3e` | 通过 | 3.873 | 2.241 | 10 | — |
| jade-edit | `52fc8fdee6ef` | A2R 降阶或模块 | 91.773 | — | — | a2r.module: A2xReject { code: "a2x.unsupported-expr", detail: "intrinsic `auto.widget.console.clear.v1` is outside the compute surface" } |
| 011-calculator | `685888623f67` | 通过 | 9.110 | 6.307 | 11 | — |
| 012-clock | `bb8684d01ce4` | 通过 | 12.361 | 10.384 | 1 | — |
| 013-todo | `239b3a6addb9` | ACE/AV 后端 | 60.196 | 57.851 | — | source.module-missing  ·  module `back::git_plans`: unknown module `auto` |
| 014-weather | `d8952aa7d51c` | A2R 降阶或模块 | 7.129 | — | — | a2r.module: A2xReject { code: "a2x.unsupported-expr", detail: "cannot pack `record` into `A2xDyn`" } |
| 015-notes | `99840140def5` | 前端源码绑定 | 0.903 | — | — | source.age.component-unsupported: store `NotesStore` handler `FpEditDraft` parameter `v` has no type annotation and the store declares no `msg` block to take the payload from |
| 016-calendar | `27318d5e8206` | A2R 降阶或模块 | 2.353 | — | — | a2r.module: A2xReject { code: "a2x.unsupported-expr", detail: "use-after-move: the root `l34___age_hl_0_46_1_cur_due` moved at its `.move` site and is dead here (read at 163..196)" } |
| 017-chat | `3b433f53ff95` | A2R 降阶或模块 | 2.745 | — | — | a2r.module: A2xReject { code: "a2x.unsupported-expr", detail: "intrinsic `auto.widget.time.now-ms.v1` is outside the compute surface" } |
| 018-book-reader | `e47132904cbf` | 前端源码绑定 | 7.544 | — | — | source.age.component-unsupported: the component slice supports `int`/`i32`/`bool`/`str`/`f32`/`f64` and `[]T`/`[N]T`/`List` model fields; field `st_real_books` is `[]` |
| 023-realworld | `bb0b5915f86a` | A2R 降阶或模块 | 5.448 | — | — | a2r.module: A2xReject { code: "a2r.module.payload", detail: "seed field `st_me` has type `User` — this slice carries int/bool/float/str only" } |
| 030-video-player | `d42318bb279f` | 生成 Rust 编译 | 9.165 | — | — | E0308  ·  error[E0308]: mismatched types |
| 020-music-player | `60aa1a244a31` | 通过 | 16.843 | 14.323 | 1 | — |
| 029-photo-gallery | `d9b0b96bb616` | 生成 Rust 编译 | 4.313 | — | — | E0308  ·  error[E0308]: mismatched types |
| 031-paint | `bea698c920bb` | ACE/AV 后端 | 3.776 | 3.665 | — | source.widget-host-unsupported  ·  back::api:10:5: unsupported widget host builtin `fs.write` |
| 025-sys-monitor | `5b3a43c1a439` | 通过 | 81.622 | 76.973 | 1 | — |
| 026-database | `4074075c2d21` | 生成 Rust 编译 | 5.278 | — | — | E0596  ·  error[E0596]: cannot borrow `e14` as mutable, as it is not declared as mutable |
| 027-file-manager | `62152dea5630` | A2R 降阶或模块 | 37.685 | — | — | a2r.module: A2xReject { code: "a2x.unsupported-expr", detail: "cannot pack `record` into `A2xDyn`" } |
| 024-charts | `e68bd2055ee0` | A2R 降阶或模块 | 17.102 | — | — | a2r.module: A2xReject { code: "a2x.unsupported-expr", detail: "cannot pack `record` into `A2xDyn`" } |
| auto-get | `ec841ef89c47` | 生成 Rust 编译 | 16.661 | — | — | E0106, E0308  ·  error[E0106]: missing lifetime specifier |
| os-config | `2e1b8cda10a6` | ACE/AV 后端 | 59.385 | 58.802 | — | source.syntax  ·  expected parameter name, found `spec` |

Launcher 在本轮生成 61.58 MiB Rust 源，源码在 18.791 s 时写入。175.588 s 时以 Rust 编译错误退出。

首个 E0308 位于生成 Rust 第 8748 行。文本显示辅助函数 `a2x_str_display_i32` 要求 `i32`，实参为 `A2xDyn`。该错误发生在模块发布前，缓存启动测量依赖先产出可加载模块。
Video Player 和 Photo Gallery 的首条 rustc 诊断也指向同一参数类型错配。

## Calculator 交互复验

在 A2R 会话中执行 2 + 3 =，分别比较按钮、直接消息和混合路径。四次按钮点击发布显示值 5。四次直接消息均由 Rust 客体派发，Equals 的回执为 5，同次帧的显示值为 0。混合路径的最后一次按钮计算出现 Invalid expression。

| 输入 | 客体派发 | 最后派发显示 | 帧显示 | 单会话 / s | 复跑脚本参数 |
|---|---:|---:|---:|---:|---|
| 前三次直接消息，最后一次按钮 | 3 | 0 | 0 | 7.001 | `1:send:0:Digit:2,2:send:0:Operator:+,3:send:0:Digit:3,4:clickmsg:0:Equals` |
| 四次按钮点击 | 0 | 5 | 5 | 6.852 | `1:click:0:17,2:click:0:19,3:click:0:18,4:click:0:23` |
| 四次直接消息 | 4 | 5 | 0 | 5.647 | `1:send:0:Digit:2,2:send:0:Operator:+,3:send:0:Digit:3,4:send:0:Equals` |

复现时附加 `--only 011-calculator --script <上表参数>`，从 `evidence.json` 对照 `dispatch_log`、`guest_dispatches` 和 `frames[0].states`。交互复验独立于 28 应用首帧计数。

## 复跑

在承载上述提交的同级检出组内执行。保留同一份 `apps.manifest`，组合应用按该提交的 gitlink 检出。外部应用使用表中的 auto-musk、auto-down、jade-edit 提交。运行 `git submodule status --recursive` 和 `pwsh -File scripts/check-app-submodules.ps1` 复核组合。

复跑现成候选时，从上述同级检出组中的 AutoOS 根目录运行。每次给 `--output-dir` 一个新目录。追加 `--only 028-launcher` 可单独复现一个应用。退出码 1 表示应用未全部通过，完整性以 JSON 的 `remaining=0` 和 `input_readback=verified` 为准。

```powershell
$auditRoot = 'D:/autostack/plan-artifacts/plan-095'
python -B scripts/tests/audit_a2r_apps.py `
  --candidate-dir "$auditRoot/candidate" `
  --repo-pins "$auditRoot/repos.json" --app-pins "$auditRoot/apps.json" `
  --host-commit f7d226d92bbe1cfa6f999efb0b43e4a58bc7648c `
  --timeout 240 --mpv D:/autostack/tools/mpv/libmpv-2.dll `
  --output-dir "$auditRoot/replay-$(Get-Date -Format yyyyMMdd-HHmmss)"
```

要重建候选，在表中的三个仓根执行对应的 Cargo 命令，设置同一个空 `CARGO_TARGET_DIR`。从其 `debug` 子目录复制三个 exe 到新的候选目录并执行 `ui-desktop.exe --ace-stamp-candidate <候选目录>`。先运行 `python -B scripts/tests/test_v_neg_and_ba01.py --candidate-dir <候选目录>`，再启动审计。

媒体依赖使用 `D:\autostack\tools\mpv\libmpv-2.dll`，SHA-256 为 `673e6397920ab64a9c5b3a618f7f16d38854efe72b58665f1f84e4e873b763a4`。`full-audit/report.json` 保存完整 pin、绝对入口、进程参数、诊断和日志路径。各应用目录保存完整 stdout、stderr 和可用的帧证据与模块。

### 应用 pin 输入

恢复 `apps.json` 时使用以下精确值。`repos.json` 是上方仓库提交表按仓名映射到提交的 JSON 对象，移除 `auto-os` 键。

```json
[
  {
    "id": "auto-musk",
    "repo": "../auto-musk/front/ace",
    "commit": "0914286bc23e354cb3a120072cb8253f335b8c46"
  },
  {
    "id": "jade-garden",
    "repo": "../auto-down/jade-garden/front/ace",
    "commit": "6cdc26304a4c5273a33fe8ab7b13cd5729fd8207"
  },
  {
    "id": "auto-term",
    "repo": "apps/auto-term/app",
    "commit": "241073d2ff1ecf8c6146faa66e53636647d05d87"
  },
  {
    "id": "037-klondike",
    "repo": "apps/auto-solitaire",
    "commit": "6d545f420f9005225563348cb4e607462e08add2"
  },
  {
    "id": "036-tetris",
    "repo": "apps/auto-tetris",
    "commit": "e1629d5457310fb87488485f6cd68af60267575b"
  },
  {
    "id": "038-minesweeper",
    "repo": "apps/auto-minesweeper",
    "commit": "d73328bc766e794a265f2715b5f7f096d30ef787"
  },
  {
    "id": "028-launcher",
    "repo": "apps/auto-launcher",
    "commit": "92ff75c33267a1dd2ea4a49fd8826e844d8f2cf3"
  },
  {
    "id": "039-syslog",
    "repo": "apps/auto-syslog",
    "commit": "42d0b5fe1c3e219c9d0af8b98f18b2e06728fd82"
  },
  {
    "id": "jade-edit",
    "repo": "../jade-edit",
    "commit": "52fc8fdee6efbda1fdf6747f32441fc96acaef8b"
  },
  {
    "id": "011-calculator",
    "repo": "apps/auto-calc",
    "commit": "685888623f6721e027df6488ec6780a00975ab97"
  },
  {
    "id": "012-clock",
    "repo": "apps/auto-clock",
    "commit": "bb8684d01ce415190ad6a050f385947478fb9aa5"
  },
  {
    "id": "013-todo",
    "repo": "apps/auto-todo",
    "commit": "239b3a6addb94c0022130c9abea6b19e5e3bff64"
  },
  {
    "id": "014-weather",
    "repo": "apps/auto-weather",
    "commit": "d8952aa7d51cd7b5abf9598fc80fd4c91f182550"
  },
  {
    "id": "015-notes",
    "repo": "apps/auto-notes",
    "commit": "99840140def5c44e7b3aeb2d05e05d1c1a7e517d"
  },
  {
    "id": "016-calendar",
    "repo": "apps/auto-calendar",
    "commit": "27318d5e8206d56f245eb06eae309234fb58c7f2"
  },
  {
    "id": "017-chat",
    "repo": "apps/auto-chat",
    "commit": "3b433f53ff95ea19299236d27e1a88182c2c6cd6"
  },
  {
    "id": "018-book-reader",
    "repo": "apps/auto-reader",
    "commit": "e47132904cbf939455f53464216c5f61b510680a"
  },
  {
    "id": "023-realworld",
    "repo": "apps/auto-blog",
    "commit": "bb0b5915f86a97b07872334719d11c6e381e3d58"
  },
  {
    "id": "030-video-player",
    "repo": "apps/auto-video",
    "commit": "d42318bb279f513db87009ba1f235cb08bac7105"
  },
  {
    "id": "020-music-player",
    "repo": "apps/auto-music",
    "commit": "60aa1a244a3176c6e861378281238e8a9d4c1688"
  },
  {
    "id": "029-photo-gallery",
    "repo": "apps/auto-photos",
    "commit": "d9b0b96bb6161eda4783b175b2e552945157d3cf"
  },
  {
    "id": "031-paint",
    "repo": "apps/auto-paint",
    "commit": "bea698c920bb11c2076e38c54615402159c10d23"
  },
  {
    "id": "025-sys-monitor",
    "repo": "apps/auto-monitor",
    "commit": "5b3a43c1a439e7cd0ecc5c0c5e8c4df00767aca9"
  },
  {
    "id": "026-database",
    "repo": "apps/auto-database",
    "commit": "4074075c2d2141de5265c2eb41079df7799b8f03"
  },
  {
    "id": "027-file-manager",
    "repo": "apps/auto-explorer",
    "commit": "62152dea563087ea2522f3387a6751e47872bac6"
  },
  {
    "id": "024-charts",
    "repo": "apps/auto-charts",
    "commit": "e68bd2055ee0dbe59ddb859a3fdce4abf539334a"
  },
  {
    "id": "auto-get",
    "repo": "apps/auto-get",
    "commit": "ec841ef89c47194a5b11d5657d6f6a69c645082c"
  },
  {
    "id": "os-config",
    "repo": "apps/auto-os-config/auto",
    "commit": "2e1b8cda10a6f65c1381ab4ec5fab20ec37d830e"
  }
]
```

[PLAN-095 执行记录](../plans/archive/095-ace-candidate-a2r-audit.md) · [复审记录](../reviews/plan-095-a2r-audit-review.md)
