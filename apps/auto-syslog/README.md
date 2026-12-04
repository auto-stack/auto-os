# 039-syslog（系统日志 / System Log）

桌面常驻**系统日志查看器**（PLAN-042）：宿主 syslog 环
（auto-lang `crates/auto-lang/src/ui/syslog.rs`，cap 1000 FIFO）的实时
tail 视图。普通注册表虚拟窗（非 overlay 槽）；窗开 = 宿主 ServiceTick
注入泵 ≥500ms 一拍全量快照下行，窗关 = 泵零扫描零注入。

## 三层采集（宿主侧）

1. **log crate trap**（`HostLogger`，desktop host boot 安装）：error/warn/info
   入环，source=`host`；
2. **诊断家族双写**（`syslog!` 宏）：renderer/back_provision/shell-pack 等
   eprintln 载重站点——环 + stderr 文件双层（归档层不退役）；
3. **App `log` 动词**（协议 v1.9，`log␟level␟text`）：任意注册表 app 上行，
   source = 发件方 registry_id（notify_source 分段归因）。

## 运行

```sh
# 桌面轨（注册表可见「系统日志」，launch 开窗；PLAN-876 起入口在 auto-os）
cd <auto-os> && cargo build -p os-desktop --bin ui-desktop
target/debug/ui-desktop.exe --apps-dir <auto-os>/apps

# vue 调试轨（独立模式，mock 数据自证）
cd apps/039-syslog && auto run
```

## 消费契约

- 注入面：`__syslog_seq/__syslog_time/__syslog_level/__syslog_source/__syslog_msg`
  平行字符串列表（宿主 `write_state_vec`；time 已预格式化 HH:MM:SS）+
  注入后宿主显式 `call_handler("Rebuild")`（宿主写状态不触发 handler，
  launcher RebuildNotes 同规）。
- app 侧：单组件（store 子组件 vue TS 生成损坏——launcher 约束同款），
  行重建/级别×关键字过滤/暂停积压计数全在 `.Rebuild` 状态法 handler。

## 测试

```sh
cd tests && python desktop_mcp.py   # VM 轨 MCP 冒烟（注入→Rebuild→过滤断言）
python -m unittest tests/ace_acceptance.py -v   # ACE 验收（PLAN-064 / B-A09）
```

## 主题（auto-os/PLAN-057 接入）

本应用已接入 AutoUI **官方主题包**正式消费面（2026-11-04，PLAN-057 T-03）：

- `vendor/themes` 为 UI 管理渠道发布的固定版本快照（`themes` 0.2.0，内容
  digest `9fa07742dc68aa5377ae06cb2d966386002063f184c515b6c5dddf8a6bef838e`），
  经 `pac.at` `dep themes` 消费；快照不可二次编辑、非第二权威源。
- 主合同（宿主策略/通知/持久化/拒绝语义）在 **auto-os/PLAN-057**
  （`docs/plans/057-desktop-utilities-theme-adoption.md` 与其 canonical
  specs）：pac 无显式 `theme` 键 = **follow 宿主**（本应用即 OS 桌面常驻
  诊断窗，宿主跟随为天然主语义）；`src/front/app.at`
  `design { theme: "Auto", mode: "light" }` 为独立 `auto run` 的静态浅色
  默认腿（原无 dark_mode 位/明暗切换；`use themes.themes: Auto` 注册收集
  链——C-11 合同）。
- 级别警示色（amber/红系固定类）为日志语义着色豁免，不随主题映射；
  暂停/筛选/尾随/宿主注入等业务面不受换肤影响。
