# AutoCalc 演进与交付路线图

> **日期**：2026-12-26 · **状态**：**v2.1 商用旗舰版（M0–M6）已在独立仓 `auto-calc` `main` (`98f1233`) 与 `auto-lang` `master` (`20cc15202b`) 全部交付并推送**（37/37 PASS），`auto-os/apps/auto-calc` 子模块 pin 已同步至 `98f1233`。  
> **主设计**：[Design 15 · AutoCalc 跨平台日常计算器产品与架构设计](../design/15-auto-calc-product-design.md) · **语言基座**：[Design 84 · BigDecimal](../../../auto-lang/docs/design/84-decimal-bigdecimal-type.md) · **交付报告**：[v2.1-delivery-report.md](../../../auto-calc/docs/reports/v2.1-delivery-report.md)（v2.0：[v2.0-delivery-report.md](../../../auto-calc/docs/reports/v2.0-delivery-report.md)）  
> **实施仓库约定**：产品代码与产品 Plan 归 `<autostack>/auto-calc` 独立 clone；上游框架前置归 `auto-ui` / `auto-lang`；AutoOS 仅承接路线统筹、桌面集成验证与 `apps/auto-calc` gitlink pin 推进（见 [app-submodule-workflow.md](../design/strategy/app-submodule-workflow.md)）。

---

## 1. 阶段总览与依赖拓扑

```mermaid
flowchart TD
    BASE["基线: auto-calc 6858886 (PLAN-053/064)"] --> M1["M1: f64 核心引擎重造与 Standard / Scientific 闭环"]
    M1 --> M2["M2: 日常效率闭环 (历史/记忆/全键盘/清洗粘贴/持久化)"]
    M1 --> M3["M3: 一流程序员模式 (64-bit/补码/Bit Grid/解码)"]

    UP1["上游前置 UP-1/UP-2/UP-5 (auto-ui/lang): 键盘/粘贴/存储"] -.-> M2
    UP4["上游前置 UP-4/UP-6 (auto-ui/os): ACE Vue 多单元 & 置顶窗"] -.-> M4

    M2 --> M4["M4: 跨平台极简发布、置顶迷你模式与 AutoOS 组合收口"]
    M3 --> M4

    M4 -. "全部完成后再立项 (D-01/D-04)" .-> TOOLS["候选: auto-tools (在线汇率/单位换算/开发工具箱)"]
    M4 -. "未来演进 (D-02)" .-> DEC["候选: 纯 .at 高精度 Decimal 引擎升格"]
    M4 -. "待 AutoDown 完善 (D-03)" .-> MATH["候选: AutoDown 公式嵌入 / auto-math Capability"]
```

**执行与并行说明**：
- 遵循 **D-04**：先完整交付 `auto-calc` 自身全部升级里程碑（`M1 → M2 → M3 → M4`），再另行启动 `auto-tools`。
- 逻辑依赖上 `M2` 与 `M3` 在 `M1` 之后彼此独立，但依据 `auto-os/AGENTS.md §2.1`，同一产品独立 clone 遵守**单写入者顺序交付**；仅上游框架前置（`UP-1..UP-6`）可与 `auto-calc` 自身开发跨仓并行。

---

## 2. 阶段里程碑与退出条件

| 阶段 | 主题与交付范围 | 责任仓与前置 | 退出 / 完成条件（可观察判据） | 状态 |
|---|---|---|---|---|
| **M0** | **设计定案与决策冻结**（确认 D-01～D-04：三模式纯净边界、`f64` 路线、不做草稿纸、`auto-tools` 后置登记） | `auto-os` | D-01～D-04 已冻结并写入 Design 15 与本路线图 | **已完成（2026-12-25）** |
| **M1** | **核心引擎重造与 Standard / Scientific 闭环**（[PLAN-001](../../../auto-calc/docs/plans/archived/001-core-engine-and-scientific-mode.md)）<br>• 拆出 `math_util.at`、`format_util.at`、`expr_util.at`（清理重复代码与僵尸分支）<br>• 递归下降求值器 + 完整科学函数、`DEG/RAD/GRAD`、`2nd/HYP`、`π/e/ans`、右结合 `^`、隐式乘法、括号自动补齐<br>• 日常状态机：`just_evaluated` 智能续算 + 重复 `=`、灰色实时结果预览、直觉百分比、`+/-`/`CE`/`⌫`、分域错误非破坏退格、千分位分组、`NORM/FIX/SCI/ENG` | `auto-calc`（`5df0eb1`） | • `test_m1_core.py` 95/95 Oracle 全绿<br>• `acceptance.atd` T8 显式升级为 `sqrt(9)=3`（SD-01）+ T11–T14 通过<br>• `autoui-style` `zombie_dark_ifs=0`、`dead_recipes=0` | **已完成（`5df0eb1`）** |
| **M2** | **日常效率闭环：历史、记忆、全键盘与清洗粘贴**（[PLAN-002](../../../auto-calc/docs/plans/archived/002-history-memory-keyboard-and-persistence.md)）<br>• `hist_util.at` 50 条历史抽屉（单击回填结果/表达式、分页、清空）<br>• 内存寄存器（`MC/MR/M+/M-/MS` + `M:` 徽标）<br>• 全键盘快捷键 + 原生 `input` 清洗粘贴条（`1,200 × 3 ÷ 2 − 1`）<br>• `storage.get/set` 跨进程重启持久化（`$XDG_STATE_HOME/autoos/calculator/storage.json`） | `auto-calc`（`620d82d`；UP-2 窗口级无焦点 `paste_text` 仍记上游） | • `test_m2_core.py` + `ace_acceptance.py` T15–T18（含真实跨进程重启落盘回读）全绿 | **已完成（`620d82d`）** |
| **M3** | **一流程序员模式（64-bit + Bit Grid + 速览解码）**（[PLAN-003](../../../auto-calc/docs/plans/archived/003-programmer-64bit-and-bit-grid.md)）<br>• `prog_util.at` 4-limb 16-bit 64 位纯整数核（保留 `pacc_lo` 兼容 T9）<br>• `QWORD/DWORD/WORD/BYTE` × `Signed/Unsigned` 补码切换<br>• 交互式 Bit Grid 位翻转点阵 + `BSWAP/ROL/ROR/ASR/NAND/NOR/POPCNT/NEG`<br>• 四基分组可读显示 + `0x` 复制前缀 + ASCII/IPv4/容量速览 + 混合进制位表达式求值器 + 修复重复 `÷` 键 | `auto-calc`（`8e0e0c9`） | • `test_m3_prog64.py` 64 位边界/补码/移位/解码/表达式全绿<br>• `ace_acceptance.py` T19–T21 + T9 全绿 | **已完成（`8e0e0c9`）** |
| **M4** | **紧凑迷你模式、样式卫生清零、跨平台核验与基线收口**（[PLAN-004](../../../auto-calc/docs/plans/archived/004-compact-mode-polish-and-cross-platform-baseline.md)）<br>• Compact Mini Mode（`w-72` + `Ctrl+M` + 跨重启持久化）<br>• 样式卫生清零（`zombie=0 / dead=0 / repeated_inline=0`）<br>• 零 daemon/零网络/152.7 KiB 源码体量、`gen-vue`（0.535s）、ACE 净冷启动 ~85ms 基线实测与交付报告 | `auto-calc`（`1ca2b19`）；OS 置顶 `UP-6`、严格 `ACE Vue` `UP-4` 及 `apps/auto-calc` gitlink 推送待后续窗口 | • 全量 34/34 测试（80.40s）全绿；`docs/reports/v1.0-delivery-report.md` 已产出<br>• **剩余装配项**：推送 `auto-calc` `main` 至远端后按子模块流程推进 `auto-os/apps/auto-calc` pin | **已完成（`1ca2b19`）** |
| **M5** | **v2.0 语言级任意精度 `BigDecimal` 与极致打磨**（`auto-lang` [PLAN-1466](../../../auto-lang/docs/plans/archive/1466-language-level-bigdecimal-type.md) + `auto-calc` [PLAN-005](../../../auto-calc/docs/plans/archived/005-v2-bigdecimal-and-ultimate-polish.md)）<br>• `auto-lang` 落地语言级 `Decimal`（`m` 后缀字面量、扩展 `%`/`== != < <= > >=`/一元 `-`、6 舍入模式 + 粘滞位、60 位 $\pi$ 等超越函数，Core/AV/A2R/A2PY 实跑同值）<br>• `auto-calc` 升级任意精度 `dec_util.at`（`16D/34D/50D`、`100!`、`2^100`、`1e1000`）、`S⇔D` 分数、`nCr/nPr/gcd/lcm` 与 SI 2019 物理常数、句中光标编辑、历史备注/批量导出、Programmer 双向 IEEE-754 Float32 与 LE/BE 字节数组、位运算快捷键与中英双语界面 | `auto-lang`（`20cc15202b`）+ `auto-calc`（`67d6ddf`） | • `auto-lang` Core/AV/A2R/A2PY 全绿；`auto-calc` 6 套件 **36/36 PASS**；7 个纯 `.at` 模块共 223.2 KiB，`autoui-style` 零债务，`gen-vue` 1.12s | **已完成（`67d6ddf`）** |
| **M6** | **v2.1 商用旗舰级 UI/UX 全面打磨**（[PLAN-006](../../../auto-calc/docs/plans/archived/006-v2.1-commercial-ui-ux-polish.md)）<br>• Segmented Pill 分段模式切换 + 精简顶栏 + `⚙` 设置抽屉（语言/深浅主题持久化/精度/计数法/字节序/`0x` 前缀）+ `?` 快捷键速查表<br>• 出版级数学排版（`× ÷ − √( π φ`）+ 超 24 位结果一键 5 行全景换行展开（`Full (N chars)`）<br>• 点击主屏即复制 + 即时 Toast 胶囊反馈（受检 `storage` + 状态双端零报错）+ 浅色主题柔和色阶<br>• 历史关键词搜索过滤 + 选行 `✎` 备注 + 单条精准 `×` 删除；Programmer 升级 **IEEE-754 Float64 (`binary64`) 双向编解码** | `auto-calc`（`98f1233`） | • `auto-calc` 6 套件 **37/37 PASS**；7 个纯 `.at` 模块 249.1 KiB，`autoui-style` `zombie=0/dead=0/repeated_inline=0`，`gen-vue` 1.59s | **已完成（`98f1233`）** |

---

## 3. 远期候选路线（仅记录，不排期、不占 Plan 编号）

| 候选条目 | 定位与内容 | 触发条件 | 对应决策 |
|---|---|---|---|
| **`auto-tools`（独立产品）** | 统一承接在线实时货币汇率、物理/工程/数据单位换算、房贷/金融/日期计算，以及开发者常用工具（JSON/Base64/URL/JWT/Hash/UUID/Regex/时间戳/色值/Diff/Cron） | `auto-calc` M1–M4 全部完成收口后再独立设计与立项 | D-01、D-04 |
| **`auto-calc` 高精度 `Decimal` 引擎升格** | 以纯 `.at` 高精度十进制（如 Decimal128）替换 `f64` 底层算术，彻底消除二进制浮点舍入误差 | v1.0 稳定运行后按精度需求择机立项 | D-02 |
| **公式草稿纸 / `auto-math` Capability** | 待 **AutoDown 数学公式编辑器** 完善后评估嵌入交互式公式计算，或在 [ACS 能力体系](../design/11-autoos-capability-system.md) 下建设独立的 **`auto-math` Capability** | AutoDown 数学公式编辑器成熟后评估 | D-03 |

---

## 4. 向 `/auto-plan:new` 的交接清单（首个实施切片：M1）

当前 M0 已完成，可直接以 **M1（`f64` 核心引擎重造与 Standard / Scientific 闭环）** 作为首个正式 Plan，在 `<autostack>/auto-calc` 独立 clone 内按产品仓取号机制立项：

1. **输入依据**：[Design 15 §2 / §4 / §5.1–§5.3 / §6 / §8](../design/15-auto-calc-product-design.md) 与本路线 **M1**。
2. **明确范围**：纯 `.at` 内核拆模块（`core/expr.at`、`core/math_fn.at`、`core/format.at`、`state/model.at`）+ `f64` 递归下降求值器 + 完整科学函数/角度/计数法 + 标准/科学日常状态机（实时预览、续算、直觉百分比、`+/-`、`CE`、分域错误）+ `autoui-style` 代码重构 + 显式升级 T8 与新增核心单测。
3. **明确不包含**：历史/记忆持久化与 `Ctrl+V` 清洗粘贴（归 M2，等 UP-1/2/5）、64-bit 程序员重写（归 M3）、跨平台发布包与置顶迷你模式（归 M4）、`auto-tools`、高精度 `Decimal`、草稿纸，以及修改 `auto-os/apps/auto-calc` 子模块 pin（待产品验收推送后再推进）。
4. **可并行推进的上游前置**：可在 `auto-ui` 侧提前排期 **UP-1（键盘 `bind` 增强）**、**UP-2（`dom.paste_text` 暴露）** 与 **UP-5（`storage` 跨重启落盘）**，为 M2 清障；如 M2 尚未等到上游就绪，也可以在 M1 完成后先做 **M3（64-bit 程序员模式）**，不空等。
