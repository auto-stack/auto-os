# PLAN-101 r4 · Spark Linux 产品清单复审

2026-12-19 · review_scope: final · outcome: pass

Codex / os101 在提交后冻结写入，独立使用 Git、jq 1.7、awk 与 cmp 复核。复审在实施会话中单独进行，没有另派审查人。主检出计划见 `6146060`，批准合同为 `5b82222d965a369ebbf27f53a517cd2f1ded22dc:docs/plans/101-m35-linux-product-inventory.md`，SHA-256 `780483e3c4a06ed2b023b3f382066761eac2762c16e5c02efd9ca0e998246e9e`。同一基面，专树 `~/.codex/worktrees/os-101/auto-os`、分支 `plan-101-dev`，reviewed_commit: `ed42e3a43691dea1ab37987e4c907473eb121a06`。

## 合同与实证

| 标准 | 复核结果 |
|---|---|
| AC-01 | 对 C01 原登记 `84604e5f` 和当前 `5b82222d` 分别读 `git show <rev>:apps.manifest`，用 jq 导出 id、repo、kind、launch，按 UTF-8 排序，与 inventory 的 entries 全等。另取 `git ls-tree 5b82222:apps` 的 25 个 160000 项，路径和完整 SHA 逐个一致。仅四个实际项目有同源 pac 和入口。未初始化和 sibling 缺口仍在原分母内。 |
| AC-02 | 用 awk 从两个 Jade id 得到 AutoJade 唯一双入口关系，29 个 id、28 个产品。C01 W3/W4 表 C03～07 的 id 和路径与首发五行完全相同。C08 Garden 重列只计一次。独立查开发仓清单，AutoEdit、AutoShell 两项保留候选，退役 Kanban、Counter、旧 Notes、COSMIC 均未计入登记。对原始来源、子模块和业务代码的差异为空。 |
| AC-03 | 工具核登记、输入 SHA、父树、来源、旧版记录并按稳定键输出。核生成报告与正式副本相同。复读 test_rebuild_relocate_and_diff 的换根、单 pin、共用宿主变异断言，test_frozen_sources_and_same_count_substitutions 覆盖增删及同数替换。diff 消费两份已验证结果，不替代 verify。 |
| AC-04 | 按 host、isa、protocol 聚合出六个独立集合，每个 29 项。四平台与 Weston、ARM 来宾分开，检查器从实际输入重建，不能手改结论。单独重跑 test_evidence_forgery_and_missing_fields，删证据、跨平台填充、H3 冒签、缺重验条件等 10 种改动均拒绝，恢复原件后接受，报告损坏同样拒绝。旧 Windows 首帧和 UI-276 Notes 的历史动作未外推。 |
| AC-05 | [正式清单](../reports/m35-linux-product-inventory.md) 按五批保留每个入口、责任仓、依赖和验收动作。核 Notes、Term、配置、Reader、Syslog、Jade 双入口的抽样，缺源码优先补齐。§9 的 OS101-win-r01、OS101-cli-r01、OS101-gui-r01 分别交 UI-278 和 OS-102。未登录外机，未测应用业务。 |
| AC-06 | 原始登记四字段、五款首发路径和 gitlink 配对排序后的 SHA-256 前缀分别为 `673c152f2cbd`、`0d6eb1e3accc`、`47e7742513f9`。独立重算 0.032s exit 0。扫描遗漏、延期、替代验收和调试代码，没有发现本案未处理的合同缺口。原有组合缺失、健康脚本和历史校验问题交 [OS101-SOURCES](../plans/DEBTS.md)，禁止将清单签收扩大为环境健康。 |

## 验证范围和交接

- Python 3.12.3，纯标准库，不触发产品构建。复用 `d236d4c` 的 9/9 全部专项，无忽略，发现 0.012408s、执行 2.949019s、整命令 2.987s，逐例计时见 §9，最大 1.143645s。之后仅增文档。复审单独运行 `python3 -B -Werror -m unittest discover -s scripts/tests -p test_m35_linux_inventory.py -k evidence_forgery --durations 0`，1/1 通过、8 个未选、0 跳过，含准备清理 1.089s、整命令 1.145s，未单独计发现。未新增构建或压力门。冻结前后工作区干净，`git diff --check` 通过。
- 核 SD-01 [清单规则](../specs/release/m35-linux-product-inventory.md) SHA-256 `d661b1f6a4012f19413e662728d578b0ebd7ae282eb5078dddc3108dd7ade036`，正式报告 `115f57338769b4bf372800203435718b240c988c7391f6578eee59fede424eaa`。原登记、C01 和历史来源不变，单独新增此规范。冻结 SHA 与来源信息见报告。UI 登记表按 `e5df9779` 对照，Garden 用 AutoDown `48cd962f`，X4 用 UI-276 归档 `89b8491e`。无 legacy JSON 修改。
- AC-07 交 merge 复核重建、主线身份、归档引用及 Linux 守卫。S5b 业务和 W3 平台签收尚未执行，OS-100 桌面发行采用仍须独立 H4。
