# AutoTools · 跨平台日常换算与开发者工具箱产品设计

- **日期**：2026-12-26
- **状态**：Design v1.0（遵循 AutoCalc 决策 D-01 / D-04 独立立项）
- **定位**：承接从 `auto-calc` 剥离出的所有**在线/离线换算与实用工具**，以纯 AutoLang / AutoUI（`.at`）构建极致轻量、即开即用的跨平台日常效率工具箱。

---

## 1. 产品定位与边界

| 归属 | 定位 | 职责范围 |
|---|---|---|
| **`auto-calc`**（已交付 v2.1） | 纯离线计算器 | Standard / Scientific / 64-bit Programmer，零 daemon、零网络/TLS |
| **`auto-tools`**（本产品） | 日常换算 + 开发者工具箱 | 在线/离线货币汇率换算、物理/工程/数据单位换算、开发者编解码与格式化、日期与金融速算 |

### 核心设计原则
1. **离线可用、在线增强**：所有单位、开发工具、日期/房贷计算 100% 本地毫秒级执行；货币汇率内置参考基线与自定义汇率覆盖（M1 立即可用），M2 通过可选 `src/back/api.at` 本地代理拉取 Frankfurter / ECB 免费免 Key 实时汇率并落 `storage` 离线缓存。
2. **极简信息架构**：沿用 `auto-calc` v2.1 经验证的商用旗舰级交互范式——分段式胶囊导航（`Currency / Units / Dev / Date & Loan`）、`⚙` 设置抽屉（中英双语 + Dark/Light 主题持久化）、点击结果即复制 + 即时 Toast 微反馈。
3. **跨端同构与零样式债**：严格遵循 `autoui-style` 规范（`zombie=0 / dead=0 / repeated_inline=0 / themes=1/1`），ACE 桌面 checked-lane 与 Vue 3 代码生成双端通过。

---

## 2. 四大核心模块规划

### 2.1 💱 汇率换算（Currency Converter）
- **覆盖币种**：12 种主流国际货币（`USD / CNY / EUR / JPY / GBP / HKD / TWD / KRW / SGD / AUD / CAD / CHF`）。
- **高频交互**：
  - 快捷金额预设（`1 / 100 / 1000`）与一键双向互换（`⇄`）。
  - **多币种对比看板**：一次输入同步查看 6 大主流币种换算结果。
  - **汇率来源与覆盖**：支持内置参考汇率、自定义汇率覆写（`storage` 持久化）、以及 M2 在线实时刷新（`GET /api/tools/fx` → Frankfurter/ECB API，含更新时间戳与离线缓存回退）。

### 2.2 📏 物理与数据单位换算（Unit Converter）
- **8 大类别（48 种常用单位）**：
  1. **长度 Length**：`mm, cm, m, km, in, ft, yd, mi, nmi`
  2. **重量 Weight**：`mg, g, kg, t, oz, lb`
  3. **温度 Temperature**：`°C, °F, K`（精确仿射公式）
  4. **面积 Area**：`mm², cm², m², km², ha, ft², ac`
  5. **体积 Volume**：`mL, L, m³, fl oz, cup, gal`
  6. **速度 Speed**：`m/s, km/h, mph, kn`
  7. **数据容量 Data**：`B, KB, MB, GB, TB`（SI 1000）与 `KiB, MiB, GiB, TiB`（IEC 1024）同屏互转
  8. **时间 Time**：`ms, s, min, h, d, wk`
- **交互**：一键分类切换、快捷互换（`⇄`）、点击结果直接复制。

### 2.3 🛠 开发者工具箱（Dev Tools）
- **M1 核心 6 项（纯 `.at` 离线零依赖）**：
  1. **Base64 编解码**：标准 RFC 4648 Base64 编码与解码。
  2. **URL 编解码**：RFC 3986 Percent-Encoding 编码与解码。
  3. **JSON 格式化 / 压缩**：自动 2 空格缩进美化与一键 Minify。
  4. **Unix 时间戳 ⇔ ISO-8601 UTC**：精确 Howard Hinnant 历法算法，自动识别秒（10 位）与毫秒（13 位），支持双向解析。
  5. **颜色互转（HEX ⇔ RGB ⇔ HSL）**：输入 `#RRGGBB` / `#RGB` / `r,g,b` 实时输出规范 HEX、RGB 与 HSL。
  6. **文本统计与命名转换**：字符/词/行数统计 + `UPPER / lower / snake_case / camelCase` 转换。
- **M3 进阶扩展**：Hash（SHA-256 / MD5 / CRC32）、UUID v4 生成、JWT Payload 解码、Regex 测试、Cron 表达式解析。

### 2.4 📅 日期与金融速算（Date & Loan）
- **日期间隔与推算**：计算两个 `YYYY-MM-DD` 日期之间的精确天数、周数与星期几；或从起始日期 `± N 天` 推算目标日期。
- **房贷/等额本息速算**：输入贷款金额、年利率（%）与贷款年限，实时计算**每月月供、总利息、还款总额**。

---

## 3. 模块架构与端口规划

- 前端端口：`front_port: 17858`；M2 在线汇率代理端口：`back_port: 17859`（已避让 `auto-lookup` 的 `17856/17857`，按 `auto-weather` thin `#[api]` 范式实现）。
- 模块拆分（ACE 兄弟单元发现）：

```text
auto-tools/
├── pac.at
├── src/front/
│   ├── num_util.at       # 数值解析、格式化与精确幂/舍入辅助
│   ├── conv_util.at      # 12 币种汇率换算（含自定义覆写）+ 8 类 48 单位换算内核
│   ├── dev_util.at       # Base64 / URL / JSON / Timestamp / Color / Case 纯 Auto 引擎
│   ├── fin_date_util.at  # 日期差值/推算（Civil Calendar）与等额本息房贷引擎
│   └── app.at            # 商用旗舰级 AutoUI 壳（4 模块分段切换/设置抽屉/双语/主题/Toast）
└── tests/
    ├── test_tools_core.py            # 四大核心引擎全量单测 Oracle
    └── test_tools_release_and_ui.py  # 样式卫生/Vue 代码生成/体量门控 + ACE 真窗端到端测试
```
