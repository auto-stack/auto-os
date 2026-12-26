# AutoTools 演进路线图

- **仓库**：`auto-tools`（独立产品仓；本地优先建立，待远端创建后接入 `auto-os/apps/auto-tools`）
- **主设计**：[01-auto-tools-product-design.md](../design/16-auto-tools-product-design.md)

| 里程碑 | 主题与交付范围 | 退出判据 | 状态 |
|---|---|---|---|
| **M1** | **立项与纯 `.at` 全能 MVP（PLAN-001）**<br>• 12 币种汇率换算（内置参考汇率 + 自定义覆写持久化 + 6 币种看板）<br>• 8 类 48 种物理/工程/数据单位换算（含 SI/IEC 数据容量与温度仿射公式）<br>• 6 大开发者工具（Base64 / URL / JSON 美化压缩 / Unix 时间戳双向 / HEX-RGB-HSL 颜色 / 文本统计与命名转换）<br>• 日期差值/加减推算 + 等额本息房贷速算<br>• 商用旗舰 UI（4 模块分段导航、中英双语、Dark/Light 主题持久化、点击复制 + Toast） | • `test_tools_core.py` 41/41 Oracle 全绿<br>• `test_tools_release_and_ui.py` 全绿（`autoui-style` 零债务、`gen-vue` 0.35s 与 ACE 真窗 4 模块交互） | **已完成（2026-12-26）** |
| **M2** | **在线实时汇率后端代理（`src/back/api.at` · [PLAN-002](../../../auto-tools/docs/plans/002-m2-live-fx-proxy-and-cache.md)）**<br>• 按 `auto-weather` thin `#[api]` 范式代理 Frankfurter / ECB 免费汇率接口（`back_port: 17859`，支持 `AUTO_TOOLS_FX_URL` 与 `AUTO_TOOLS_OFFLINE=1`）<br>• 三层优先级（自定义覆写 > 实时/缓存 > 离线参考）、`storage` 持久化、一键刷新 `↻` 与离线平滑降级 Toast | • 本地 Mock HTTP 实时同步 + 离线降级双态集成测试全绿 | **已完成（2026-12-26）** |
| **M3** | **开发者工具箱进阶扩展（`dev_adv_util.at` · [PLAN-003](../../../auto-tools/docs/plans/003-m3-pro-dev-tools.md)）**<br>• 32-bit 安全纯 Auto SHA-256（NIST 向量）、CRC32（IEEE 802.3）、RFC 4122 UUID v4、JWT Header/Payload 解码、中英双语 Cron 解析、Text 行级 Diff | • 56/56 核心 Oracle + ACE 真窗全模块交互 + `autoui-style` 零债务 + `gen-vue` 全绿 | **已完成（2026-12-26）** |
| **M4** | **端口对齐、v1.0.0 定版与 AutoOS 桌面注册（[PLAN-004](../../../auto-tools/docs/plans/004-m4-autoos-integration.md)）**<br>• 避让 `auto-lookup` 端口改配 `17858/17859`、补齐主题合同与 v1.0.0 交付报告<br>• 在 `auto-os` `main` 登记 Design 16、路线图与 `apps.manifest` 兄弟仓条目；预配 `origin = git@github.com:auto-stack/auto-tools.git` | • 全量 6/6 测试全绿；`auto-os` `main` 登记完成并推送；待 GitHub 建仓后单条 `git push -u origin main` 即可上云并切换子模块 pin | **已完成本地集成（待远端建仓推送）** |
