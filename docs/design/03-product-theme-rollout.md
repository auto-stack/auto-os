# AutoOS实际产品主题推广与全清单接入设计

> Design03，2026-11-03，target-state r1；用户授权全产品只读盘点、按完整产品批次立正式计划及路线刷新，**暂不实施**。不改产品代码/OS pin、系统设置/运行桌面、其他会话WIP或canonical。本文为当前清单和目标设计，不是应用运行PASS或未来API已交付声明。

## 1. 两条独立演进的线

- 教学Demo正式源码在auto-ui/examples/ui：007/031/033已迁十例，UI037负责B2十二例，UI038只研究B3十二例。教学可强调语法/概念/固定数据，不将其通过折算产品交付。
- 实际产品以本仓apps.manifest稳定ID、真实repo/子根、产品已交付功能与OS固定组合为准；产品源码/测试独立演进，不回写或覆盖教学例。共享正式主题包与UI接口，不共享业务源码或复制调色板。相同编号/名字不是相同基线。
- 原始references/导入快照不当作活跃入口重复计数；例如Photos默认图库、旧image-viewer参考，Blog的真实作者功能与demo社区均按产品当前支持面，不以教学feed替代草稿。

## 2. 全量来源盘点（观察快照）

apps.manifest SHA256：57afca924fb95d99a29294163f134672d660c494202296b0f63812b749b08a44；.gitmodules：789e6307f470a07e0da14762277de28ead8b332f0aae3531efb29366db9d9119。观察OS HEAD 092254ce037ef7c7612cf11fe8b3fe00c57a76c6。

共**28个active ID=24个gitlink产品入口+3个外部repo入口+1个OS local入口**，没有把外部Musk/Jade或syslog从分母删掉。24个gitlink中Term根为app/、os-config根为auto/；Jade Garden实际在auto-down/jade-garden/front/auto，不凭名字新造仓。已对每条读取独立repo HEAD、OS pin、pac/front/source哈希线索、原README/Spec/在途计划/现测试入口；本轮没有fetch远端或运行旧验证门，clean只指当时tracked修改观察，不证明当前远端同步或全部untracked干净。

下表head/pin为Git对象前缀，front摘要为按相对路径排序后聚合pac+front .at的SHA256前16位（源码线索，不是主题解析器或运行测试）；OS local行HEAD是OS而非独立产品。规范/正文有过时状态的以最终交付/真实源继续重核，不替他方补终审。工作开工须记录完整SHA/实际差额。

| manifest ID | 实际owner仓 | clone HEAD | OS pin/形式 | front摘要前缀 | 观察状态/差额 | 唯一主题合同 |
|---|---|---|---|---|---|---|
| kanban | auto-kanban | 1c967c5a | 5e0da499 | 306905c3191a3906 | clean；manual看板/只读计划板；尚未见正式主题声明 | 061 |
| auto-musk | auto-musk | de92b909 | 外部根 | 15e5cbfdf521a181 | clean；旧pac结构化品牌主题；97个front/pac .at扫描 | 061 |
| jade-garden | auto-down | 7c4d5cbb | 外部嵌套 | 979e93286e969477 | clean；shadcn/default_classes off、Cytoscape/AutoDown依赖 | 061 |
| auto-term | auto-term | 3573a07a | 7a0d0e8b | dc0b82d9f39e3665 | clean；实际app/根、legacy dark、PTY/VT专用视图 | 061 |
| 037-klondike | auto-solitaire | 91192ef5 | 91192ef5 | 595d7e9b3ba23d96 | clean；legacy dark/indigo、规则golden/真输入 | 060 |
| 036-tetris | auto-tetris | 06b2e67f | 06b2e67f | cfd7c79c81f0ba65 | clean；legacy dark/indigo、Rust API、原native物理输入 | 060 |
| 038-minesweeper | auto-minesweeper | ae6dcbfd | ae6dcbfd | 3d6cd9adf1fbce1b | clean；确定性棋盘/计时；官方包未接 | 060 |
| 028-launcher | auto-launcher | 31402387 | df207283 | 23e4ea552b4be55b | clean；001 executing15/15；002/003草案，不能据计数当已交付 | 057 |
| 039-syslog | auto-syslog | 092254ce | OS本地tree | cf03d6cfccc50fdf | OS有既有WIP；kind=local；暂停/筛选/宿主日志注入，不建产品仓 | 057 |
| jade-edit | jade-edit | 5fb1e9e2 | 外部根 | d9d9dd588249d0ec | dirty1；render=[vm,vue]、AutoDown/蓝图/StyleKit；编辑/恢复保护 | 061 |
| 011-calculator | auto-calc | 3159a0f6 | 3159a0f6 | 537c60c1e74e6281 | clean；053正式themes vendor+dep/use/design已交；不是全产品绿 | 053已交 |
| 012-clock | auto-clock | 551d05e0 | 551d05e0 | 944cc4fa7b9e29c9 | clean；055已有唯一合同，未接正式包 | 055 |
| 013-todo | auto-todo | 182948d5 | bbf2f65d | a82e91cd475aa5af | clean；001/002已归档；持久化/原件保护/进程隔离 | 056 |
| 014-weather | auto-weather | 1626a4a1 | 1626a4a1 | 553ae2ebf4abf0bd | clean；008 execution_done6/6；VM真数据/Vue桩边界 | 057 |
| 015-notes | auto-notes | 5c9fa5d2 | 1391bd7e | 89a7fa8b90759d95 | clean；001/004归档；002/003草案；AutoDown/原保存恢复 | 056 |
| 016-calendar | auto-calendar | 0a1bce44 | c1e5c562 | c84b126a1ee74c58 | clean；001/002归档；恢复身份/墓碑/不复用ID | 056 |
| 017-chat | auto-chat | db763839 | addafecf | 6049e92460c4fbc0 | clean；001/002归档；Rust secure_hex/认证消息隔离 | 056 |
| 018-book-reader | auto-reader | 2fc496af | fa6185eb | 14432dfc73bbcfba | dirty1；007 executing2/13，正式EPUB表面/Locator改造中 | 059 |
| 023-realworld | auto-blog | 84a55141 | bc426927 | d00d7f352eb030ed | clean；001..004归档；005 drafting3/8，真实作者草稿不是demo feed | 056 |
| 030-video-player | auto-video | b6efa4ef | b6efa4ef | 5be5629db5f73fc2 | clean；legacy dark、media扫描/mpv原生/队列 | 058 |
| 020-music-player | auto-music | 6b73a417 | 6b73a417 | d1dd026044ad21bd | clean；legacy dark/emerald、真实scan/播放 | 058 |
| 029-photo-gallery | auto-photos | 5eec01b8 | 5eec01b8 | 52e341fda279efb0 | clean；真实scan/thumb/full；旧image-viewer在references不等新入口 | 058 |
| 031-paint | auto-paint | 4b602132 | 56025f2f | c2d6116a21285a45 | clean；001/002归档；16×16/SVG/两profile各自storage | 056 |
| 025-sys-monitor | auto-monitor | 59f271de | 59f271de | 9ecd9ba6603bcdcc | clean；legacy dark、真系统数据/进程操作 | 057 |
| 026-database | auto-database | 1c2f24a5 | bfbce17f | 0b2c25a50693ac6e | clean；002 drafting6/8与README进度不一；不能代owner终审 | 056 |
| 027-file-manager | auto-explorer | 59a99b9f | 59a99b9f | 4e341c805adcd3e2 | clean；legacy dark、目录/选择/排序/持久化 | 057 |
| 024-charts | auto-charts | 30436a7f | 77b6f82a | 7b1e87a5f12e21d4 | clean；001/002归档；VM HTTP split、数据图形/导出 | 056 |
| os-config | auto-os-config | d35b9137 | 8fe4cdc3 | 018e7f4c0aea1f8d | clean；实际auto/根；旧loadMode/saveMode/accent存储与053需核衔接 | 057 |

只有calc在本轮所扫pac/front观察到正式themes依赖、导入/design及vendor快照。其他产品的dark_mode、accent、旧theme结构、硬编码色或专用引擎skin不等于已接正式包；也不因正则未命中就断言完全无主题机制，T-01仍走真实解析/运行链。本轮24个gitlink入口中13个clone HEAD与OS记录pin不同（差异不自动等于可升级交付）；不能拿OS旧pin或演示源覆盖真实产品。

## 3. 已有合同与接收边界

- [UI036](../../../auto-ui/docs/plans/archived/036-official-theme-distribution-and-input-closure.md)：本轮早读execution_done6/10，最新读回executing4/10、final review needs_fix返work（R-01..03）；尚非完整交付；它拥有Full SDK/delivery正式包及生成输入/复用。新批接受正式落地源/接口与兼容表，不借ui-036实现树。代码/Spec变化由036负责，不在六批复制另一发布器。
- [OS055](../plans/archive/055-clock-theme-and-host-evidence-closure.md)：独占clock、053真实OS事件G-1与真实outproc载体G-2。六批不重复接clock、不改变其真实事件授权门；普通inproc/standalone follow可用053已交付合同。只有实际消费055新增载体能力的腿等该能力正式交付，不能把用户系统窗口等待变成全部迁移前置。
- [OS054](../plans/archive/054-basic-apps-unified-assembly.md)：独占八基础产品业务组合/后端profile/正式业务pin。056负责八产品主题增量，产品改动从已交付业务基线出发，**最终OS pin/组合主题门等U054**，避免054随后把主题提交回退。其他五批不整体等054，非目标pin保留。若054消费了已交付主题后继，精确SHA有据接续而非再搬一次。
- UI037/038只持教学合同，不是六批的实现来源或统一前置；可复用正式主题端口/测试方法，不复用其产品状态/数据库/业务断言。
- Reader007在途且clone dirty，059必须等其正式EPUB/Locator接口与写窗；不把Reader前置扩成媒体058的全局门。其他产品原在途功能计划按各自实际触面与source接收，不用计数代交付。
- 918已归档的窄边界/收据规则继续使用；真实manifest/source变化由owner审计，不更新旧基线豁免。Web源暂存/ID集合schema、Man派发/旧缓存债仍各归owner。

## 4. 按完整产品批次立约

| 合同 | 范围 | 关键门与独立性 |
|---|---|---|
| [OS056](../plans/archive/056-productivity-products-theme-adoption.md) | 生产力与内容（8）：015-notes、013-todo、016-calendar、031-paint、026-database、017-chat、023-realworld、024-charts | U036；产品逐个接受已交付业务基线。产品源码映射可先做，OS正式pin与最终组合主题门等U054；054仍负责八产品原业务/后端装配，不由本包改写。 |
| [OS057](../plans/archive/057-desktop-utilities-theme-adoption.md) | 桌面工具与设置（6）：014-weather、028-launcher、025-sys-monitor、027-file-manager、os-config、039-syslog | U036及各实际产品可消费基线/单写窗口；不等054整项。Launcher001（executing15/15）与Weather008（execution_done6/6）须读实际review/merge，不能凭计数接收未交付内容。设置入口必须接现053 policy，不重建另一偏好真源。 |
| [OS058](../plans/archive/058-media-products-theme-adoption.md) | 媒体三应用（3）：020-music-player、030-video-player、029-photo-gallery | U036和三个产品实际声明的扫描/播放/图像支持基线；不等Reader007、059、UI038研究或054整项。真实媒体链若阻断必需门，交实际owner修复/前置，不以空视图或404代PASS。 |
| [OS059](../plans/archive/059-reader-product-theme-adoption.md) | Reader阅读产品（1）：018-book-reader | U036，以及READER-007正式交付的阅读表面/Locator v2/来源支持合同；原计划所需UI029接口按Reader正式组合接受，不借Reader主检出WIP。可先静态核查/映射，产品修改和最终组合等读者基线/写窗释放；不阻塞媒体058。 |
| [OS060](../plans/archive/060-desktop-games-theme-adoption.md) | 桌面游戏（3）：037-klondike、036-tetris、038-minesweeper | U036和各产品已交付的规则/实际桌面launch=vm基线；不等待AG全线、UI038、054或055真实事件整项。图形扩展若新增需求另归owner，不迁游戏引擎。 |
| [OS061](../plans/archive/061-external-workspaces-theme-adoption.md) | 看板/终端/外部工作区（5）：kanban、auto-musk、jade-garden、auto-term、jade-edit | U036；每个仓实际源/既有构建与宿主支持、现写入者释放。真实outproc腿若消费055新增修复/支持，则等该能力正式交付，不把055真实OS事件用户窗口设成所有产品前置。嵌套/外部仓冻结producer身份，不伪造OS gitlink。 |

守恒：**053/calc已有1 + 055/clock已有1 + 六新批26 = 28**。六批彼此不重复、不以calc/clock的代表结果代其他26。各批均drafting r1、0/9，仅合同，不把“已覆盖计划”写成“产品已迁”。产品后续新增/删除/入口合并先更新manifest身份账，不能按本表永久冻结全产品分母。

## 5. 接入架构与产品表面

流向：UI正式单源包→036受管发行/已验证依赖→产品theme/default/follow/override声明→053/055实际宿主通道→产品scope→公共控件与已声明引擎主题端口→真实像素/状态与applied读回。失败保旧组合与业务，不回落同名主检出、不把收到policy当应用成功。

每个产品冻结三类表面：公共壳/控件role；品牌/分类色的合法overlay或theme extend；文档/媒体/图表series/牌面/ANSI/代码语法等内容身份。固定内容不随肤被重染；需要随肤的内嵌编辑/阅读/设置面必须经原owner端口接，不只改外壳截图。Musk品牌主题、Jade Garden自带CSS策略与Term VT、Reader正式引擎均先实证可行性；新增语言/ABI/新引擎能力超批次时具名前置/重规划，不削减承诺凑绿。

os-config现theme_store/loadMode/saveMode与053policy持久化的关系在057核清，只有宿主是policy真源；保legacy字段/其他设置，合法变更走现stage→save→publish/拒绝保旧。syslog跟宿主scope但保独立暂停/筛选/尾随数据。

## 6. 六批共有的执行与可证伪验收合同

这部分是六份Plan引用的共同约束；每份Plan另有自己的产品表、任务和AC，不新造第二份可勾选清单。

### 来源、写入者与接收

OS/UI/框架有真实改动才各开同组唯一worktree；普通独立产品按OS AGENTS §2.1在D:/autostack/<repo>独立clone main，一写入者、实现/独立review顺序同一检出，不能改apps/组合子模块。**auto-musk按其本仓AGENTS用专属worktree；auto-down/Jade Garden为框架嵌套根，按owner专属树**，不把普通产品main例外套在基础仓。jade-edit/Reader dirty保全，未释放写窗不编辑/切走/stash。各参与仓开工重读AGENTS；本轮不在产品仓写README/计划，执行时加OS主合同反链，不另造竞争合同。

T-01先读当前完整SHA、正式review/merge、既有支持轨和测试分母、包版本、所选CLI/tool/engine/后端、实际path/安装布局/环境优先级，做有界整链合法/失败探针再定内部机制。原业务API与profile保持：前端VM不意味着后端VM，Chat用安全Rust，Charts保VM HTTP split；不能以Demo/mock/旧pin替掉产品功能。缺支持输入/真正新能力先给owner和关闭条件，不无限接管其他路线。

### 全产品都要过的门

| 规则 | 真实输入/入口 | 区分性关闭证据 |
|---|---|---|
| 来源/生成 | 036正式安装包、独立产品源、fresh/locked/第二根、缺件/错hash/同mtime合法改包 | 实际UI/产物来自所选来源；拒绝/恢复真实执行；内容输入变则更新、未变稳定，910成员/target/lease保留 |
| 逐产品双端 | 产品真实Vue/VM及当前已承诺native/host路径，两族×明暗 | 每个产品实际看到公共role值和原默认/显式override优先级，非仅改类名/源文件或沿用Demo截图 |
| 宿主 | 两产品相反选择、follow/override/拒绝、重开重连 | 各自frame/作用域与applied/rejected状态一致，业务保留；config轮询与outproc实际推送分列 |
| 业务守恒 | 在编辑/计时/播放/身份/数据库/游戏局面等活跃态换肤再操作 | 原输入/草稿/位置/会话/盘面/数据及原错误/恢复门保留；不重建业务/减样/改oracle |
| 内容域 | 具有已知像素/ANSI/卡牌/series/出版物内容的夹具 | 公共面变而内容身份不变；合法brand/class overlay有依据，现有可用内嵌主题端口也实际消费 |
| 错误/生命周期 | 错包/不支持模式、存储/连接/后端故障、退出/取消与再次启动 | 失败具名保旧、不伪applied，恢复后真实再消费；只收割本次owned树，旁观者/用户数据不动 |
| 产品交付/组合 | 候选提交独立验→review→正常push→干净OS组合fetch/detach→实际启动 | 所测==产品交付SHA==OS pin；外部无gitlink者记录真实固定来源/工具，不伪造submodule；只更新本批pin增量 |
| 独立复审/清理 | 同组/同clone冻结源，必要职责并集、canonical/全部输出路径 | final review先于落地，原红/排除/未测分列；摘要折Plan再删统一scope/自有树产物，guard clean，具名持有不代表必需面已通过 |

所有实际运行/负控为未来work，本文没有执行。两族×明暗逐产品完成，不用一个代表产品代整批；原业务完整适用义务按各Spec/测试与真实支持保留。平台只有实际测到的才声明，不从OS AGENTS双端方向推定所有原生特殊控件已具能力；新缺口具名，不静默删轨。

### 版本合入、资源与055/054协调

各批与054/055/036共享manifest/锁/renderer/发布输入短窗单写；不因不同树就称无冲突。冻结业务版本→主题后继只追加本批提交，rebase/range-diff/被测来源对账，054业务pin后再叠056主题后继，非目标产品pin差集零意外覆盖。外部Musk/Jade/嵌套Garden没有OS gitlink，必须记录所用HEAD、daemon/tool/资产来源，不能借“外部”跳过组合验证或把目录名当版本。

测试数据/库/文档/媒体/终端/游戏种子/配置与输出都隔离在D:/autostack/plan-artifacts/plan-NNN/auto-os/<repo>/；普通编译在专属树，产品合法输出登记。健康门每次真实桌面/合入前跑现check-app-submodules.ps1指定候选OsRoot，声明完整注册来源。测试不得写用户数据库/真实笔记/媒体库，不向真实账户发消息，不改用户全局主题；系统真实事件只由055按其窗口许可验证。Monitor仅结束本次自有子进程，PTY仅受管测试shell；原业务测试合法原有条件保留。

工作/自查归work；独立上下文final review同一源顺序执行、不修代码；merge冻结必要职责一次，复用输入未变证据，不默认语言Cargo/all或全AG/ACE/全机回归。纯产品/OS资产不跑语言cargo t/docs_gen；真正共享Rust改动按owner完整受影响职责/必要消费者。未来探针参数按真实help绑定，不能把旧文档命令当现入口。

merge将命令/退出码/真正执行/条件排除、关键值/源hash/持有关闭条件折入Plan，再逐路径对账删除本批scope及自有树/target；移除前wt-guard clean，未知/他方/活动目录不盲删，产品clone保留。无legacy specs.json写入。合并不等自动部署运行中旧桌面，产物身份与后续实际启动证据分列。

## 7. 仍待工作的实证与边界

六份正式合同有各产品完整验收与入口门，但尚未执行。原功能计划的矛盾元数据/未推送、启动profile及engine可用性由实际owner最终结果接收，不由本次规划代审。全产品需要完成各批实际交付后才可宣称全迁；UI038研究和037 Demo迁移均不抵扣产品数量。本轮不另给每个产品重复计划号，跨仓主合同在OS，参与产品仅加指针/实际Spec差额。

静态调研来源为apps.manifest/.gitmodules、独立clone/pac/front/README/Spec/现测试及已存在合同；只说明本机可见来源，不冒远端已同步或GUI支持PASS。


静态预检（2026-11-03）：直接按apps.manifest比对，053/calc+055/clock+056–061六批集合恰等28 active ID，无重复/漏项；六新合同均0–10章节、9T/8AC/8V/4SD身份唯一连续，活动/归档编号唯一、.next-id=062；新合同/本文及路线当前段本地引用有效，限定diff/尾空格检查通过。本结论仅为规划静态一致性，不是主题/业务运行测试或独立final review。
