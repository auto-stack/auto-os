# Aseprite 本地源码分析与 Auto Paint 设计映射

日期：2026-11-14。范围：首轮定向静态分析；未编译、运行或修改 Aseprite。

本地参考目录：`D:/github/aseprite`。HEAD：`9cf3c128f582044689656422c96d2d6904ce66f4`。

配套：[Auto Paint 设计 v0.2](../../design/strategy/auto-paint-product-design.md) · [竞品研究](paint-competitive-research-20261114.md) · [实施合同提案](../../design/strategy/auto-paint-implementation-proposal.md)。

## 1. 证据与结论范围

本轮围绕文档/cel、工具循环、像素精确笔触、临时画布、区域命令、历史、渲染和脚本事务读取关键路径，形成 36 个文件的内容指纹。使用 Git 对象元数据逐个核对所读文件的 blob，**36/36 与上述 HEAD 一致**；不据此宣称整个工作树无修改。

`git -C` 在本环境不能切入参考目录；通过显式 `--git-dir` 读取 HEAD 与树对象完成了已读文件核对。参考源码未写入、未拉取/初始化子模块；`src/undo` 子模块当前为空，通用 undo 库内部没有纳入本轮分析。读取到应用侧 DocUndo 足以研究调用和预算规则，不能据此声称审完历史库。

以下分别标明“源码事实”“对我们的设计决定”。代码可以证明数据关系和执行路径；手感、速度、峰值内存、完整故障语义与实际兼容质量仍需运行验证。

## 2. 主要发现和设计修订

| ID | 源码观察 | Auto Paint 决定 | 主要证据 |
|---|---|---|---|
| D01 | 图层、帧、Cel、CelData、Image 分开；Link 共享 CelData | 区分存储共享与用户显式关联；明确编辑传播和解除关联 | S01–S06 |
| D02 | 工具分为 Controller、Intertwine、PointShape、Ink、TracePolicy | 把输入、路径、笔尖、像素操作、累积策略分开，避免每个工具复制全部逻辑 | S07–S13、S30、S32 |
| D03 | pixel-perfect 会恢复已画尾点并删除路径中的冗余转角 | stroke session 必须允许局部回退和重绘，不能只 append 新像素 | S10 |
| D04 | 源图、目标预览图和有效区域分开；特殊效果可要求更大源区域 | 分开 read footprint、write footprint、preview invalidation | S07、S12、S20、S30 |
| D05 | 区域命令交换 buffer；PatchCel 组合扩边、复制、裁剪 | 一次事务承载图像和结构变化，区域差量优先 | S15–S20 |
| D06 | saved 状态按历史关系判断，不只比较修改计数 | 单调 revision 用于并发；dirty 另用内容状态标识 | S21 |
| D07 | 普通 Image 按行布局于连续缓冲；有裁剪 Cel 和区域算法 | 分块存储是我们的待验证选项，不能写成 Aseprite 已证实的底层模型 | S24、S33、S20 |
| D08 | 渲染区分 clip、图层计划、洋葱皮、背景和临时预览 | 导出使用干净合成配置，不抓编辑画面的最终 framebuffer | S22、S23 |
| D09 | 脚本事务在短同步段持有文档写访问，失败不 commit | AI 推理在事务外；结果校验和应用才进入短事务 | S25、S15 |
| D10 | doc/render 的模块 LICENSE 为 MIT，app 工具文件头为 EULA | 按具体文件/模块判断复用；本轮输出结构分析，不复制整套工具实现 | S28、S29、S34、S07 |

## 3. 文档和关联 Cel

### 3.1 源码事实

`Sprite` 持有图层根、帧数量、帧相关信息、调色板等。`Cel` 表示某层某帧的实例，引用 `CelData`；`CelData` 包含 Image、位置/边界、不透明度等。`Cel::MakeCopy` 复制图像，`Cel::MakeLink` 直接共享已有 `CelData`。Cel 自己另有 frame、layer、z-index 等属性。[S01–S04]

因此，Aseprite 中的关联不只是“两个 frame 引用相同像素 buffer”：它共享的 CelData 还包括位置和不透明度。位置修改命令也直接改 CelData；`UnlinkCel` 则创建图像和 CelData 副本，并支持撤销回原引用。[S05][S06]

文件 decoder 的关联分支还处理过往可有不同位置/不透明度的文件：条件相同时 MakeLink，否则 MakeCopy 后恢复独立属性。encoder 序列化关联帧时还考虑导出帧范围中的有效引用。[S26][S27]

### 3.2 对我们的选择

Auto Paint 首期“复制帧”默认独立编辑，可在内部通过不可变内容+COW 优化；这只是存储优化，不能让用户看到隐藏的跨帧联动。“创建关联 Cel”是显式操作，要显示关联组和影响帧。

我们建议 cel 实例变换与共享像素 payload 分开：关联像素编辑可以传播，实例位置默认独立。此处是有意的产品选择，**不同于 Aseprite 共享整份 CelData 的行为**。需要导入其文件时，adapter 应明确映射位置、不透明度和关联语义，不假称完全等价。

AI 应用目标默认 `detach_target`，先让当前 Cel 独立再写；显式 `edit_shared_payload` 才影响关联组，并在预览中列出全部受影响帧。一次 Undo 恢复像素、位置、尺寸与关联关系，不能只恢复图片。

## 4. 一笔的工具处理链

`ToolLoopManager` 管理 prepare / press / movement / release / end。end 根据取消状态进入 rollback 或 commit；movement 包含可选稳定器，然后交给 controller 并执行绘制步骤。[S07]

| 组成 | 源码职责 | 我们的概念接口候选 |
|---|---|---|
| Controller | 输入转换为手绘/两点/多点等 stroke 状态 | GestureController |
| Intertwine | 将路径点连接为线、形状或像素精确路径 | PathRasterizer |
| PointShape | 将路径上的一点展开为笔尖覆盖区域/扫描线 | BrushTip |
| Ink | 在目标图像上写色、混合、擦除或执行效果 | PixelOperator |
| TracePolicy | 决定每步累积、替换当前预览或反馈累积 | StrokePolicy |

这些候选名不是新增 Auto 语法或已有 SDK API。首版可用普通类型和函数组织，只需把职责保持独立；不复制 Aseprite ToolLoop 上大量 getter 与所有权结构。

`TracePolicy` 的三种行为分别是：保留累积、每步从源恢复只显示当前形状、将当前目标反馈为下一步源。例如拖动矩形轮廓需要替换预览，喷涂类可以按自己的效果累积。[S13] 这也说明“绘制工具都直接写同一张图”不足以表达所有行为。

防抖和动态笔刷应在真实输入与路径转换之间明确次序；Aseprite 的 Pointer 在本入口含整数坐标、速度、按钮、设备类型、压力。[S31] 我们的普通绘画还需保留子像素坐标、时间与设备可用字段，不能直接照抄它的最小输入结构。

## 5. Pixel-perfect 为什么要求局部回退

`IntertwineAsPixelPerfect` 会把路径补成离散点序列，对局部 L 形转角检查中间点；符合条件时，恢复之前保存的图像区域并从路径中删去该点。它还对某些线形笔尖/动态设置作例外处理，以免产生空隙。[S10]

这不是让橡皮把一个点改成透明。被撤掉的笔尖覆盖区域可能原本有其他颜色、alpha 或本笔较早的绘制内容，必须恢复到正确的先前状态。

Auto Paint 的 stroke session 应支持：

1. 在可修正尾部保留必要的 before-image 或等价局部状态。
2. 新采样到来后重算最近路径，恢复被移除笔尖的正确背景。
3. 失效范围包含新绘制与恢复区域，而不仅是新点 bbox。
4. 抬笔形成一个事务；取消丢弃整个临时修改，不污染历史。

首个 golden fixture 建议包含已有彩色背景、L 形拐角、回折、重复采样、半透明笔触及边界位置；不先要求与所有 Aseprite 笔尖逐像素完全一致，支持范围由自己的算法合同冻结。

## 6. 脏区域和临时画布

### 6.1 源码事实

`doLoopStep` 先得到 stroke、应用对称信息、计算脏区域，再验证源区域和目标区域，随后实际描边或填充，最后通知更新。[S07]

几个细节值得保留：

- 特殊 Ink 可把源读取范围扩大，例如邻域效果；读取范围和修改范围不必相同。
- “只保留最后预览”的工具在每步重置目标有效区；重绘区域合并前一个位置与新位置，避免旧矩形或直线留下残影。
- 部分形状在预览阶段可以限制到 viewport；最终步骤和不能裁掉的路径不作相同限制。画面外的真实内容不能因为不可见就消失。
- `ExpandCelCanvas` 分别维护 source/destination 的有效区域，按需拷贝；commit 时可比较源/目标并缩小实际 patch。[S20]

### 6.2 对我们的设计修订

必须区分三种区域：`read_footprint`（计算依赖）、`write_footprint`（实际可写）、`preview_dirty`（显示失效）。存储图块和屏幕矩形是实现映射，不应混同这三者。

这也直接作用于 AI：上下文是只读依赖，蒙版是可写边界；输入版本检查不能只看蒙版内像素。显示预览可以裁切，最终应用必须覆盖完整授权文档区域。工具 halo、尾点恢复和旧预览清理都应计入有效脏区。

## 7. 事务、区域补丁与历史

### 7.1 源码事实

`Transaction` 聚合多条 Cmd，显式 commit 后加入 DocUndo；未 commit 时走 rollback。`CmdSequence` 正向执行、逆序 Undo、正向 Redo。事务还累积部分文档事件以刷新选择边界和颜色相关 UI。[S15][S16]

`PatchCel` 可能先扩展 Cel 边界，再执行 `CopyRegion`，最后 trim。`CopyRegion` 使用区域 buffer 与目标图像交换数据，Undo/Redo 重用交换逻辑，并递增图像版本；其内存统计包含 buffer 大小。[S17–S19]

`DocUndo` 默认清除 redo 分支，按命令 memSize 管理历史额度；达到限额时尝试移除早期状态。[S21] 这些是源码路径，未验证所有异常分支的运行保证，不能据此宣布 Aseprite 永不出现部分修改或崩溃。

### 7.2 对 AI 和绘画的意义

一次 AI 应用应形成“必要的独立化/新图层 → 调整尺寸/位置 → 有界区域写入 → 关联元数据”的命令组，最后一次提交。错误时逆序撤销已成功子命令，任何失败状态都不返回 applied。

模型调用发生在事务之外。把网络生成放入同步写事务会长时间锁住作品，违背用户边画边等待的体验。真正需要独占修改的是验证版本并写入候选的短段，之后发出统一变更事件。

撤销存最终结果及 before-image/差量，不重新调用模型、不重新执行收费操作。候选 artifact 应保持不可变，不把会继续变化的预览缓冲指针直接交给历史。

## 8. Dirty 状态与并发 revision 要分开

`DocUndo::isInSavedStateOrSimilar` 查找当前历史位置与保存点的关系，允许某些不改变保存内容的历史操作；markSavedState 记录当前历史状态。[S21]

我们的单调 `content_revision` 适合拒绝过期 AI 请求，但不能简单用它与“保存时 revision”是否相等判断 dirty。保存→编辑→Undo 回到已保存内容时，revision 仍应前进以避免旧任务被重新接纳，而作品可以重新显示为已保存。

建议保留：

- `mutation_revision`：包括 Undo/Redo 在内的已提交内容变动序号，单调递增；主设计现用 `content_revision` 承担这一角色。
- `content_state_id`：当前持久化内容状态的身份，允许 Undo 恢复到已有身份。
- `saved_state_id`：最近一次已验证写入磁盘的内容状态；dirty 比较这两个内容身份。
- `view_revision / preview_epoch`：面板/导航、临时笔画和候选显示各有代际，不用来冒充已提交内容。

如果把选择等状态作为可撤销操作，必须明确它是否进入工程持久化内容；首期临时选区不影响 dirty，保存下来的选区资源则属于内容。

## 9. 渲染与内存：哪些不能从源码推断

`Render` 支持指定 clip 的 sprite/layer 合成；内部将背景、图层、洋葱皮和额外预览分开处理，测试还包含指定区域输出与多种缩放因子的像素断言。[S22][S23]

Auto Paint 应共享真实作品合成逻辑，但给编辑与导出传不同的明确配置。默认导出排除棋盘格、网格、选框、洋葱皮、光标和未应用 AI 候选。不能直接截取编辑视图来生成最终作品。

普通 `ImageImpl` 在一个 buffer 内安排 row table 和各行像素，`ImageBuffer` 管理连续分配。[S24][S33] 本轮没有证据支持“其普通栅格底层全为稀疏分块”。Tilemap 是资源/场景 tile，不能当作内存分块证据。

因此，我们把分块存储从“预设必须做法”改为比较候选：

| 路线 | 适合先验证什么 | 需要测的代价 |
|---|---|---|
| 裁剪 Cel + 连续缓冲 + 区域 patch | 小中画布、像素素材、首期实现复杂度 | 扩边重分配、大画布峰值内存 |
| 稀疏图块 + 区域 patch / COW | 大画布、稀疏多层、多次局部修改 | 图块索引、边界合成、纹理与编码成本 |

两者都应保持 UI 节点数独立于像素数。测试后可采用先连续后分块，但公共编辑合同需容纳区域修改；不能为候选优化把首期完全卡在未验证的复杂存储引擎上。

## 10. 自动化与模块复用边界

`App_transaction` 为 Lua 动作组建立文档写访问，调用成功才 commit；这是脚本与手工编辑共用领域核心的具体例子。[S25] Auto Paint 的自然语言命令应产生有类型提案，再调用正常命令服务；不把模型输出直接当任意脚本执行。

本地 `src/doc/LICENSE.txt`、`src/render/LICENSE.txt` 及相关文件头表明这两个模块为 MIT；工具循环、事务等 app 文件头标为 Aseprite EULA。[S28][S29][S07][S15] 这是逐模块观察，不把整个仓库归到同一种许可。

本轮建议首先吸收数据结构、职责和测试方法，以 Auto 实现自己的编辑核心。是否用 MIT 模块做外部对照原型另行决定：即使许可允许，还需要 C++ 边界、所有权、依赖、跨端和热重载的工程评估；公开源码并不自动成为 Auto 可直接调用的稳定 C ABI。

## 11. 新增到实施探针的反例

| ID | 场景 | 要检验的问题 |
|---|---|---|
| SX01 | 彩色底图上 pixel-perfect L 形拐角、回折、重复采样 | 恢复先前像素，不是擦成透明；尾部修正只产生一次历史 |
| SX02 | 拖动半透明直线/矩形，再取消 | 旧预览完全清掉，不叠加变深；正式内容和 dirty 不变 |
| SX03 | 画布外起点、viewport 裁切、带邻域读取的效果 | 读区与写区分开，最终提交不漏画面外内容 |
| SX04 | 保存→画一笔→Undo→Redo；期间有旧 AI 候选 | dirty 在内容回到保存点时清除；revision 继续前进，旧候选仍过期 |
| SX05 | 独立复制与显式关联 Cel；改位置/像素后 Undo | 分清内部 COW 和显式共享；恢复完整引用关系 |
| SX06 | AI patch 导致 cel 扩边/新建层；中途失败 | 图像、结构和历史一起回滚，不残留半层或丢旧边界 |
| SX07 | 开启网格/棋盘/洋葱皮/候选后导出 | 只输出指定已提交作品内容，不带编辑覆盖层 |
| SX08 | 生成时手绘，结束时 target 正在笔画预览 | 以已提交快照为准；写事务有界，busy/stale 明确 |

上述均为待实现测试，不是本轮执行通过项。

## 12. 文件快照与固定入口

以下 SHA256 记录本轮实际读取字节；文件 Git blob 已逐个验证与指定 HEAD 一致。链接固定提交和入口行，便于后续重新核对。指纹覆盖不等于逐行审计。

| ID | 固定源码入口 | SHA256 |
|---|---|---|
| S01 | [src/doc/sprite.h:59](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/doc/sprite.h#L59) | `484add2307ab85742b01a6feaaa6eb4daa1082d5bb6184e1dda6676e89182a7e` |
| S02 | [src/doc/cel.h:36](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/doc/cel.h#L36) | `39e5f5e06679a017ae8be0be8cfecf058802ab1bba136fb907c363408eef7b9c` |
| S03 | [src/doc/cel.cpp:47](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/doc/cel.cpp#L47) | `e1dee32da7aac387d13ea8ea95209e23ccf7885a959fb80ac3746f0498ab561e` |
| S04 | [src/doc/cel_data.h:25](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/doc/cel_data.h#L25) | `04da1986f63ee3e83dc7f27a6516edca3fe5b30b3b0e3c3b2db6f4bf0e650817` |
| S05 | [src/app/cmd/unlink_cel.cpp:33](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/cmd/unlink_cel.cpp#L33) | `fa6e82f5e121e981aea16d9f471d682adafe89d294d9ec857fd29d0275cb6def` |
| S06 | [src/app/cmd/set_cel_position.cpp:34](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/cmd/set_cel_position.cpp#L34) | `e746fa8c9d4eb773067517c6c12c209fb1bc0c3ee4d493551e7e6725f2f6ee1a` |
| S07 | [src/app/tools/tool_loop_manager.cpp:65](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/tool_loop_manager.cpp#L65) | `c372d9b4d439efce87fd781a85c98077f358ce24686c7a669acad0a7f3a39cf5` |
| S08 | [src/app/tools/controller.h:24](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/controller.h#L24) | `e9b0533b9f2457b20b26a8aa6dae72610b35a8a6d6f888b10ea45bd78c224c1f` |
| S09 | [src/app/tools/intertwine.h:24](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/intertwine.h#L24) | `5c35385b636826a05264e67da19c72e22faf291b1ef95c81337e1166efa086ed` |
| S10 | [src/app/tools/intertwiners.h:593](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/intertwiners.h#L593) | `c9a65f4339e1e415e164af755486c5189025c1b826412e7e3aff05066cd50ab7` |
| S11 | [src/app/tools/point_shape.h:19](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/point_shape.h#L19) | `d430d3b5d64f09653de45cc0dabc8927ca88b2a10cadef0c0f7ee29ac15b8e14` |
| S12 | [src/app/tools/ink.h:26](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/ink.h#L26) | `5dad6a04973aefc7ffbae52068791e1db0368f8604f2bcf459021d760b9ab701` |
| S13 | [src/app/tools/trace_policy.h:20](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/trace_policy.h#L20) | `8cc0b07ccf7562cfed2911dd9e8b09249792acb198abe0db9c0a23c4874ac839` |
| S14 | [src/app/ui/editor/tool_loop_impl.cpp:673](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/ui/editor/tool_loop_impl.cpp#L673) | `385edb75cb04b712335670495dc8af8773a09e31adafa0c20ace40eda54e000f` |
| S15 | [src/app/transaction.cpp:57](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/transaction.cpp#L57) | `84f34d96695508db0db4bad6b7381ab0a0572d750e26741fd6aefa43e1d074b2` |
| S16 | [src/app/cmd_sequence.cpp:33](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/cmd_sequence.cpp#L33) | `17bb6963862f589d627994b4f238e30275b7c2fa33a04510d8e84702d9b6c2a6` |
| S17 | [src/app/cmd/patch_cel.cpp:36](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/cmd/patch_cel.cpp#L36) | `913c8b075f724090790973e07b3fd1bfee59e28a02ad7b4fc10b835f1a253926` |
| S18 | [src/app/cmd/copy_region.cpp:22](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/cmd/copy_region.cpp#L22) | `34d8cdb25ef02cf5acb37963b42cb63adce1829347eeaf45e0427de06b4ce290` |
| S19 | [src/app/cmd/copy_region.h:43](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/cmd/copy_region.h#L43) | `40309911bfdddca0fa69f42d6705396f60a889ac34b3726c9f611fd386bc8a5f` |
| S20 | [src/app/util/expand_cel_canvas.cpp:197](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/util/expand_cel_canvas.cpp#L197) | `d51db848475568efc672a77e2e8acd8a5cbb8f5678c92e059403dbb54fb1c4e3` |
| S21 | [src/app/doc_undo.cpp:148](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/doc_undo.cpp#L148) | `3c0875e62e3f5c7a7e62b8bca25edb719b7265190a14406e5a9b5c513a08fbdd` |
| S22 | [src/render/render.cpp:644](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/render/render.cpp#L644) | `e0efb185e3d23a1b07a0f15126e87aa47d93aeb6b417ea8dec79a66d57bfe8c8` |
| S23 | [src/render/render_tests.cpp:197](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/render/render_tests.cpp#L197) | `6bfc05e9e9828dda0a06ac99de8825a1c87d2e72120be3449b9b7b9aba79e78f` |
| S24 | [src/doc/image_impl.h:177](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/doc/image_impl.h#L177) | `319fd78d8da5216ddf0199862f467a5e7e1fe2f1dfb221f91ec1e4c6d2cb29a1` |
| S25 | [src/app/script/app_object.cpp:131](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/script/app_object.cpp#L131) | `4bf4303d369bf2e4000d47ba7f1c59068b90fa145a3aa58b56b05e99669c3657` |
| S26 | [src/dio/aseprite_decoder.cpp:876](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/dio/aseprite_decoder.cpp#L876) | `3189050af9078524a956326907f8776b655853d0974a5e47358667ecb145f535` |
| S27 | [src/dio/aseprite_encoder.cpp:643](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/dio/aseprite_encoder.cpp#L643) | `b84f1ffde3fc16328d21d40d79bf854cbb0cb48fd8ac6fac8051fe943b4a7849` |
| S28 | [src/doc/LICENSE.txt:1](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/doc/LICENSE.txt#L1) | `8860cf3b09d8f113173212954c5f6800a3522865ca05e6c51e40856cdc694b8a` |
| S29 | [src/render/LICENSE.txt:1](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/render/LICENSE.txt#L1) | `22d591f96b577154f8e31358c7841b4cecd925afc9a4a68b016da27181e22630` |
| S30 | [src/app/tools/tool_loop.h:74](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/tool_loop.h#L74) | `95fb642d42ce09434e1b975cd3919421f8bda629f7bbb6785c8befbd45338359` |
| S31 | [src/app/tools/pointer.h:24](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/pointer.h#L24) | `31ea53dc9835f28bad57bf5b7bba8f946eeec5ac3743fec8231afcbcd11b396b` |
| S32 | [src/app/tools/intertwine.cpp:32](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/app/tools/intertwine.cpp#L32) | `b2e7674702a0058019f48cebd8e96b98e080b8f2866592d8fcf87c32a534e3e1` |
| S33 | [src/doc/image_buffer.h:23](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/doc/image_buffer.h#L23) | `48733bc829cd92449f7737fb119b88000b103cdbafc334b2b51813fe42a6d931` |
| S34 | [README.md:1](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/README.md#L1) | `c7c8684e06bb02ad659d19e6ba777e7418686f5c6af2a89ac5c8a4dd39f98cde` |
| S35 | [src/README.md:1](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/src/README.md#L1) | `54aaf830dd81ebb15f1f0b07a22786cc8fe38e9d607a188465667583a74cf65e` |
| S36 | [.gitmodules:1](https://github.com/aseprite/aseprite/blob/9cf3c128f582044689656422c96d2d6904ce66f4/.gitmodules#L1) | `e4f187fb6a3e3dc32434e9aef1d2803ca05d685c777c35c8a2f6817e34284f57` |

## 13. 尚未完成的分析

尚未运行官方测试/benchmark，未审通用 undo 子模块、平台输入驱动、GPU renderer、所有 Ink 实现、完整编码器或数据恢复流程。未证明任何速度/容量指标，也未确认所有 public 模块适合独立嵌入。后续优先将上述八个反例做成 Auto Paint 的小探针，必要时再补子模块或构建竞品。
