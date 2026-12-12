# AutoOS PLAN-062 · Windows 范围复审

2026-12-13，r3，review_scope: final，结论 pass。Codex 在本会话独立复查冻结提交与历史收据，无另行指定的外部复核人。只签收用户确认的 Windows 范围。旧 Linux 条款按用户决定移出 M2，M3 重新立项，未计入通过。

## 复审对象

| 工作树 | 分支及基面 | reviewed_commit |
|---|---|---|
| D:/autostack/.wt/os-062/auto-os | codex/plan-062-dev，e201e5a4 | 7096c68f30647c6971859b92141fc10ea400bcda |
| 同组 auto-man | codex/os-062-cli-dep-closure，5ea9783a | 16ca3a0e3a8e8c2af6bbf6b15be5c67446d60ff6 |
| 同组 auto-notes | codex/os-062-notes-gate 的已验祖先，938760e | 78d2b4a77a9a604708bd6cd4eeda03ebf69538b2 |

## 证据与判定

- AC-01，V-01。核对 auto-man-runtime 的 pac.rs 和 generation_request_adapter.rs。按项目求值后的本地声明投影名称和可选路径，生成请求不再读取已经被原生目标筛选改写的列表。回归用例实际断言原生目标为空、components 及 ../components 仍在。核原通过日志和相同测试二进制，补跑剩余适用项，1+18 通过。原 VM 解析忽略项具名保留。SD-01 与实现相符。
- AC-01，V-02。主线 AutoOS 已指向 78d2b4a。复核 Notes 事务覆盖序号分配和读取，写锁冲突不再重复使用前次请求，原写失败保稿与重开验收可按 1324 的原输入复用。核对 Windows 73 项协议测试、Notes 3 项产品与 Vue 13 项历史证据，使用范围见计划 §6。只采用已受测版本。Counter 脚本为不注册的收据读取工具。未在 Windows 启动 Linux/WSL 用例。
- AC-02，V-03。r2 草案原文已保存，旧实施记录 2e22ffe 与备份 Git 对象可追。未将 Linux 专用草稿、挂起的打包补丁和中断构建向 Windows 发行推广。逐文件核验备份及只摘链接的范围，保留用户状态、固定源和其他会话的改动。
- AC-03。复查三个差量的 diff --check 均通过。AutoMan 测试输出的 proc-macro-error2 旧版未来兼容提醒与本次改动无关。无新增调试出口。历史 14 项问题按 Windows 复验及 M3 适用性分列。本次不接受原生 Linux 左栏、首次空库错误及端点清理为已解决。
- AC-04 交合并核对。主线 03c6b41 保存 r2，预合并仅该计划正文冲突。采用已审 r3，保留其他计划、产品与既有子模块工作目录。后续只删除已归属且通过守卫的工作树，未合入的实验输入保留备份。
