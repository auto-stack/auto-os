# PLAN-096 正式独立复审

- 计划 r1，复审范围 `final`，结论 **pass**。独立复审代理没有修改实现、提交或发布。
- 复审提交 `c4a11ae63177b10701809df5cd328504bfd504b4`，计划 blob `17d9bfa4a1809f896e2a8b88ec4e74a5429a7553`。在当前 AutoOS main 上重放为 `5140b53c4f3376b8e68c4667a51c6611b24231f3`。五个提交的 `git range-diff` 均等价，七个 gitlink 和计划内容一致。
- 冻结组合 `61f24aa3476745c502f498bfd8a43c9448aded0c`，安装候选 `1327-f`，安装清单 SHA-256 `d560ec7d1a8a56598b089f9d1d5dd4164cf27f279fe61347c7b8413627dfda35`。候选盖章 SHA-256 `7e7f66dc3f17743b3c332d0a3f127ed061df76a80ced7b8849afb88924a90b5b`。

| 验收项 | 证据 | 结论 |
|---|---|---|
| AC-01 | 发布产品版本和精确 gitlink 已回读。安装 d 的 AV/A2R 桌面生命周期 14/14。f 复验 Notes 上传下载与 Todo 真窗口新增、API 写入和 SQLite 读回。 | 通过 |
| AC-02 | 54 条受检路由，47 条原生及 7 条会话终端。f 的 AV/A2R split 显示同一组 12 个模块并完成真实 PTY 操作。非法主题保留旧值，缺库有明确装载错误。 | 通过 |
| AC-03 | 28 个注册子模块健康，V-NEG/B-A01 5/5，安装清单 5,728 文件校验通过。冻结记录包含实际 Term DLL 及 Ctrl-C helper 的哈希。 | 通过 |
| AC-04 | 两个下游计划已登记同一来源和抽验。AutoUI `4769b6f0550`，AutoLang `54ec3e0e458`。交接文件 SHA-256 `3514636acc2e6a07719629794179f958d52314cdc6b5b75b688bc1dd93ebafb3`。 | 通过 |

独立复审确认唯一当前合同文档增量 `auto-os-config@3ba9762e8543d2dec0aa0d8686abecdd1969b626:README.md` 与验收快照同源，应用 pin 保持 `1afc7198`。设置原 42/42 用例 0.17 秒，新增字段值断言单独用时 0.0716301 秒。安装原 12/12 用例 0.344 秒，带终端二进制断言的命名用例单独用时 0.3122789 秒，含解释器启动。

继续保留公开可达的产品 pin、Windows 候选和验收收据供两个下游计划使用。PLAN-1324 和 PLAN-180 分别执行全量 Windows 业务及画廊。

[冻结交接](D:/autostack/plan-artifacts/plan-096/096-windows-release-handoff.md)
