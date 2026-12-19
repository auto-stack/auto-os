# 来源与证据索引

核查日期：2026-10-22。共 62 个 GitHub 仓库；其中 41 个取得 README 正文，9 个进一步读取源码/依赖/许可。另有 25 个官方网页/标准入口（Spotify 无可读正文），不按网页数量衡量研究质量。

2026-10-29 增补：[界面来源索引](interface-evidence.json)，包括官方产品图片、手册与演示入口，以及 Readest 当日元数据。原 62 条记录保留原核查日期，不因补索引宣称全部重审；未保存逐状态截图、未运行竞品，不新增实测 C。研究产出方法见[配套流程](productization-sequence.md)。

## 如何理解本表

A-metadata-only 仅确认仓库身份/描述/聚合许可；A-readme 读到官方说明；B-source-or-license 表示抽样读到代码、依赖清单或许可，范围见结构化目录的 examined_files。没有竞品实测 C。默认分支资料会变化；核心三项给固定 SHA，其他为核查当日观察，采用前应重核固定版本。

语言来自 GitHub 主语言元数据，不是完整架构。license_api 是聚合判断，NOASSERTION/空值不是“没有限制”，明确值也不覆盖全部文件/依赖/图标/字体。本表不是复用许可清单。

完整字段见 [sources.json](sources.json)。许可异常与归档条目是研究发现，不能从候选表默默删除。

## GitHub 项目

| ID | 领域 / 项目 | 证据 | 聚合许可 | 归档 |
|---|---|---|---|---|
| GH-001 | files / [lgse/strata](https://github.com/lgse/strata) | B-source-or-license | MIT | 否 |
| GH-002 | files / [KDE/dolphin](https://github.com/KDE/dolphin) | A-metadata-only | NOASSERTION | 否 |
| GH-003 | files / [pop-os/cosmic-files](https://github.com/pop-os/cosmic-files) | A-readme | GPL-3.0 | 否 |
| GH-004 | files / [sxyazi/yazi](https://github.com/sxyazi/yazi) | A-readme | MIT | 否 |
| GH-005 | reading / [readest/readest](https://github.com/readest/readest) | B-source-or-license | AGPL-3.0 | 否 |
| GH-006 | reading / [johnfactotum/foliate](https://github.com/johnfactotum/foliate) | A-metadata-only | GPL-3.0 | 否 |
| GH-007 | reading / [koreader/koreader](https://github.com/koreader/koreader) | A-metadata-only | AGPL-3.0 | 否 |
| GH-008 | reading / [kovidgoyal/calibre](https://github.com/kovidgoyal/calibre) | A-metadata-only | GPL-3.0 | 否 |
| GH-009 | reading / [johnfactotum/foliate-js](https://github.com/johnfactotum/foliate-js) | B-source-or-license | MIT | 否 |
| GH-010 | knowledge / [laurent22/joplin](https://github.com/laurent22/joplin) | B-source-or-license | NOASSERTION | 否 |
| GH-011 | knowledge / [logseq/logseq](https://github.com/logseq/logseq) | A-metadata-only | AGPL-3.0 | 否 |
| GH-012 | knowledge / [AppFlowy-IO/AppFlowy](https://github.com/AppFlowy-IO/AppFlowy) | A-metadata-only | AGPL-3.0 | 否 |
| GH-013 | knowledge / [TriliumNext/Trilium](https://github.com/TriliumNext/Trilium) | A-readme | AGPL-3.0 | 否 |
| GH-014 | knowledge / [outline/outline](https://github.com/outline/outline) | B-source-or-license | NOASSERTION | 否 |
| GH-015 | tasks-calendar / [alainm23/planify](https://github.com/alainm23/planify) | A-readme | GPL-3.0 | 否 |
| GH-016 | tasks-calendar / [nextcloud/calendar](https://github.com/nextcloud/calendar) | A-readme | AGPL-3.0 | 否 |
| GH-017 | tasks-calendar / [gnome/gnome-calendar](https://github.com/GNOME/gnome-calendar) | A-metadata-only | GPL-3.0 | 否 |
| GH-018 | tasks-calendar / [wekan/wekan](https://github.com/wekan/wekan) | A-readme | MIT | 否 |
| GH-019 | tasks-calendar / [plankanban/planka](https://github.com/plankanban/planka) | B-source-or-license | NOASSERTION | 否 |
| GH-020 | launcher / [Flow-Launcher/Flow.Launcher](https://github.com/Flow-Launcher/Flow.Launcher) | A-readme | MIT | 否 |
| GH-021 | launcher / [albertlauncher/albert](https://github.com/albertlauncher/albert) | A-metadata-only | NOASSERTION | 否 |
| GH-022 | launcher / [vicinaehq/vicinae](https://github.com/vicinaehq/vicinae) | A-readme | GPL-3.0 | 否 |
| GH-023 | media / [strawberrymusicplayer/strawberry](https://github.com/strawberrymusicplayer/strawberry) | A-readme | GPL-3.0 | 否 |
| GH-024 | media / [navidrome/navidrome](https://github.com/navidrome/navidrome) | A-readme | GPL-3.0 | 否 |
| GH-025 | media / [mpv-player/mpv](https://github.com/mpv-player/mpv) | B-source-or-license | NOASSERTION | 否 |
| GH-026 | media / [videolan/vlc](https://github.com/videolan/vlc) | A-metadata-only | GPL-2.0 | 否 |
| GH-027 | media / [immich-app/immich](https://github.com/immich-app/immich) | A-readme | AGPL-3.0 | 否 |
| GH-028 | media / [nomacs/nomacs](https://github.com/nomacs/nomacs) | A-readme | GPL-3.0 | 否 |
| GH-029 | media / [KDE/krita](https://github.com/KDE/krita) | A-metadata-only | GPL-3.0 | 否 |
| GH-030 | media / [excalidraw/excalidraw](https://github.com/excalidraw/excalidraw) | A-readme | MIT | 否 |
| GH-031 | developer / [dbeaver/dbeaver](https://github.com/dbeaver/dbeaver) | A-readme | Apache-2.0 | 否 |
| GH-032 | developer / [sqlitebrowser/sqlitebrowser](https://github.com/sqlitebrowser/sqlitebrowser) | A-readme | NOASSERTION | 否 |
| GH-033 | developer / [apache/echarts](https://github.com/apache/echarts) | A-readme | Apache-2.0 | 否 |
| GH-034 | developer / [vega/vega-lite](https://github.com/vega/vega-lite) | A-readme | BSD-3-Clause | 否 |
| GH-035 | developer / [aristocratos/btop](https://github.com/aristocratos/btop) | A-readme | Apache-2.0 | 否 |
| GH-036 | developer / [wezterm/wezterm](https://github.com/wezterm/wezterm) | B-source-or-license | NOASSERTION | 否 |
| GH-037 | developer / [ghostty-org/ghostty](https://github.com/ghostty-org/ghostty) | A-readme | MIT | 否 |
| GH-038 | developer / [nushell/nushell](https://github.com/nushell/nushell) | A-readme | MIT | 否 |
| GH-039 | developer / [fish-shell/fish-shell](https://github.com/fish-shell/fish-shell) | B-source-or-license | NOASSERTION | 否 |
| GH-040 | developer / [PowerShell/PowerShell](https://github.com/PowerShell/PowerShell) | A-readme | MIT | 否 |
| GH-041 | developer / [openai/codex](https://github.com/openai/codex) | A-readme | Apache-2.0 | 否 |
| GH-042 | developer / [Aider-AI/aider](https://github.com/Aider-AI/aider) | A-readme | Apache-2.0 | 否 |
| GH-043 | developer / [zed-industries/zed](https://github.com/zed-industries/zed) | A-readme | NOASSERTION | 否 |
| GH-044 | developer / [helix-editor/helix](https://github.com/helix-editor/helix) | A-readme | MPL-2.0 | 否 |
| GH-045 | communication-publishing / [element-hq/element-web](https://github.com/element-hq/element-web) | A-readme | AGPL-3.0 | 否 |
| GH-046 | communication-publishing / [element-hq/synapse](https://github.com/element-hq/synapse) | A-metadata-only | AGPL-3.0 | 否 |
| GH-047 | communication-publishing / [TryGhost/Ghost](https://github.com/TryGhost/Ghost) | A-readme | MIT | 否 |
| GH-048 | communication-publishing / [getzola/zola](https://github.com/getzola/zola) | A-readme | EUPL-1.2 | 否 |
| GH-049 | communication-publishing / [RSSNext/Folo](https://github.com/RSSNext/Folo) | A-readme | AGPL-3.0 | 否 |
| GH-050 | utilities / [Qalculate/libqalculate](https://github.com/Qalculate/libqalculate) | A-readme | GPL-2.0 | 否 |
| GH-051 | utilities / [GNOME/gnome-clocks](https://github.com/GNOME/gnome-clocks) | A-readme | GPL-2.0 | 否 |
| GH-052 | utilities / [GNOME/gnome-weather](https://github.com/GNOME/gnome-weather) | A-readme | GPL-2.0 | 否 |
| GH-053 | utilities / [GNOME/gnome-mines](https://github.com/GNOME/gnome-mines) | A-readme | GPL-3.0 | 否 |
| GH-054 | utilities / [GNOME/aisleriot](https://github.com/GNOME/aisleriot) | A-metadata-only | CC0-1.0 | 否 |
| GH-055 | utilities / [gabrielecirulli/2048](https://github.com/gabrielecirulli/2048) | A-metadata-only | MIT | 否 |
| GH-056 | extensions / [qBittorrent/qBittorrent](https://github.com/qbittorrent/qBittorrent) | A-metadata-only | NOASSERTION | 否 |
| GH-057 | extensions / [aria2/aria2](https://github.com/aria2/aria2) | A-metadata-only | GPL-2.0 | 否 |
| GH-058 | extensions / [keepassxreboot/keepassxc](https://github.com/keepassxreboot/keepassxc) | A-metadata-only | NOASSERTION | 否 |
| GH-059 | extensions / [syncthing/syncthing](https://github.com/syncthing/syncthing) | A-metadata-only | MPL-2.0 | 否 |
| GH-060 | extensions / [restic/restic](https://github.com/restic/restic) | A-metadata-only | BSD-2-Clause | 否 |
| GH-061 | negative-example / [ciderapp/Cider](https://github.com/ciderapp/Cider) | A-metadata-only | AGPL-3.0 | 是 |
| GH-062 | negative-example / [matrix-org/synapse](https://github.com/matrix-org/synapse) | A-metadata-only | Apache-2.0 | 是 |

## 需要特别核对的许可/来源

- **lgse/strata**：主体 MIT；Cargo 默认 rar feature 包含 UnRAR 依赖，README 明示 non-free，不能将整个发布包笼统称为纯 MIT。
- **laurent22/joplin**：已读根 LICENSE：默认 AGPL-3.0-or-later，子目录可另有许可；图标/商标另有条件。
- **outline/outline**：已读 LICENSE：当前为 Business Source License 1.1，不能归为宽松开源依赖；仅作设计参考，转换日期和版本见原文。
- **plankanban/planka**：已读 LICENSE.md：PLANKA Community License 1.1；含商业/Pro 边界，不因 README 自称 open source 就认定 OSI 开源。
- **mpv-player/mpv**：已读 Copyright：默认 GPLv2+，排除 GPL-only 文件的构建可走 LGPLv2.1+；需核对实际构建、文件和依赖。
- **wezterm/wezterm**：已读 LICENSE.md：主体 MIT，附带字体有其他许可。
- **fish-shell/fish-shell**：已读 COPYING：大部分 GPLv2，包含其他许可；逐组件复核。
- **GNOME/aisleriot**：GitHub 聚合元数据报 CC0-1.0；COPYING 未取到，不能当游戏代码/图形资源的统一许可，待逐文件复核。
- **ciderapp/Cider**：当前仓为已归档 Cider 1；不作为活跃音乐播放器主参考。
- **matrix-org/synapse**：旧仓已归档；本轮改用 element-hq/synapse。

这是原始声明与初筛结论，不代替实际版本/组件及分发形式审核。GPL/AGPL 不等于不能使用；源码可见也不等于符合开源许可。

## 核心源码抽样固定版本

- [lgse/strata @ 809e2f5244b2](https://github.com/lgse/strata/tree/809e2f5244b24326a73514b071fe8f4cb530c6c1)：[Cargo.toml](https://github.com/lgse/strata/blob/809e2f5244b24326a73514b071fe8f4cb530c6c1/Cargo.toml)、[docs/preview-sandbox.md](https://github.com/lgse/strata/blob/809e2f5244b24326a73514b071fe8f4cb530c6c1/docs/preview-sandbox.md)、[src/services/search.rs](https://github.com/lgse/strata/blob/809e2f5244b24326a73514b071fe8f4cb530c6c1/src/services/search.rs)、[src/services/jobs.rs](https://github.com/lgse/strata/blob/809e2f5244b24326a73514b071fe8f4cb530c6c1/src/services/jobs.rs)。
- [readest/readest @ 6b2229ea5fa1](https://github.com/readest/readest/tree/6b2229ea5fa18ece2d6b90f1ba33c88ae13f4b6e)：[apps/readest-app/package.json](https://github.com/readest/readest/blob/6b2229ea5fa18ece2d6b90f1ba33c88ae13f4b6e/apps/readest-app/package.json)、[.gitmodules](https://github.com/readest/readest/blob/6b2229ea5fa18ece2d6b90f1ba33c88ae13f4b6e/.gitmodules)、[apps/readest-app/src/types/book.ts](https://github.com/readest/readest/blob/6b2229ea5fa18ece2d6b90f1ba33c88ae13f4b6e/apps/readest-app/src/types/book.ts)、[apps/readest-app/src/types/annotator.ts](https://github.com/readest/readest/blob/6b2229ea5fa18ece2d6b90f1ba33c88ae13f4b6e/apps/readest-app/src/types/annotator.ts)、[apps/readest-app/src/services/appService.ts](https://github.com/readest/readest/blob/6b2229ea5fa18ece2d6b90f1ba33c88ae13f4b6e/apps/readest-app/src/services/appService.ts)。
- [johnfactotum/foliate-js @ 78914aef4466](https://github.com/johnfactotum/foliate-js/tree/78914aef4466eb960965702401634c2cb348e9b1)：[view.js](https://github.com/johnfactotum/foliate-js/blob/78914aef4466eb960965702401634c2cb348e9b1/view.js)、[epubcfi.js](https://github.com/johnfactotum/foliate-js/blob/78914aef4466eb960965702401634c2cb348e9b1/epubcfi.js)。

Readest/Strata 的 README 与依赖清单已按上列 SHA 重读并确认与初次观察一致。未运行项目，不把 README 的性能/稳定性表述当独立实测。

## 官方产品页与实现/标准文档

| ID | 来源 | 用途与边界 |
|---|---|---|
| WEB-01 | [Dolphin 产品页](https://apps.kde.org/dolphin/) | 文件管理成熟产品定位与功能 |
| WEB-02 | [Raycast](https://www.raycast.com/) | 商业命令面板/扩展/动作参考 |
| WEB-03 | [Obsidian](https://obsidian.md/) | 本地知识工作产品定位 |
| WEB-04 | [Todoist](https://www.todoist.com/) | 任务捕获/Today/Upcoming 产品流程 |
| WEB-05 | [Notion](https://www.notion.com/product) | 协作工作区市场定位 |
| WEB-06 | [Trello](https://trello.com/) | 看板与整合产品定位 |
| WEB-07 | [Apple Books](https://www.apple.com/apple-books/) | 内容消费/阅读听书产品定位 |
| WEB-08 | [Google Photos](https://www.google.com/photos/about/) | 照片组织/编辑/备份定位 |
| WEB-09 | [VS Code](https://code.visualstudio.com/) | 编辑工具生态定位；产品二进制与源码许可区分 |
| WEB-10 | [TablePlus](https://tableplus.com/) | 商业原生数据库工具定位 |
| WEB-11 | [Datawrapper](https://www.datawrapper.de/) | 从数据到图表与导出的产品定位 |
| WEB-12 | [Firefox](https://www.firefox.com/en-US/) | 外部浏览器集成候选 |
| WEB-13 | [LibreOffice](https://www.libreoffice.org/) | 外部办公套件集成候选 |
| WEB-14 | [LibreOffice licenses](https://www.libreoffice.org/licenses/) | 主体与组件许可边界 |
| WEB-15 | [Thunderbird](https://www.thunderbird.net/en-US/) | 外部邮件/日历/联系人候选 |
| WEB-16 | [Vikunja](https://vikunja.io/) | 自托管/列表/看板/甘特及 AGPL 声明；GitHub 初查路径失败后改官网 |
| WEB-17 | [Open-Meteo API](https://open-meteo.com/en/docs) | 天气数据 provider；使用条款采用前另审 |
| WEB-18 | [XDG Desktop Portal](https://flatpak.github.io/xdg-desktop-portal/docs/) | Linux 系统接缝 |
| WEB-19 | [mpv JSON IPC](https://mpv.io/manual/stable/#json-ipc) | 媒体控制候选；嵌入表面需探针 |
| WEB-20 | [RFC 5545](https://www.rfc-editor.org/info/rfc5545/) | iCalendar 标准入口；相关更新另查 |
| WEB-21 | [SQLite FTS5](https://www.sqlite.org/fts5.html) | 全文索引候选；中文未实测 |
| WEB-22 | [Krita](https://krita.org/en/) | 专业绘画范围对照 |
| WEB-23 | [Apps for GNOME](https://apps.gnome.org/) | 轻量系统应用分工参照 |
| WEB-24 | [qBittorrent](https://www.qbittorrent.org/) | 下载客户端与 Qt/libtorrent 定位 |
| WEB-25 | [Spotify](https://open.spotify.com/) | 无可读正文；仅候选定位，不展开功能结论 |

## AutoOS 与本地只读材料

本仓读取时 HEAD 为 `2b210066ef6855a5f584b118a020015b4146a3d7`，并已有未提交通信设计/Plan 文件；研究没有改这些文件或其状态。本地文档记载与运行证据分开。外部本地路径是读取现场，不是新的 app 开发位置，移交他机时应解析对应仓的同版本文件。

| 路径 | 本轮使用范围 |
|---|---|
| `apps.manifest` | 28 条 active 登记；不等于成熟度 |
| `.gitmodules` | 仓库/子模块来源 |
| `README.md` | 产品定位与现有入口；部分计数过时 |
| `docs/specs/apps/independent-repositories.md` | 来源、路径、职责与 Notes AutoDown 依赖 |
| `docs/reports/v0.6-app-import.json` | 产品导入来源/pin；不是运行验收 |
| `apps/027-file-manager/README.md` | PLAN-001..006 能力与待复审记载 |
| `apps/027-file-manager/SPEC.md` | 现存契约 |
| `apps/027-file-manager/docs/REQUIREMENTS.md` | 现有方向及范围外项 |
| `docs/design/strategy/v0.6-foundations-roadmap.md` | 已有主线与小闭环范围 |
| `docs/design/strategy/auto-app-communication-v0.6.md` | 领域调用与公共协议 |
| `docs/design/02-local-app-communication-f01.md` | F01 草案，尚未实施 |
| `docs/design/strategy/system-devtools-v0.6.md` | 诊断/观察边界 |
| `docs/design/strategy/app-submodule-workflow.md` | 日常修改与 gitlink 纪律 |
| `D:/autostack/jade-edit/README.md` | AutoJade 文档与知识库定位；只读文档 |
| `D:/autostack/auto-down/jade-garden/README.md` | 知识编辑器 Web/VM 定位；只读文档 |
| `D:/autostack/auto-down/autodown/packages/engine/ARCHITECTURE.md` | AutoDown parser/render/editor 分层；只读文档 |
| `D:/autostack/auto-edit/specs/auto-edit/README.md` | 代码/文本编辑接缝；只读文档 |

未检出的 Reader/Music 等 app 不能由缺 README 推导为无功能；全盘运行审计留给 P01。Explorer 文档的“已实施/测试绿”是已有记载，本轮没有重跑。manifest 与 README 的历史计数不一致，本轮未顺带清理。

## 纠正与未取得材料

- `cosmic-utils/cosmic-files`：404；后续使用 `pop-os/cosmic-files`。
- `clementine-player/strawberry`：404；后续使用 `strawberrymusicplayer/strawberry`。
- `vikunja/vikunja`：404；后续使用 `https://vikunja.io/`。
- `zadam/trilium`：未取得可用元数据；后续使用 `TriliumNext/Trilium`。
- `freeCodeCamp/2048`：404；后续使用 `gabrielecirulli/2048`。
- `sgt-puzzles/sgt-puzzles`：404，未采用。
- `GNOME/aisleriot/COPYING`：404，许可待逐文件核对。
- `fish-shell/fish-shell/README.md`：404；后续使用 `fish-shell/fish-shell/README.rst`。
- `https://www.freedesktop.org/wiki/Specifications/mpris-spec/`：403；未据此作新结论；后续使用 `Strawberry README 的 MPRIS2 声明`。

目录不复制完整第三方 README/源码/截图；保存事实摘要、来源及必要版本定位。专题里的综合方案是研究者建议 D，不能当来源产品已实现的承诺。


## PLAN-050 目录迁移注记

上表本地路径保存调研时原始位置；当前应用目录已改为正式产品名，例如 `apps/auto-explorer`。结构化目录的 `current_path` 标记现位置，完整映射见[产品目录命名](../../design/strategy/app-directory-names.md)。核查日期/内容证据没有因改名而重新实测。
