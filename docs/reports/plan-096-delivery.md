# PLAN-096 Windows 交付

AutoOS PLAN-096 r1 已通过正式独立复审，七个 app pin 及复审记录已快进至 AutoOS main `64082cb61f333c66a3f689ca92405689ea2bfb9a`。公开冻结组合为 `61f24aa3476745c502f498bfd8a43c9448aded0c`。实际检出后，注册仓健康检查 28/28，V-NEG/B-A01 5/5。设置当前运行约定已在产品远端 main `3ba9762e8543d2dec0aa0d8686abecdd1969b626` 读回，安装所用的设置 pin 为 `1afc7198`。

| 产品 | 实际固定提交 | 远端引用 |
|---|---|---|
| Todo | `6333ada05566` | `main` |
| Terminal | `a6a554bbc18b` | `main` |
| Notes | `938760ee7b44` | `codex/os-096-notes` |
| Reader EPUB | `1a43f34942fa` | `codex/os-096-reader-epub` |
| Solitaire | `55ee475ee96d` | `main` |
| Tetris 补充样本 | `7d6f83758dc4` | `main` |
| 设置 | `1afc7198ae9d` | `main` 的祖先及 `codex/os-096-config` |

安装候选 `1327-f` 使用锁定的 AutoLang、AutoUI、AutoMan、AutoWeb、AutoDown、AutoOS 源码。已交付 PLAN-1327 的 AutoLang 与 AutoUI 两个提交均可从相应生产者追溯。安装清单对 5,728 个文件逐项校验。包内含同源码终端 DLL、Ctrl-C helper 和候选盖章。安装清单 SHA-256 为 `d560ec7d1a8a56598b089f9d1d5dd4164cf27f279fe61347c7b8413627dfda35`。

- 桌面 AV/A2R 生命周期在前一候选 d 完成 14/14。f 在此基础上修复终端宿主生成并补齐两个终端二进制。
- f 的 Todo AV/A2R 实窗均能新增工作项，API 写入关联和完成状态，拒绝自环。关闭后 SQLite 读回 `done`。两轨为 114.220 / 120.995 秒。
- f 的 Notes AV/A2R 上传 Unicode 文本和 PNG，下载哈希一致，支持 Range 206，拒绝无效笔记。两轨为 158.825 / 150.331 秒。
- f 的设置 AV/A2R split 均显示 12 个模块，验证 7 个实际 PTY 路由和已释放句柄拒绝。两轨为 14.734 / 15.749 秒。终端原产品测试使用同源码 DLL 通过 3/3。
- 升级事务和回滚原套件 12/12。设置原套件 42/42。两项新增断言分别单测 0.312 和 0.072 秒。

Notes 和 Reader 保留公开固定发布引用供组合取用。Reader 本次范围为 EPUB。设置受检 PTY 以默认终端配置启动，命名配置继续由其原生配置模块处理。交付后的全量业务与画廊分别由 PLAN-1324 和 PLAN-180 验收。

[归档计划](../plans/archive/096-os-apps-source-cleanup-and-config-backend.md) · [正式复审](../reviews/plan-096-review.md) · [安装和收据](D:/autostack/plan-artifacts/plan-096/096-windows-release-handoff.md)
