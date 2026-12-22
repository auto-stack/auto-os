# Spark 窗口层共用验证与回执

[入口](../../../scripts/verify_spark_windows.py) 在隔离目录里为每个入口 × 窗口模式跑一格，交出可核对的回执；[场景](../../../scripts/spark_windows/scenes.json)登记五款首发的采用版来源、工程目录与兄弟依赖，[探针](../../../scripts/spark_window_probes.py)在真窗内驱动产品并给出自己的业务结论，[专测](../../../scripts/tests/test_verify_spark_windows.py)用替身客户端覆盖通过与拒绝路径。本案只固定验证入口与回执，不改安装包准入，也不替代 [Linux 应用清单](m35-linux-product-inventory.md)及其台账。

## 格位与模式

一格是同一入口在同一采用提交、同一隔离会话下的一次运行。模式固定四种：`av-independent`、`av-rq`、`a2r-independent`、`a2r-rq`。AV 用 `auto run -r av` 加 `--av-window`，RQ 客户端按驱动把端点指向私有管道；A2R 用 `emit-aunix-a2r-app` 的发射、编译、`finalize`、`verify`、`launch-dev`。RQ 宿主统一为 `auto-ui-tool rqhost --pipe`。工具调用产品现有入口，不复制应用逻辑。

每格使用私有 Xvfb 显示、独立的 HOME 与 XDG 目录、私有 TMPDIR 和位于短路径的私有 XDG_RUNTIME_DIR。Unix 套接字名上限 108 字节，运行时目录不得放进格位目录。显示号从 110 起取空闲值，不接入用户桌面。RUSTUP_HOME 与 CARGO_HOME 指向用户安装的工具链：隔离的 HOME 没有 rustup 默认工具链。

## 回执

`auto-os/spark-window-receipt/1` 每格一份，字段固定。

- **身份**　入口、模式、清单登记的承诺场景、产品仓名与 40 位采用提交、三个工具的 SHA-256（`auto`、`auto-ui-tool`、`emit-aunix-a2r-app`）、平台、以及 A2R 格的包身份（ELF、源码、清单、凭据四个摘要）。身份摘要覆盖这些字段；`check` 先重算再信任。
- **阶段**　`emit`、`compile`、`load`、`launch`、`window`、`interact`、`exit`、`cleanup` 各记 `pass`、`fail`、`未验` 或 `不适用`。AV 格的发射与编译为 `不适用`；A2R 格的发射或编译失败时记 `fail` 且不启动，回执照常产出。
- **装载**　窗口归属进程与客户端进程各自的可执行文件路径、ELF 机器类型和内容摘要，以及各自的期望摘要。独立窗由客户端镜像拥有窗口；RQ 窗由宿主合成器拥有，客户端镜像另记。A2R 格的客户端镜像必须位于封装目录内并等于凭据中的 ELF 摘要。
- **窗口**　首帧毫秒数与归属窗口列表。窗口按 `_NET_WM_PID` 归入本次进程树；无法归属的窗口不计首帧。
- **宿主**　RQ 格记录宿主是否实际在服务、是否采纳、是否报出首帧以及私有监听的路径、inode 与归属进程。采纳只认宿主日志的 `[rqhost] adopt` 或 A2R 客户端的“采纳 rqhost daemon”；AV 工具每次都打印的 `accepted request … op=run_ui` 不作证据。
- **退出**　`self`（自行退出且码为 0）、`stopped`（首帧后由工具终止，码为 0 或 -15）、`timeout`、`none`（未启动），连同返回码、是否超时、是否需要强杀。
- **回收**　残留进程、残留私有监听、无关监听是否保留。无关监听取运行前后的 TCP 监听集合与带路径的 Unix 监听：运行前存在的不得在运行后消失，运行中他人新增的不计。
- **业务**　`已验`、`失败` 或 `未验`，与它自己的证据。窗口层结果不写入业务列。

`interact` 只由探针填写。探针返回 `已验` 时必须带本次运行的身摘要、探针名与观测值，`check` 才接受 `interact: pass`；返回 `失败` 时记 `fail` 并保留观测；没有探针的格保持 `未验`。只有首帧的回执无论怎样改写都不能得到 `已验` 业务。

## 校验

`check` 逐份重算阶段事实并执行跨格规则，任何一条不满足即非零退出：身份摘要不符、阶段取值与事实不符、RQ 格无宿主记录、未采纳或宿主未服务却通过 `launch`、`已验` 业务缺自己的证据、结论与阶段不一致、通过却零执行、同根内工具摘要漂移、同一入口 × 模式 × 采用提交出现两份。没有回执的根视为零执行。

`negatives` 在真实封装材料上跑拒绝对照并各记一份观察：他人的发行凭据配本包、自洽的 x86_64 身份配 aarch64 ELF、封装后被改动的 ELF、指向无人服务端点的 RQ 客户端（同时保留一个无关监听）、以及只有首帧却声称业务已验的回执副本。

```bash
python3 -B -m unittest discover -s scripts/tests -p 'test_verify_spark_windows*.py'
python3 -B scripts/verify_spark_windows.py prepare   --out "$P/sources" --repo auto-launcher="$CLONE" --at auto-launcher=<rev>
python3 -B scripts/verify_spark_windows.py package   --entry 028-launcher --sources "$P/sources" --tools "$T" \
        --workspace "$UI" --target-dir "$P/a2r-target" --out "$P/packages"
python3 -B scripts/verify_spark_windows.py run       --root "$P/run" --entry 028-launcher --mode a2r-independent \
        --sources "$P/sources" --tools "$T" --package "$P/packages"
python3 -B scripts/verify_spark_windows.py check     --root "$P/run"
python3 -B scripts/verify_spark_windows.py render    --root "$P/run" --ledger docs/reports/plan-105-spark-ledger.json
python3 -B scripts/verify_spark_windows.py negatives --root "$P/run" --entry 028-launcher --sources "$P/sources" \
        --tools "$T" --package "$P/packages" --other-release "$P/packages/os-config.release.json"
```

`prepare` 用 `git archive` 导出采用提交，不构建、不改任何检出，并登记 `SOURCES.json`。`package` 是测试前构建：发射、离线重解析、`cargo build --locked --offline`（开发配置）、去调试信息、`finalize`、`verify`，记录命令、返回码、耗时、锁文件增量审计与全部身份；声明的原生侧车从同一采用版源码构建后以只读方式装进包的 `lib/`，随包再过一次 `verify`。运行前工具再核侧车摘要。`--env KEY=VALUE` 为格位补充输入并记入回执，例如把 `AUTO_LANG_ROOT` 指向固定提交的导出，避免后端把 `auto-lang` 与 `auto-web` 解析到两棵不同的树而在 `links` 上冲突。

校验只拒绝不合规的回执，不证明任何结果；通过与否以所引证据为准。
