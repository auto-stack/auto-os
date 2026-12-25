# AutoUI 显示文字选择与复制检查

2026-12-25 · [AutoLens 设计](../design/14-autolens.md#selection) · [ACS-20～22](../roadmaps/autoos-capability-system.md#acs-lens) · [缺陷与关闭条件](../plans/DEBTS.md#acs-text-selection)

**先修旧选区和非原点命中，再扩大默认可选范围。** 原生组件在更新内容后可能复制一段从未选过的新文字，甚至触发 panic。只给业务代码批量添加 `selectable: true` 仍会遗漏组件包、富文本、控件标题和 Web 全选范围。

## 1. 范围与证据

基线为 AutoOS `6954e49`、AutoUI `6cc5cf6e6`、AutoLang `89480dead6`。按 [manifest](../../apps.manifest) 的 30 个 active 入口核对。25 个组合子模块取 [pins](../../apps.pins.json) 对应提交，Syslog 取 AutoOS 同版本，另四个入口分别取 Musk `2cbbb7f46`、AutoDown `c4c9e89ca`、AutoJade `e4fd31bf1`、AutoLookup `536787cb1`。AutoScape 原生浏览器另对照独立仓 `8020c14`。

| 统计范围 | .at 文件 | text 候选行 | label 候选行 | 显式 selectable: true 行 | 禁选样式行 |
|---|---:|---:|---:|---:|---:|
| 29 个 ACE 入口 | 331 | 2,481 | 16 | 0 | 73 |
| Shell | 5 | 29 | 0 | 0 | 0 |
| AutoUI packages | 119 | 388 | 0 | 0 | 0 |
| AutoScape 组合源码中的 .at，实际入口为 native | 3 | 59 | 0 | 0 | 0 |

统计方法为对每个入口的 `repo` 子目录执行 `git ls-tree -r <提交> -- <目录>`，读取该提交的 .at 文件。排除路径段 `tests/test/vendor/node_modules/examples/verify-host/target/dist/testdata`。逐行匹配 `^\s*(text|label)\b(?!\s*[:=])[^{}]*\{`、`\bselectable\s*:\s*true\b` 和 `\bselect-none\b|user-select:\s*none`。这是源码量级，包含样式字符串和嵌套声明，未展开运行时循环，漏计同行内嵌或跨行节点。**不能将 2,497 行当作已复现失败的控件数。**

例如[设置字段](../../apps/auto-os-config/auto/src/front/config_editor.at#L196)以 Label 包 Text，[表单组件](../../../auto-ui/packages/form-field/form_field_layout.at#L41)直接用 Text，[Explorer 根容器](../../apps/auto-explorer/src/front/app.at#L1338)有 `select-none`。[Monitor 的显式 false](../../apps/auto-monitor/src/front/app.at#L225)属于图表选择，不能一并改写。

## 2. 定向运行结果

### Windows 原生 Iced

直接用 Rust 1.98.0 编译 AutoUI 的 [selection.rs](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/selection.rs) 与 [selectable_text.rs](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/selectable_text.rs)，链接本机已有 Iced/iced_test，隔离无关的主题取色。原有 24 项测试通过。另加两项诊断探针打印状态并捕获 panic。探针执行完毕仅代表拿到观测值。

**偏移探针。** 用 `iced_test::simulator` 将 `SelectableText::new("hello world hello").size(16).width(160).height(24)` 放进左、上内边距分别为 x、y 的容器。光标放在 (x+10, y+10)，左键按下，移动到 (x+68, y+10)，释放，依次发送 Ctrl+C 和 Ctrl+A。

| 左、上偏移 | 按下 / 移动 / 释放 | Ctrl+C | Ctrl+A |
|---|---|---|---|
| (0, 0) | 全部 Captured | Captured | Ignored |
| (100, 80) | 全部 Ignored | Ignored | Ignored |
| (0, 80) | 全部 Ignored | Ignored | Ignored |
| (100, 0) | 全部 Ignored | Ignored | Ignored |

[update](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/selectable_text.rs#L348) 先扣控件原点，[handle_mouse](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/selectable_text.rs#L131) 又用布局坐标的 bounds 判断局部点，再扣含原点的段落锚点。比如 (110,90) 变为 (10,10)，落在原矩形之外。移动也重复扣偏移。可以对照 [Rich 命中](../../../auto-ui/crates/patches/iced_widget/src/text/rich.rs#L435)。现有[手势夹具](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/selectable_text.rs#L700)以原点为基准。

**换文探针。** 用无窗口的 `iced_runtime::UserInterface::build` 创建 300×100 表面，放入上述尺寸的 `hello`，从 (0.1,10) 拖到 (100,10)，用内存剪贴板确认首次 Ctrl+C 写入 `hello`。用 `ui.into_cache()` 在同一位置重建同类型控件，直接再次 Ctrl+C。每组单独初始化。

| 新内容 | 实际结果 | 应有结果 |
|---|---|---|
| `a` | panic，末尾字节 5 越界 | 撤销旧选区，不写剪贴板 |
| `中文` | panic，字节 5 位于“文”内部 | 同上 |
| `other` | 第二次写入 `other`，用户并未重新选择 | 同上 |

[layout](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/selectable_text.rs#L273) 换文重建行首表，未清理原选区。[复制路径](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/selectable_text.rs#L183)沿用字节区间，在 [selection.rs 第 62 行](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/selection.rs#L62)直接切片。只钳制末尾不能解决等长换文误拷。应在实例或内容修订变化时清除旧选区与拖动态，复制前再核验修订及边界。

### Vue 与浏览器

用 Playwright 在无界面 Edge 159.0.4402.78、Vue 3.5.38 挂载 [A2Vue 011 现有金样](../../../auto-ui/crates/auto-ui-compiler/test/a2vue/011_text_selectable/input.expected.vue#L9) 的 template，三项为纵向 flex，分别测试普通父容器和 `user-select:none` 父容器。逐行从左内侧 1px 拖至 150px，读取 DOM Selection，再按 Ctrl+C、Ctrl+A。在 copy 事件记录选区并阻止写入系统剪贴板。

| 父级 | 显式可选的 pick me | 未声明的 plain | 显式可选的 form label | 在任一项按 Ctrl+A |
|---|---|---|---|---|
| 普通 | 拖选与 copy 事件均为原文 | 原文 | 原文 | 三项全部选中 |
| 禁选 | 原文 | 空 | 原文 | 选中第一、三项 |

浏览器能选部分文字，但没有当前文字块的全选边界。[已有 Vue 用例](../../../auto-ui/examples/ui/001-helloworld/tests/test_001_vue.mjs#L47)检查计算样式。本轮直接挂载既有生成样本，未重新编译应用，也未验证系统剪贴板跨进程粘贴。

## 3. 源码路径逐类检查

以下为源码及现有测试审阅，不将未实测路径计为通过或失败。

| 检查面 | 已有行为与缺口 | 需要回归的样例 |
|---|---|---|
| 原生普通文字 | [View::Text 默认 false](../../../auto-ui/crates/auto-ui-runtime/src/ui/view.rs#L848)。[组件路径](../../../auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop/widgets.rs#L1749)的 text 读取 flag，label 走[默认构造](../../../auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop/widgets.rs#L1875)。[Node 转换](../../../auto-ui/crates/auto-ui-runtime/src/ui/node_converter.rs#L282)另有固定 false | 缺省、显式 true/false、动态值、Label 包 Text、空值变内容、对齐与缩放 |
| 组件包和 A2R | [包投影](../../../auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop/package_view.rs#L886)对 text、span、标题、单元格、对话框正文设 false，badge/label 走默认。 [A2R 快速分支](../../../auto-ui/crates/auto-ui-compiler/src/ui_gen/rust.rs#L7169)部分文字只转发样式 | 同一 .at 经组件与包、AV 与 A2R 生成后逐项核对，不能只看 schema |
| 富文本与代码 | [投影](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/projection.rs#L448)只在有回调时接入 Rich 选区。等宽高亮早于 selectable 分支。[包代码块](../../../auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop/package_view.rs#L900)虽写 true，Copy 绑定 [BridgeTick](../../../auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop.rs#L8847)，未见该动作交付代码 | 保持字体、下划线、行高、软折行、截断和滚动。跨 span 选中文、组合音标、emoji、双向文本，核对代码缩进 |
| 控件标题与自绘 | [按钮](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/projection.rs#L1164)、[复选](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/projection.rs#L2179)、[单选](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/projection.rs#L2620)、[Tab](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/projection.rs#L2967)有直接构建标签的路径。[Canvas](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/projection.rs#L124)直接绘字 | 菜单、提示、树、按钮、排序表头、图表在取字时不得触发业务事件。未提供语义的图形单列 |
| Vue 样式与快捷键 | [shadcn](../../../auto-ui/crates/auto-ui-compiler/src/ui_gen/vue/shadcn_attrs.rs#L976) 和[普通模板](../../../auto-ui/crates/auto-ui-compiler/src/ui_gen/vue/template_media.rs#L3260)显式 true 才生成可选样式。[标题栏](../../../auto-ui/crates/auto-ui-tools/assets/wm/VirtualWindow.vue#L92)与[导航](../../../auto-ui/crates/auto-ui-tools/assets/shadcn-ui/nav/NavItem.vue#L13)有禁选样式。[全局绑定](../../../auto-ui/crates/auto-ui-compiler/src/ui_gen/vue/script.rs#L2040)命中时可阻断浏览器默认处理 | 表头与行操作、父节点禁选、动态属性、同窗两区、可编辑控件和弹层内全选 |
| 阅读与批注 | [AutoDown 阅读模式](../../../auto-ui/crates/auto-ui-runtime/src/ui/autodown_render.rs#L138)有段落级回调。[包适配器](../../../auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop/package_view.rs#L1238)保留章节、段落与上下文。[Web](../../../auto-down/autodown/packages/engine/src/render/BookReadingView.vue#L79) 的业务选区也有限制 | 普通阅读、选文快查、跨段复制、可回跳摘录分别验，不能拿一段的定位冒充跨段选区 |
| 编辑和受保护内容 | [输入框](../../../auto-ui/crates/patches/iced_widget/src/text_input.rs#L925)有安全输入保护。[编辑器](../../../auto-ui/crates/auto-ui-runtime/src/ui/code_editor/core/mod.rs#L3624)自管全选。[终端](../../../auto-ui/crates/auto-ui-runtime/src/ui/terminal/iced/widget.rs#L775)保留 Ctrl+C 中断。[快查](../specs/communication/quick-lookup-featurepack.md#L72)读取特定宿主已有选区 | 密码、受限窗口、IME 组合串零交付。普通只读正文可选。编辑器、终端、阅读器和快查组合键不被抢占 |
| 宿主、窗口、剪贴板 | [原生订阅](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/subscriptions.rs#L335)让已消费事件优先。[RQHost](../../../auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/rqhost.rs#L1577)有显式写入转发。[Vue 脚本桥](../../../auto-ui/crates/auto-ui-tools/src/vue.rs#L3921)可能先返回成功，[A2R 宿主操作](../../../auto-lang/crates/a2x-rust/src/rt.rs#L4212)有仅更新进程缓存的路径 | 实测原生独立窗、共享桌面、Web 的跨应用粘贴。切窗、重排、虚拟行替换、权限拒绝后不可错写或重复写 |
| 调试和辅助功能 | [Select Anything](../../../auto-ui/crates/auto-ui-runtime/src/ui/selection/mod.rs)按中心点选组件，输出可能含源码。[Windows 辅助功能映射](../../../auto-ui/docs/specs/runtime/native-system-accessibility.md)中 Label 有文字语义 | 文本级范围不能靠框选整节点反推。纯键盘与辅助功能须能进入取字、听到范围、复制并退出，普通用户不必开调试服务 |

<a id="notes"></a>

## 4. 从浏览器迁出前的两处对账

1. **隐私窗口。** [PLAN-048 测试](../../../auto-scape/tests/autoscape_plan048_live_web_page_loops.rs#L61)证明选文动作不增加私密记忆条数。[区域采集](../../../auto-scape/src/browser_shell.rs#L3403)先调用 [SVG 写入](../../../auto-scape/src/autolens.rs#L229)，之后才将隐私标志交给索引，有同步参数还会调用 Notes。尚未实测私密窗口能否沿每个入口走到此处。迁移先用隔离目录与模拟接收端分别核查文件、索引、请求数和取消后的清理。
2. **Notes 收据。** [旧测试替身](../../../auto-scape/tests/autoscape_plan044_autolens_and_hybrid_memory.rs#L16)返回顶层数字 ID，[浏览器解析](../../../auto-scape/src/web_clipper.rs#L627)按此读取可选字段。[Notes 规格](../../../auto-notes/docs/specs/notes/entry-and-knowledge-adapters.md#L63)约定 Lens 区域和附件。[接收端](../../../auto-notes/src/back/entry_adapters.at#L565)先写正文再校验和导入附件，返回嵌套 `receipt`、`attachment`。[通用定位校验](../../../auto-notes/src/back/repository.at#L2377)不等于验证 `kind=region`。[MIME 推导](../../../auto-notes/src/back/entry_adapters.at#L193)对 SVG 返回二进制默认值。另须验证空批注，因为[浏览器传入 note](../../../auto-scape/src/browser_shell.rs#L3424)，[正文校验](../../../auto-notes/src/back/repository.at#L2469)要求非空。未运行真实收存，不能据此宣称已丢笔记或已完成联验。

本轮不包含真实桌面逐应用走查、系统剪贴板互粘、Aunix 运行验证或 OCR 质量评测。后续按[验收场景](../design/14-autolens.md)记录每个实际产品与平台组合。
