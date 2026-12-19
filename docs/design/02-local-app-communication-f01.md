# 02 — 本地应用通信 F0/F1：broker 与文本捕获收件箱

> 2026-10-16；Draft、target-state，未实施。本稿细化已有[通信RFC](strategy/auto-app-communication-v0.6.md)的首个Windows本地profile，执行合同为[AutoOS PLAN-049 r1](../plans/archived/049-local-communication-f01.md)。不是完整通信平台、Notes产品或ROS2兼容的交付声明。
> 上位分期：[F0–F5](strategy/v0.6-foundations-roadmap.md)；跨路线与拆分：[auto-lang阶段设计](../../../auto-lang/docs/design/strategy/system-foundations-v06.md)、[Design37](../../../auto-lang/docs/design/37-v06-modularization-and-repo-boundaries.md)。

## 1. 目标、复用与范围

以独立的文本捕获收件箱验证真实跨进程服务：发现→保存一条文字/来源→查询已提交结果→重启后核对。它与未来Notes捕获语义接近，但用独立测试数据目录，不访问Notes/Jade/Musk文件，也不把实验service ID当安装系统正式注册。

现有桌面DesktopBus/RenderQueue负责窗口和渲染，旧Task/Msg传进程内Value；已有AI HTTP服务和MCP各有用途。本profile复用其分层经验与命名管道IO教训，不修改或直接依赖它们。AutoOS目前没有覆盖通用应用通信的现行Spec，本稿及RFC均是设计；实现通过后另增communication模块Spec。

F0冻结有限wire、descriptor、错误/权限/预算和人工golden；F1交付实际IPC、注册/发现、typed call、短调用截止与持久领域回执。F0可记录后续task/cancel/event接口的扩展位置，但F1明确拒绝这些未实现操作，不伪造task取消。

## 2. 首验平台、实现语言与物理边界

首验Windows x86_64，Rust实现，Tokio异步命名管道；serde/serde_json实现窄DTO codec，rusqlite实现实验收件箱事务。Rust是首版实现语言，公共wire与领域Schema不采用Rust内存布局，后续Auto/其他语言SDK可独立接入。依赖版本与Cargo.lock在T-01固定，不依赖最新版本隐含行为。

在auto-os新增独立workspace `experimental/communication-f01/`，根仓没有现成Cargo workspace，无需加入auto-lang根members。包候选：`autoos-comm-core`（DTO/验证/错误，零IO）、`autoos-comm-local`（Windows transport/broker/client）、`autoos-comm-demo`（3个bin、SQLite服务、测试支持）。最终命名可等价调整，但必须保持依赖方向与纯core边界。

```mermaid
flowchart LR
  C[独立客户端进程] <-->|同一公开wire / 命名管道| B[独立broker进程]
  B <-->|另一条连接 / 路由call和reply| S[独立capture-service进程]
  S --> D[专用SQLite / note与receipt同事务]
```

至少3个不同PID，注册服务由独立provider进程处理；broker不内置capture handler。旧F1“两进程”目标所要求的真实跨进程由此覆盖，并增加provider隔离的路由证据。演示从CLI完成，不需要桌面、浏览器、AI密钥、Notes或语言runtime；可读事件日志只展示事实，不充当DevTools协议。

## 3. 会话与接入控制

每次broker启动产生新 `broker_epoch`；每次provider完成注册由broker分配新 `instance_id`。发现返回 `ServiceRef={broker_epoch,instance_id,service_id,interface_version}`；身份为不透明随机128bit值，不以PID或路径代替。断线移除该连接拥有的服务；引用永不静默跳到新实例。broker崩溃后连接失败，旧epoch在新broker拒绝，客户端显式重连/发现。

broker只监听随机实验管道名，不占`autodesk-broker`。首个监听设置first-instance保护，拒绝remote clients；所有实例使用显式DACL，只给当前用户与SYSTEM必要权限，不采用Everyone/匿名可读的默认DACL。T-01先以实际handle检查DACL与连接行为；做不到就阻断，不退回公开TCP或宽权限。

首profile同一service_id只允许一个活跃provider；同连接重复注册完全相同descriptor返回原instance，descriptor改变拒绝；其他连接抢占已有service返回already_registered，不覆盖。原连接断开释放后，新注册取得新instance。此profile只允许capture服务，不宣称多实例负载均衡或通用注册生态。

测试控制器在私有临时目录生成每次运行的接入配置与随机256bit凭证；bootstrap reader将凭证送入Hello，凭证不得出现在命令行、日志和收据。broker侧独立policy把凭证绑定到principal/角色/允许service，不相信body自报app_id/principal。provider只可注册 `auto.capture.inbox`，caller只可发现/调用该服务；第二个无权限caller用于反例。provider回包只能完成本连接持有的route。

这是受控单用户实验profile，不提供真实app安装身份认证、跨用户授权、网络安全或同用户任意恶意代码隔离。独立进程不等于沙箱。Linux UDS、多用户/分布式发现和系统常驻daemon后续另验。

## 4. 有限wire与调用状态

byte-mode管道；`u32 LE payload_len + UTF-8 JSON`，长度是payload字节数，不含4字节头。必须先检查长度再分配；支持拆帧/粘帧和部分写，写操作串行化，读写/队列均有截止和容量。零长度为invalid_frame，超上限为resource_exhausted；坏UTF-8/JSON、重复键、未知字段、数值强转和未知操作不得被忽略。

协议版本1、codec `json-f01/1`、接口版本1分别协商；没有共同profile在业务执行前拒绝。DTO只使用object、有限array、string、bool和u32；u32不接受float/负数/溢出。byte/宽整数/任意动态Atom、closure/Value/指针未获支持时明确拒绝，不声称实现完整Atom/Batom或Schema DSL。未知schema拒绝，不建立通用codegen。

消息族：Hello/Welcome、Register/Registered、Discover/Discovered、Call/Reply、Error。Call至少带request_id、trace_id、ServiceRef、method、schema_id、timeout_ms、body；broker添加可信caller principal和私有route_id后转发；provider不能任意指定其他caller/连接的回包目标。request_id只关联一次尝试，operation_id是capture领域去重键，不能混用。

截止使用各进程本地单调钟；broker从接到完整Call开始计时，转发剩余预算，不能依赖跨进程wall-clock相同。未完成frame/Hello有独立截止；provider从收到调用开始按剩余预算执行/接纳，不让超时队列产生新写入。

已进入SQLite事务的请求不承诺被deadline撤销；caller超时后须按may_have_run处理。无法提取有效request_id的坏/残frame以连接终止和结构化本地错误取证；完整可关联请求则返回关联Error。不能为了发送错误无限等一个不读的对端。

| 状态 | 确定语义 |
|---|---|
| invalid_frame / schema_mismatch / unsupported_version | 输入/profile拒绝；未调用领域handler |
| permission_denied / service_not_found / stale_instance | 授权/发现/实例拒绝；不自动重路由，不修改DB |
| resource_exhausted / storage_error | 分别是限额与存储失败；若已提交不能改报成确定未执行 |
| deadline_exceeded / disconnected | 带 `execution=not_dispatched` 或 `may_have_run`；只有能证明未进入转发才用前者 |
| domain_error | provider对已验证请求的领域拒绝，包含具体code |
| success + committed receipt | capture事务已提交；不只是broker收到了消息 |

broker进入转发阶段即保守认定may_have_run；收到部分结果/断线不能承诺没有副作用。超时后移除活动route，晚到reply不得复用到下一request。相同连接复用活动request_id明确拒绝。F1不自动重放mutation；显式恢复只能查询receipt或以同一operation_id/同一payload重试。

## 5. 首个服务：capture.inbox/1

`service_id=auto.capture.inbox`；接口 `capture.inbox/1`；只在实验注册表可见。

- `capture`：输入operation_id、text、可选title/source_uri；text至少1字节，保留原Unicode/换行，不自动trim/规范化。source_uri仅作字符串元数据保存，服务不访问URI或任意文件路径。
- `receipt`：按operation_id查询当前可信principal自己的结果，返回`committed`和原capture_id/内容/摘要，或`not_observed`。not_observed不能证明某个尚在执行的请求永不提交。

可信principal+operation_id为唯一键；以按字段/长度明确编码的原始UTF-8内容计算payload digest，省略可选字段和显式空字符串的语义由T-01冻结并写golden。相同key/payload返回同capture_id；相同key不同payload返回operation_conflict，无新增/覆盖；不同principal不能读对方receipt。

SQLite由单个service持有专用目录，启动时取得整个服务生命周期的OS文件锁，第二writer在注册前拒绝；不用“超时后无锁继续写”。note、digest、receipt在同一事务提交，成功之后才回复；服务重启仍保留，broker不持久化业务receipt。SQL事务模式、同步级别和schema migration初版在T-01冻结；损坏/只读/磁盘错误不静默重建为空库。

可重试只保证本实验数据库中按key的一次逻辑插入，不推广为任意外部副作用exactly-once。kill-before-commit、commit-after-before-reply、并发相同key与冲突key是强制反例；“只看两个返回值相同”不能证明没有重复写。

## 6. profile预算与生命周期

以下为本草案建议的首验限额；不是永久语言/协议上限，实施确认后不可为通过测试静默放宽。

| 项目 | 首验profile与超限 |
|---|---|
| 单frame | payload最多65536 bytes；头上超限在分配/反序列化前拒绝；JSON容器深度最多16，深度超限按resource分类 |
| 字段 | text最多16384 UTF-8 bytes，title最多256，source_uri最多2048；IDs固定128bit文本表示；单descriptor最多4096 bytes |
| 服务与连接 | 本profile最多1个活跃capture注册、8个已认证连接；每连接最多8个在途call，全局最多32个，provider等待队列最多16；满时明确拒绝/有界等待，不无界spawn |
| 时间 | Hello/完整frame等待最多2s；call默认2s，支持1..5000ms；有写压力时write同样有界；关闭/清理最多2s，不能只停caller而遗留IO任务 |
| 收件箱 | 最多1024条逻辑capture，已有key重试/查询在满时仍可用；新key拒绝。SQLite主库上限32MiB；journal/临时物理占用单报，不冒称此限制覆盖全部磁盘 |
| 测试/展示 | 单case运行20s，总运行最多300s，build另计；每进程stdout/stderr各最多1MiB，超限为infra/resource失败；测试用独立路径/pipe名，不清理用户数据 |

报告50条1KiB文本、两个caller各25个不同操作及重复key负载的p50/p95、CPU/内存/磁盘和错误分布；性能只作基线，不宣称比MCP/ROS2快。T-01验证内存/清理策略可行；不以仅有wall timeout代替工作队列与frame边界。

测试/演示控制器负责自己启动的3个进程和IO读者，复用既有Job Object containment机制经验：先受管再运行，失败不裸跑；不能直接依赖ac-core导致拉入Cranelift。先查可复用独立helper；当前既有私有helper与整桌面smoke不能直接作为依赖，必要的最小测试support须注明来源、局限并加入同等清理反例。它不是新通用进程管理框架。运行终止后PID、pipe、文件锁、reader/worker任务均可核对；超时报告与真正回收分开。

## 7. 与拆分的边界与后续

本轮只新增auto-os实验workspace、fixtures、验证/展示脚本和设计/计划附件。禁止修改auto-lang/auto-ui/auto-man、现有TaskRegistry/Value/AST、UI native/VTree/RenderQueue、apps.manifest、现有app源码/数据库、AI daemon、系统安装或源码配置解析。

三仓拆分、796/797/798不作为本计划前置；仅只读参考公开意图。后续Auto binding消费语言SDK，Notes/Launcher adapter按真实领域合同接入；接线时核查版本和身份，不能以Rust样板称Auto开发入口已经支持。短调用deadline不替代F2的任务取消、事件、流背压；完整DevTools/AutoLens和ROS2 bridge各按后续Plan推进。机器人算法本轮排除。

## 8. 依据与未决技术点

- 本地取材/内容指纹见PLAN-049附件；auto-os缺少Spec总览和通用通信模块，已有app launch/state-files只作边界参照。Notes子模块未见可读docs，本轮不猜其当前存储协议。
- [Tokio ServerOptions](https://docs.rs/tokio/latest/tokio/net/windows/named_pipe/struct.ServerOptions.html)提供remote-client拒绝/首实例选项；[Microsoft管道安全文档](https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights)说明默认DACL仍含Everyone/匿名读授权，所以必须验证显式DACL。本轮仅核对文档，未运行平台代码；T-01锁定实际版本。
- T-01拥有一次有界全路径探针：3进程一条capture/receipt、明确DACL/坏token拒绝、事务重启与受管退出；形成decision文档，冻结字段/golden/锁版本/SQL设置/预算实现。不能成立就按具体反例回规划，不直接切HTTP、删持久性或降级成同进程mock。
