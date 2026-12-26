# PLAN-117 · 首轮返修与 Linux 复验

2026-12-26。按 主检出的 [PLAN-117](../plans/117-desktop-ux-01-window-regression.md) r2 与首次复审（可由 `git show d87ec01:docs/reviews/plan-117-review.md` 读取，专树保留原计划快照） 回到 T-02～04。本记录属于 work。Windows x64 125% 和 175% 按用户要求暂缓，T-05 独立复审和 T-06 合入另行进行。

## 身份和复现环境

- 在原工作组 `/home/zpm/autostack/.wt/os-117`，AutoOS `plan-117-dev` 从 `236d649` 到 `96e0bf20eca2c7ed29dc93d52185d179bf41cd8a`（产品与轨迹），AutoUI `os-117-dev` 从 `49c1407e` 到 `92f2414c`（输出）和 `69276db65abf2f17d95c2a81440b31d693fb5ed5`（宿主、配置与同源编译包）。没有改应用、语言仓、组合 gitlink 或锁文件。26 个递归 gitlink 与复审逐一相同。AutoOS 的 25 个顶层应用来源全校验通过，29 个 active repo 均有 pac.at。
- `P=/home/zpm/autostack/plan-artifacts/plan-117`，本轮 `Q=$P/repair-01`。原始记录不改写。原候选另存于 Q/pre-fix。本轮 Q/inputs 和 pins 对照 P/review-01。依赖均固定为组内真实检出，根环境变量指向组内。以下为其余仓的完整提交。

- `auto-down` · `ec81459e1beb996235032d3f077124276cb858ab`
- `auto-get` · `0b49579e97f08d701b1271f3b40519bd17c5209c`
- `auto-jade` · `acf9780bd427dfb47a1fc849935574c0ce2ac2b7`
- `auto-lang` · `9f5d791fd376bc279acd7a9b56ce62fc7d9faf3c`
- `auto-lookup` · `536787cb1b5a82cd1d801b20361c61be415e33be`
- `auto-man` · `599270eb59ebb91496cabc829ef39daa451a41d1`
- `auto-musk` · `54e9b1689058a704fce691631739361c4067884f`
- `auto-parser` · `1f0973b43a43837f3229ef71b751ac5a1a14ff1c`
- `auto-web` · `f5ea2536d59ec9147fb449eab28cabcbab81c5ae`

复用同组已制备的 AutoMan CLI。增量 debug 工具、宿主与签录按[原命令](plan-117.md#构建与复验入口)执行。中间版 A、A2 的候选见下表，签录源为 `$P/target/debug/ace-candidate.json`。

| 文件 | BLAKE3 | SHA-256 |
|---|---|---|
| `auto-ui-tool` | `9b772ec2b7dfcac3511a46559ddaa11c3165d927ae0ab45aa6667f6e7a091f4b` | `356600aacea9d00f851bcb3b601394f2f1f69964c61018f52016d8aa1780ee8b` |
| `ui-desktop` | `06880481007ea00c581d2cebb8f3f7d820a6df336545c0ae89872c61f600a69d` | `50d6d3398878fa50ac62a5a7eeaa2eb744459819d9c72edc5ea72e3a662133d8` |
| `auto` | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

## 回归范围与耗时

Spark Linux aarch64，普通 dev/test，增量开，离线锁定依赖。预备阶段和每日执行分离。沿用 P/generator.log 标识的同组生成器，`--exact rust_ui::tests::regen_shell_pack --ignored --nocapture`，再 `--exact rust_ui::tests::test_shell_pack_lib_freshness --nocapture`。每次各 1/1，过滤 288。未在 auto-lang 执行 cargo test 或 docs_gen。

| 预备阶段 | 初次秒 | 菜单修订后秒 |
|---|---:|---:|
| Auto 源生成 / 对拍 | 1.685 / 1.592 | 1.668 / 1.551 |
| Linux 输出状态机 rustc --test | 0.250 | 0.216 |
| AutoUI 工具 / AutoOS 宿主 / 签录 | 57.086 / 30.436 / 27.789 | 28.825 / 18.134 / 27.607 |
| AutoUI 与 shell-pack 共同 --no-run / AutoOS --no-run | 未执行 | 51.847 / 8.769 |

首次生成后检查到 Pointer 布局把首个子件当锚，虽同源却会丢失菜单内容。补零尺寸锚、根左键释放和外点双击隔离，再同源生成、签录。准备前先检查全机占用，初次无需等待，修订后等待 249.279 s（15:27:50.570～15:31:59.850，lang-1476 归档及 nextest、ui-293、PLAN-126 编译），执行前再等 42.802 s（15:34:18.790～15:35:01.592，ui-293 选区测试、lang-1481 编译）。测试时未触发构建。临时编辑命令一次 heredoc 缺换行、一次替换命中数保护拒绝，均在写入前停止，不属测试。

Q/runner.py 读取两份 --no-run 输出，`--list` 后逐项 `--exact <完整 ID> --test-threads=1`。AutoUI 选 desktop_host、shell_projection、desktop_config、desktop_protocol 的 shell_client、native_projector、rqhost，编译包全选。OS 选 p064、p113、p117。图形状态机用 `rustc --edition=2024 --test crates/patches/iced_wgpu/src/window/desktop_output.rs -o "$Q/output-test"` 预制。Python 在 scripts/tests 逐项 `python3 -B -m unittest -v <ID>`。体检自测用 `bash scripts/check-app-submodules.sh --self-test`。隔离 HOME，XDG_RUNTIME_DIR=$P/r，去除 DISPLAY、WAYLAND_DISPLAY、AUTO_OS_ROOT。Q/cases-A.json、union-A.log 保留原始计时。发现、执行和总耗时单位为秒，清理已含在单进程墙时内，未单独拆计。

| 范围 | 运行 / 发现 | 发现 | 执行含清理 | 总计 |
|---|---|---:|---:|---:|
| AutoUI runtime | 118 / 1664 | 0.014868 | 3.503737 | 3.518606 |
| shell-pack | 14 / 14 | 0.005881 | 0.102842 | 0.108724 |
| ui-desktop | 18 / 50 | 0.004379 | 0.085488 | 0.089868 |
| 输出状态机 | 4 / 4 | 0.001807 | 0.006292 | 0.008100 |
| test_desktop_ux_01 | 9 / 9 | 0.009506 | 0.641197 | 0.650704 |
| test_app_links | 12 / 12 | 0.011772 | 1.377234 | 1.389007 |
| test_desktop_launcher | 16 / 16，15 项只验 Bash | 0.003378 | 1.616237 | 1.619615 |
| 子模块检测器 | 1 / 1 | 0.000001 | 0.034858 | 0.034859 |

192 个 ID，177 全过、15 个含 PowerShell 的 ID 因无 pwsh 跳过相关子例，失败 0。联合 7.422035 s，含 Python 启停 7.466 s。保留首轮 16 项并新增 24 项，以下 40 项每项通过且 ≤10.000 秒。每项耗时含建夹具、子进程和清理。真实应用首启生成及业务走查另计。

| 完整 ID | 断言 | 秒 |
|---|---|---:|
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::cancelled_input_does_not_spill_into_the_next_workspace` | 原用例仅测鼠标释放与迟到的组合输入 | 0.004998 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_records_are_exact_and_slots_are_not_app_ids` | 合法动词按槽位解析，拒绝多余参数、零值及旧记录 | 0.008796 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_switch_keeps_ids_and_has_no_phantom_desktop` | 相邻区边界与露桌不生成普通区 | 0.006525 |
| `tests::desktop_interactions::move_menu_uses_window_slot_for_both_pinned_and_running_icons` | 固定和运行图标共用真实槽位且菜单仅出现一次 | 0.009127 |
| `tests::desktop_interactions::notification_outside_press_releases_the_panel_only_once` | 外点关闭通知只发一次命令 | 0.005346 |
| `tests::desktop_interactions::running_icons_stay_next_to_workspace_controls_without_overlap` | 双图标间距 ≥44 px，逐一点击命中不同槽位 | 0.005563 |
| `tests::desktop_interactions::switcher_distinguishes_card_space_row_edge_and_outside_press` | 卡片内空白保留、行尾命中、边角取消 | 0.012288 |
| `tests::desktop_interactions::switcher_highlight_tracks_pick_click_and_escape` | 预选、前进、点击、确认与取消的强调色和命令 | 0.006958 |
| `tests::desktop_interactions::workspace_add_reprojects_without_following_and_escape_releases_chrome` | 加区不跟随，投影切区并由 Esc 释放菜单 | 0.010495 |
| `ace_host::tests::p117_shared_candidate_checks_running_host_and_shell_tool_before_launch` | 真实宿主和工具摘要检查，替换任一即拒绝 | 0.006424 |
| `tests::p117_window_modes_preserve_defaults_and_refuse_conflicts` | 验证默认模式、共享窗、独立窗与冲突 | 0.002818 |
| `test_desktop_ux_01.Assembly.test_nested_and_external_entries_cannot_be_masked_by_extra_folders` | 真实本地子模块、外部缺项、坏清单不误判 | 0.245783 |
| `test_desktop_ux_01.HostTrace.test_empty_desk_and_reopen` | 空区无接收者，拒绝已退代次 | 0.041349 |
| `test_desktop_ux_01.HostTrace.test_panel_mru_and_single_focus` | 拒绝焦点、MRU 或面板与可见性不一致 | 0.055041 |
| `test_desktop_ux_01.HostTrace.test_same_count_switch_and_round_trip` | 等窗数跨区往返，拒绝旧投影及串键 | 0.048119 |
| `test_desktop_launcher.DesktopLauncher.test_bash_shared_windows_candidate_and_vue_conflict` | Bash 候选直启、显式 RQHost 和 Vue 冲突退出 | 0.138193 |
| `ui::desktop_config::tests::legacy_migration_requires_absent_file_and_cold_start` | 真缺席才迁移，读取失败不改旧值 | 0.025871 |
| `ui::desktop_config::tests::reload_accepts_legacy_single_value_and_two_explicit_slots` | 外写单值、双槽均能生效 | 0.008563 |
| `ui::desktop_config::tests::reload_and_save_reject_damaged_config_then_recover` | 非法字节、截断、空文件拒写并能恢复 | 0.012674 |
| `ui::desktop_config::tests::reload_empty_slot_keeps_active_image_both_ways_without_seeding` | 双向切换空槽保持活跃图且不播种 | 0.012162 |
| `ui::desktop_config::tests::wallpaper_pick_merges_only_active_slot_and_survives_restart` | 重读外写，只改生效槽和活跃值，重启保留 | 0.021527 |
| `ui::desktop_protocol::shell_client::tests::shell_theme_preserves_last_color_until_config_recovers` | 坏配置保留壳颜色，恢复后重读 | 0.019254 |
| `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::picker_filters_unavailable_files_and_preserves_configured_order` | 候选去重、过滤无效值，保留当前图和默认图 | 0.008631 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::desktop_shortcuts_rearm_in_either_release_order_without_repeating` | D/N 两种松序和失焦，按住不重复 | 0.008547 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::key_ownership_does_not_revive_after_focus_or_panel_round_trip` | 焦点或面板往返不复活旧按压 | 0.006949 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::key_press_owns_repeats_and_release_across_switch_empty_and_close` | F6、退格、空区、重开与正常按放的目标 | 0.008629 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::plain_text_and_modified_keys_keep_their_original_wire_channel` | 字符与 Ctrl 组合保持原通道 | 0.005365 |
| `tests::desktop_interactions::desktop_blank_menu_handles_escape_outside_click_and_wallpaper_pick` | 空白右键锚、Esc、外点吞掉、壁纸动词 | 0.007896 |
| `tests::desktop_interactions::desktop_icon_menu_handles_escape_outside_click_and_wallpaper_pick` | 图标菜单、外点不凑成双击、壁纸动词 | 0.006629 |
| `tests::desktop_interactions::desktop_double_click_activates_the_hit_icon_once` | 双击命中项只启动一次 | 0.005737 |
| `tests::desktop_interactions::desktop_selection_survives_release_moves_and_clears_on_blank` | 编译面按下、释放、移动选中与空白清除 | 0.005140 |
| `tests::creation_and_non_surface_failures_are_terminal_without_retry` | 创建错误与非 InvalidSurface 配置失败禁止重试 | 0.001528 |
| `tests::invalid_surface_released_before_single_retry_and_only_replacement_presents` | 先释放旧面，仅重建一次，只呈现新面 | 0.000940 |
| `tests::persistent_failure_rejects_frames_and_redraws_until_session_end` | 连续失败禁止取帧，退出后解除锁存 | 0.001346 |
| `tests::resize_requires_new_configuration_and_zero_extent_waits` | 零尺寸等待，调整失败拒绝呈现 | 0.002433 |
| `test_desktop_ux_01.HostTrace.test_existing_window_activation_commits_only_final_focus` | 拒绝跨区已有窗激活的中间获焦 | 0.050184 |
| `test_desktop_ux_01.HostTrace.test_empty_press_requires_hidden_windows_and_matching_drop` | 仅有隐藏窗的空区按下成立，转区松键须丢弃 | 0.051564 |
| `test_desktop_ux_01.HostTrace.test_key_pair_and_cross_workspace_release` | 同窗按放配对，拒绝跨窗松键 | 0.050837 |
| `test_desktop_ux_01.HostTrace.test_menu_shortcut_and_focus_cancellation` | 菜单期间不投应用，焦点丢失后释放失效 | 0.049112 |
| `test_desktop_ux_01.HostTrace.test_picker_restores_entry_mode` | 两种返回归属，拒绝错误恢复 | 0.048956 |


## 壁纸选择面首败与最终版

A2 普通区点击图标菜单“更换壁纸…”后，runA.log 8023、8026 行先开后关。按下保持 655 ms，Pressed.png 有选择面，松手后的 Released.png 已消失。同轮 290 次状态和 534 条输入虽满足 105 个往返及返回归属检查（0.044 s），单靠布尔序列无法证明面板可留在屏上。首次根因是外点区域收到打开菜单那次按压的释放。最终版改用要求自身按放配对的 Iced 按钮，内部卡片拦住自身按下。新增 Iced Simulator 直接对实际选择面注入孤立释放、内部点击和新外点，只能收到一次内部事件和一次关闭。实机另查松手后画面。

AutoUI 最终提交 `fdd54c16e85ed65a782c21d6d50a574805138120`。AutoOS 产品仍为 `96e0bf2`。此次只改宿主选择层及其测试，复用刚才的编译 Shell 生成和同源对拍。A3 及后续只用这一版，Q/candidate.json 为其身份，A、A2 的旧清单在 Q/prep2。A3、B 与首次重开轮日志在 Q/A3，两个独立对照目录见后文。

| 文件 | BLAKE3 | SHA-256 |
|---|---|---|
| `auto-ui-tool` | `344ba69c02840a5c6b694493e633e25f5d37cad55fb213ce2129a07df1e5c9dd` | `13f7dd86dd38709407cf877e28fd9456358a8ceeba8a7d1cad5df56953634f89` |
| `ui-desktop` | `5b4cc57c46153b4764263c286aebc6187714705bfc840d8d9e2466c68c8ec210` | `d03164411c0719036d347d30cd23c6ce51e9397b9c86ed8199b78aaabc77c6c0` |
| `auto` | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

最终联合前等待 ui-294 的 auto-lsp m5_session 4.096 s，正式执行前无需等待。制备输出测试 0.210 s、工具 22.757 s、宿主 13.300 s、签录 27.679 s、UI 与 shell-pack 共同 31.169 s、OS 7.890 s。沿用上节命令和范围，发现和过滤总数仅 UI runtime 增一项。193 个 ID，178 完整通过，15 个 Bash 通过且跳过 PowerShell 子例。联合 7.980766 s，含进程启动和收尾 8.025 s，失败 0。表中清理包含在执行时间。Q/cases-B.json 和 union-B.log 对应下表。

| 范围 | 运行 / 发现 | 发现 | 执行含清理 | 总计 |
|---|---|---:|---:|---:|
| `auto_ui_runtime-5263b716e3f1147d` | 119 / 1665 | 0.014303 | 4.041476 | 4.055781 |
| `shell_pack-a0ea955c248dbeea` | 14 / 14 | 0.005229 | 0.109854 | 0.115085 |
| `ui_desktop-34a46ac1e5c80869` | 18 / 50 | 0.004383 | 0.073205 | 0.077590 |
| `output` | 4 / 4 | 0.001840 | 0.005381 | 0.007222 |
| `test_desktop_ux_01` | 9 / 9 | 0.010319 | 0.657877 | 0.668196 |
| `test_app_links` | 12 / 12 | 0.001291 | 1.387641 | 1.388934 |
| `test_desktop_launcher` | 16 / 16 | 0.004729 | 1.626076 | 1.630806 |
| `submodule-self` | 1 / 1 | 0.000000 | 0.034463 | 0.034464 |

本计划新增用例最终版的逐项复跑均通过，含初轮 16 项和返修 25 项。各项均满足 10 秒门限，按前述 profile 与命令计入启动、执行和清理。

| 完整 ID | 断言 | 秒 |
|---|---|---:|
| `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::picker_ignores_opening_release_and_requires_a_fresh_outside_click` | 控件忽略触发菜单的松手，下一次完整外点关闭 | 0.582482 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::cancelled_input_does_not_spill_into_the_next_workspace` | 原用例仅测鼠标释放与迟到的组合输入 | 0.006943 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_records_are_exact_and_slots_are_not_app_ids` | 合法动词按槽位解析，拒绝多余参数、零值及旧记录 | 0.005781 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_switch_keeps_ids_and_has_no_phantom_desktop` | 相邻区边界与露桌不生成普通区 | 0.007720 |
| `tests::desktop_interactions::move_menu_uses_window_slot_for_both_pinned_and_running_icons` | 固定和运行图标共用真实槽位且菜单仅出现一次 | 0.010944 |
| `tests::desktop_interactions::notification_outside_press_releases_the_panel_only_once` | 外点关闭通知只发一次命令 | 0.005818 |
| `tests::desktop_interactions::running_icons_stay_next_to_workspace_controls_without_overlap` | 双图标间距 ≥44 px，逐一点击命中不同槽位 | 0.007331 |
| `tests::desktop_interactions::switcher_distinguishes_card_space_row_edge_and_outside_press` | 卡片内空白保留、行尾命中、边角取消 | 0.008186 |
| `tests::desktop_interactions::switcher_highlight_tracks_pick_click_and_escape` | 预选、前进、点击、确认与取消的强调色和命令 | 0.006563 |
| `tests::desktop_interactions::workspace_add_reprojects_without_following_and_escape_releases_chrome` | 加区不跟随，投影切区并由 Esc 释放菜单 | 0.018450 |
| `ace_host::tests::p117_shared_candidate_checks_running_host_and_shell_tool_before_launch` | 真实宿主和工具摘要检查，替换任一即拒绝 | 0.005709 |
| `tests::p117_window_modes_preserve_defaults_and_refuse_conflicts` | 验证默认模式、共享窗、独立窗与冲突 | 0.002735 |
| `test_desktop_ux_01.Assembly.test_nested_and_external_entries_cannot_be_masked_by_extra_folders` | 真实本地子模块、外部缺项、坏清单不误判 | 0.259728 |
| `test_desktop_ux_01.HostTrace.test_empty_desk_and_reopen` | 空区无接收者，拒绝已退代次 | 0.051745 |
| `test_desktop_ux_01.HostTrace.test_panel_mru_and_single_focus` | 拒绝焦点、MRU 或面板与可见性不一致 | 0.036259 |
| `test_desktop_ux_01.HostTrace.test_same_count_switch_and_round_trip` | 等窗数跨区往返，拒绝旧投影及串键 | 0.049157 |
| `test_desktop_launcher.DesktopLauncher.test_bash_shared_windows_candidate_and_vue_conflict` | Bash 候选直启、显式 RQHost 和 Vue 冲突退出 | 0.105934 |
| `ui::desktop_config::tests::legacy_migration_requires_absent_file_and_cold_start` | 真缺席才迁移，读取失败不改旧值 | 0.025937 |
| `ui::desktop_config::tests::reload_accepts_legacy_single_value_and_two_explicit_slots` | 外写单值、双槽均能生效 | 0.009634 |
| `ui::desktop_config::tests::reload_and_save_reject_damaged_config_then_recover` | 非法字节、截断、空文件拒写并能恢复 | 0.014821 |
| `ui::desktop_config::tests::reload_empty_slot_keeps_active_image_both_ways_without_seeding` | 双向切换空槽保持活跃图且不播种 | 0.010230 |
| `ui::desktop_config::tests::wallpaper_pick_merges_only_active_slot_and_survives_restart` | 重读外写，只改生效槽和活跃值，重启保留 | 0.020141 |
| `ui::desktop_protocol::shell_client::tests::shell_theme_preserves_last_color_until_config_recovers` | 坏配置保留壳颜色，恢复后重读 | 0.014341 |
| `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::picker_filters_unavailable_files_and_preserves_configured_order` | 候选去重、过滤无效值，保留当前图和默认图 | 0.007470 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::desktop_shortcuts_rearm_in_either_release_order_without_repeating` | D/N 两种松序和失焦，按住不重复 | 0.008931 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::key_ownership_does_not_revive_after_focus_or_panel_round_trip` | 焦点或面板往返不复活旧按压 | 0.007381 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::key_press_owns_repeats_and_release_across_switch_empty_and_close` | F6、退格、空区、重开与正常按放的目标 | 0.005548 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::plain_text_and_modified_keys_keep_their_original_wire_channel` | 字符与 Ctrl 组合保持原通道 | 0.007275 |
| `tests::desktop_interactions::desktop_blank_menu_handles_escape_outside_click_and_wallpaper_pick` | 空白右键锚、Esc、外点吞掉、壁纸动词 | 0.007192 |
| `tests::desktop_interactions::desktop_icon_menu_handles_escape_outside_click_and_wallpaper_pick` | 图标菜单、外点不凑成双击、壁纸动词 | 0.007224 |
| `tests::desktop_interactions::desktop_double_click_activates_the_hit_icon_once` | 双击命中项只启动一次 | 0.006039 |
| `tests::desktop_interactions::desktop_selection_survives_release_moves_and_clears_on_blank` | 编译面按下、释放、移动选中与空白清除 | 0.005543 |
| `tests::creation_and_non_surface_failures_are_terminal_without_retry` | 创建错误与非 InvalidSurface 配置失败禁止重试 | 0.001077 |
| `tests::invalid_surface_released_before_single_retry_and_only_replacement_presents` | 先释放旧面，仅重建一次，只呈现新面 | 0.001532 |
| `tests::persistent_failure_rejects_frames_and_redraws_until_session_end` | 连续失败禁止取帧，退出后解除锁存 | 0.001397 |
| `tests::resize_requires_new_configuration_and_zero_extent_waits` | 零尺寸等待，调整失败拒绝呈现 | 0.001318 |
| `test_desktop_ux_01.HostTrace.test_existing_window_activation_commits_only_final_focus` | 拒绝跨区已有窗激活的中间获焦 | 0.052758 |
| `test_desktop_ux_01.HostTrace.test_empty_press_requires_hidden_windows_and_matching_drop` | 仅有隐藏窗的空区按下成立，转区松键须丢弃 | 0.057043 |
| `test_desktop_ux_01.HostTrace.test_key_pair_and_cross_workspace_release` | 同窗按放配对，拒绝跨窗松键 | 0.060273 |
| `test_desktop_ux_01.HostTrace.test_menu_shortcut_and_focus_cancellation` | 菜单期间不投应用，焦点丢失后释放失效 | 0.054337 |
| `test_desktop_ux_01.HostTrace.test_picker_restores_entry_mode` | 两种返回归属，拒绝错误恢复 | 0.036329 |

## 退出码分层取证

### 143 和显示服务中断

- 首轮 work 的 C（2471598）和 D（2488388）完整 SHA-256 与首次复审中“两次退出码 143 的调查”原表逐字相符。C 在约 255 秒仍有帧，D 第三个心跳后停写，两者都无 wait 状态或发送方。脚本只传 apps-dir，未启用需要同时给出 ace-launch 和 ace-evidence 的 90 秒探针。没有依据补写发送者。
- Q/termination.py 用 source scripts/desktop.sh 保留 desktop_main 的真实参数解析与子 shell，只用临时子进程替换最后的 desktop_program。监督进程 3267740 校验子进程关系后向模拟宿主 3267754 和驱动 3267753 定向发送 SIGTERM。两者均录得 SI_USER 和同一 si_pid，启动层 3267752 的 wait4 为 WTERMSIG 15，外层读取 WEXITSTATUS 143，独立 Python 驱动原始状态为 -15。含 strace 0.074 s，见 termination.trace。复审另有显式 exit 143 对照。不能仅凭 143 区分两者。
- A 用独立会话分别跟踪启动链与观察进程。宿主 3249314（进程组 3248950）、观察进程 3250822（组 3250805）。15:38:40.389 宿主报告 X connection broken，exit_group(1)，脚本 1。观察进程收 Xlib ConnectionClosedError，于 15:38:40.576 执行 exit_group(1)，外层执行会话却返回 **143**。独立性能驱动断管，退出 1。显示服务 3203933 的外层返回 0，第一轮尚未跟踪该进程的信号。两份信号记录均没有这两个目标收到 TERM 的证据。该轮已证明外层状态可与进程状态不同，也重现了显示断开导致多个进程同时中断，无法由此倒推 C、D 的终止来源。A 在 19.138 s 处中断的性能采样作废，保留 driver-replay.log、runA.log、watch-A.log、watch-A.trace、signal-A.log。
- 第二轮 A2 把自建 Xvfb、启动脚本和只读观察进程放在同一条 strace 链。初次用旧窗口 ID 0x200002 定位失败，0.083 s，未注入点击。按 list 的唯一窗口 0x400002 重跑。宿主 3288102 与观察进程 3288085 均 exit_group(0)，Launcher 0，WM_DELETE_WINDOW 后子进程回收。Xvfb 3287537 在宿主结束 40 秒后才收到由本轮脚本 3287530 主动发出的 SIGTERM。对应 kill 与 si_pid 可核验。此对照把计划内显示清理与运行中断分开。
- 复现时用 `strace -f --seccomp-bpf -tt -e trace=exit_group,wait4,kill,tgkill -e signal=SIGTERM,SIGHUP,SIGINT,SIGKILL,SIGABRT,SIGSEGV -o <专用目录>/signal-A.log bash <专用目录>/session.sh`，同时保存每个进程的 PID、PPID、PGID、SID、启动时间、wait 原值、外层返回码和显示服务退出点。历史 143 仍为 open。需外层会话管理端的终止记录或同症状下的 si_pid 才能继续定位，切勿将后续正常退出当作销账。

### 101 和输出配置

复审首次 B 的 first-runB.log 16～33 行显示 1600×1000，设备上限 8192，Surface::configure 报 Invalid surface。旧处理器记日志后继续取未配置的纹理，wgpu 27.0.1 的 wgpu_core.rs:3841 进入 handle_error_fatal，panic 后返回 101。wgpu-core 27.0.3 device/global.rs 将多种底层表面错误归为 InvalidSurface。首错细因无法由该消息区分，也没有证据认定是 1.25 倍、主题、驱动或跟踪器导致。

Linux 桌面配置时捕获验证、内部和内存错误。零尺寸保持等待，初建 InvalidSurface 释放旧面后最多重建一次。失败锁存，禁止取帧和错误重绘循环。宿主负责清理子进程并返回错误。四个状态机单测覆盖构建、单次恢复、持续失败、零尺寸和调整失败。实机超限对照验证真实配置错误的退出路径，不能等同于重现首次 InvalidSurface。

#### 最终候选的重开与对照

- A3 在 15:50:08 正常退出，观察进程亦完成。A3/bigBoot.log 用 `AUTO_VM_WINDOW=6600x220 WINIT_X11_SCALE_FACTOR=1.25` 创建 8250×275，超过 GB10 的 8192 上限。bigResize.log 用 1280×800 出首帧后以 XResizeWindow 改到 8250×275。两者都在配置处明确报错，退出 1，无 panic。signal-bigBoot.log 和 signal-bigResize.log 可核子进程回收。
- A3/restarts.log 的 R1、R2 为 1.25，均出首帧并正常关闭。**R3（3384447，1 倍，1280×800）在限内实际重现 Invalid surface**。A3/R3.log:17–32 显示释放重建一次后仍然失败，返回 `desktop output configuration failed`，退出 1。没有首帧，也没有取未配置的纹理或触发 101。不能算成功重开。已证实首错并非只出现在 1.25 倍。
- R4（3385516）在 30 秒检查点仍存活，未见设备就绪或首帧，15:52:59 报 X 连接断开，退出 1。承载 Xvfb 的外层会话 49410 此时返回 **143**，距 A3 主宿主退出约 171 秒。A3/signal-A.log 止于 15:52:56.783 的等待，未见约定的 finish-display 请求、对应信号或发送方。用户日志按 PID 查无记录。确认 Xvfb 3347432 已不在、套接字无监听后才清理本次残留的显示锁和套接字。原定该显示下的冷启动对照未执行，换独立会话补做。此处时间上的接近不足以证明 R3 的首错由显示服务中断引起。
- 将 Xvfb 和所有启动、观察、退出都放进同一短会话，以 EXIT trap 仅清理已核对 PID 的自建显示。Q/new-display/restarts.log 连续六次 1.25、1.25、1、1、1.25、1 均出首帧且正常退出。再换全新显示重放两次超限，接 1.25、1.25、1、1，Q/boundary-check/controls.log 两次预期退出 1，随后四次都成功，末次枚举 0 窗。此前的超限顺序不足以稳定触发首错。后十次成功不抵消原失败。
- 复验责任仍在 AutoUI Linux 的 iced_wgpu 与 AutoOS 验收环境。T-05 沿同序保留 wgpu 原始错误、显示服务生命周期与各层 wait，必要时对齐 Vulkan 驱动和外层调度端日志，逐次验首帧、退出与回收。T-06 前核对仍未定位的触发条件和发送者，见[开放台账](../plans/DEBTS.md#ace-desktop-interactions)。

## Linux 实机与回读

Spark 上真实 NVIDIA GB10 Vulkan、ACE 共享宿主和两个应用进程。隔离 Xvfb（:118、1920×1200×24、禁 TCP）与 XTest，非物理显示器、物理键盘或原生 Wayland。无真实拼音预编辑覆盖。每轮使用私有 HOME、XDG、存储、笔记数据与配置路径。A2/A3 仅复用本轮 Notes 后端工作目录和编译缓存，数据分离。冷启动生成、人工观察和进程等待不计入日常测试。可用 Q/A3/env.sh、xdriver.py、perf.py 和 driver-*.log 核对具体环境、按键与顺序。重放请新建相同隔离目录，先确认显示空闲并核对唯一窗口 ID，勿写原证据。

```bash
# 由原组 auto-os 执行。P、Q 为前述制品目录，所有根变量均指向同组检出。
export AUTO_OS_ACE_ENGINE=ace AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0
export AUTO_OS_UX_TRACE=1 AUTO_OS_RQ_TRACE=1 AUTO_OUTPROC_STDERR=1
# 每次启动前
bash scripts/check-app-submodules.sh
python3 -B scripts/verify-app-links.py
bash scripts/desktop.sh iced --shared-windows --candidate-dir "$P/target/debug"
# 在原始最终日志上复核，不依赖显示服务
time PYTHONPATH=scripts/tests python3 -B -c 'from test_desktop_ux_01 import check_trace; import sys; print(check_trace(sys.stdin,require_loops=2,require_inputs=["015-notes","011-calculator"],require=["move","switcher","restore","desktop","empty_input","reopen","key_pair","cross_release","empty_release","menu","menu_input","picker_return","picker_exposed","same_activation","cross_activation"]))' < "$Q/A3/runA.log"
```

### F-01、06、07 · 配置和桌面入口（T-03、04 / AC-04）

1. A3/runB.log 为 B（3373586），隔离文件与首次复审一致。手动深色，深槽为 `assets/icons_dark.png`，浅槽为 `assets/aunix/basalt-tide-wallpaper-v1.png`，两个绝对路径都在原树内。`dock_pinned="012-clock,014-weather"`，`notes_enabled=false`，无单值，旧存储含 `shell.dock.pinned=011-calculator`。初始文件 SHA-256 前缀 dea53c90。原子换入末尾追加 `printf '\n// bad-utf8 \377\n'` 的 344 字节副本，等 1.8 秒，upgrade/observed 与 bad 逐字节相等（1b67b76e）。截断同样不覆写，热删不补建。上次有效画面保持，恢复有效文件后热切继续生效。R2 的无旧键对照同样保留损坏原字节。迁移仅在确认冷启动缺席时允许。Q/new-display 的 Cold 使用旧键和缺席文件，核实固定项迁入、默认图正常。OldSingle 仅给旧单值并验证打开未改盘。
2. 双槽往返、浅槽空和深槽空两个方向、旧单值均复验。B 取 (900,145) 到 (1420,560) 无遮挡区域比对，深图 83f9950f8、浅图 4b19d11c0，切入空槽沿用上一张。B 显式点选 (610,840) 后只有当前深槽和活跃值改变，浅槽、固定项及便笺开关保持，末尾还原初始文件并 cmp。见 driver-config.log、driver-applied.log 及 upgrade/applied。
3. A3 普通区图标菜单 (77,202) 选择壁纸后松手仍见 WpNormal.png，Esc 返回槽 3。主动露桌后打开再外点仍露桌（WpTemp、WpExposed）。空白菜单 (918,305) 进入后按 (960,608) 关闭也回到入口状态。原生 Iced 选择面提供现用图、默认、双槽和已配置目录的 PNG/JPEG 缩略图，点选即时应用。未扩成完整轮播或另起 VM。
4. B 在 1.25 倍单击计算器、便笺、空白，CalcMark、NoteMark 的选中位置不同，ClearMark 恢复初始图标区。Cold 在 1 倍反向单击，PickNote 和 PickCalc 均有独立变化，Cold 与 Cleared 整图相同（dee4410f）。单击未启动应用，双击见下节。

### F-02～05 · 焦点、窗口和业务（T-02～04 / AC-01～03）

- A3 为最终 1 倍主走查。唯一可见顶层 0x400002，宿主 3347829。双击 (57,545) 打开便笺 3348111（槽 1 代 1，52,36,870,608），新建后 Ctrl+A 粘贴“甲乙”，End、Left 置光标。双击计算器 3355682（槽 2 代 1，90,74,392,530），2+3=5。Ctrl+Tab 预选第二项，Enter 切换、Esc 取消、外点数字只关闭。右击任务项 (320,750) 选 (313,636) 移至二区，最小化与恢复，一区和二区往返两次。Two、Restore、Two2 三图哈希相同（ec319fc9）。回到便笺在原光标插入“中”并保存，SQLite 只读回查标题为“甲中乙”。仅记录合成样本，ux-input 不记录输入正文。
- 从 (183,49) 拖到 (205,63) 后切区再松，便笺到 (74,50,870,608)，计算器矩形未变。通知外点关闭钮不关计算器。空区 3 按 7，回到 2 仍为 5，再按 7 才改变。关闭计算器后从露桌重新启动，槽 3 代 2，3366597（128,112,392,530）。重激活已有窗未增加进程。
- **F-02**　右键 (60,58) 图标及 (850,260) 空白。菜单状态先于对应底图送达，宿主冻结输入，只把浮层绘在应用上方。两处均可见，焦点为空。按 7 再 Esc，重开并外点 (262,568) 只收面板，下次正常点按才改数字。Panel*.png、Bg*.png 中 0 → 2 → 22，关闭点击无穿透。
- **F-03**　共享宿主按物理键、按压序号和未复用槽位记归属。失焦、切区、关闭时取消，后续按键重复或释放不转投当前窗。关自动重复做按放对照。F6 序号 232 在一区按、二区释放被丢弃。Backspace 235 从空区 3 到 2，两端都未投应用。按住 F6 转移操作系统焦点到 X 根窗，再松开并回桌面，下一次 254 正常成对。257 在槽 3 按住关窗后切回便笺，松开丢弃，258 在槽 1 完整成对。普通字符仍沿原文本链，无虚构的抬键消息。未改变独立 RQHost 协议。若平台在重新获焦后将重复报告为全新按下，宿主仍以平台标记为准。
- **F-04**　Ctrl+Alt+D、N 延迟 90 ms 先松修饰键再松字母，接正常顺序，D1～D4 交替进出，N 后区数 4、5、6。恢复自动重复，D 按住 1280 ms，255 只触发一次，其余重复丢弃，再按仍有效。
- **F-05**　露桌激活本区及跨区的已有计算器，runA.log:7840、7943 的 ux-activation 后首个状态均直接提交二区槽 3，之前无一区便笺中间获焦。另验栏上 (268/320) 直达与从露桌新启。B 在 1.25 倍由 1600×1000 调到 1280×800，Ctrl+Alt+N、Ctrl+Alt+Shift+Right、Ctrl+Alt+Right 后 3379279 在二区显示 7（Scaled.png）。
- 最终检查器覆盖正反轨迹，A3/driver-close.log 回读 297 状态、536 输入、106 完整往返（含采样），0.052 s。便笺和计算器各 8、9 个投递，9 次配对、跨窗取消释放 2、空区释放 1、菜单 7、菜单输入 4、选择面 3、返回 2、保留露桌 1，同区和跨区激活各 1。B 回读 22 状态、9 输入，0.031 s。保留 driver-full.log、driver-blank-pick.log、driver-close.log 和 output-controls.log。

### 响应和启动记录

以下秒数分别是进程内时间戳差或单次操作墙时，不能相加当成联合耗时。冷开从发起至首帧，含首次制备的走查与缓存走查分列。A 首次便笺后端生成在 42.782 s，编译 42.813～88.722 s，111.772 s 就绪。A3 对应 41.948、41.978～42.415、63.793 s。热切固定焦点，perf.py 100 在 (657,377) 读 2×2 区域首像素，每约 2 ms 检查，驻留 90 ms，共 200 次。A3 较[首次执行基线](plan-117.md#同机性能基线) 27.560/32.650/34.927 ms 偏高，保留给 PLAN-120 做同条件比较。采样含注入到 X11 像素变化，未测物理扫描输出。

| 轮次 | 便笺 / 计算器首帧 s | 热切 P50 / P95 / P99 / 最大 ms | 采样墙时 s |
|---|---|---|---:|
| A 中间版 | 118.188 / 7.118 | 显示断开，废弃 | 19.138 |
| A2 中间版 | 73.305 / 7.008 | 27.712 / 36.899 / 38.296 / 42.232 | 24.378 |
| A3 最终版 | 70.203 / 6.885 | 29.212 / 39.246 / 45.660 / 53.589 | 24.848 |

下表同列按场次顺序一一对应。体检为 check-app-submodules 与 verify-app-links。启动墙时含交互、观察等待与退出，子阶段未另测。错工具对照将 AUTO_UI_TOOL_BIN 指向同组 auto，直接以 ui-desktop --apps-dir 指向原组 apps 并加 --shared-windows，启动应用前拒绝，见 mismatch.log。

| 回放 | 体检秒 | 来源检查秒 | 启动至退出秒 | 退出码 |
|---|---|---|---|---|
| A / A2 / A3 / B | 0.372 / 0.636 / 0.611 / 0.341 | 0.150 / 0.349 / 0.360 / 0.178 | 201.927 / 254.543 / 221.768 / 74.935 | 1 / 0 / 0 / 0 |
| 错工具 / bigBoot / bigResize | 0.352 / 0.339 / 0.306 | 0.189 / 0.187 / 0.169 | 1.306 / 4.556 / 5.806 | 1 / 1 / 1（预期） |
| A3 R1～4 | 0.343 / 0.322 / 0.332 / 0.331 | 0.177 / 0.162 / 0.173 / 0.179 | 5.782 / 8.676 / 5.377 / 50.300 | 0 / 0 / 1 / 1 |
| new-display R1～6 | 0.298 / 0.330 / 0.323 / 0.331 / 0.326 / 0.352 | 0.151 / 0.163 / 0.184 / 0.175 / 0.144 / 0.160 | 5.869 / 8.656 / 5.738 / 5.724 / 5.769 / 5.721 | 六次 0 |
| Cold / OldSingle | 0.337 / 0.352 | 0.181 / 0.176 | 9.826 / 6.322 | 0 / 0 |
| boundary-check 两次超限及 R1～4 | 0.331 / 0.333 / 0.351 / 0.350 / 0.342 / 0.339 | 0.165 / 0.178 / 0.159 / 0.163 / 0.178 / 0.177 | 4.673 / 5.931 / 5.796 / 8.680 / 5.793 / 5.766 | 1 / 1（预期），四次 0 |

## work 交接

T-02～04 对应 F-01～08 的改动、反例和 Linux 重放已提交复审。AC-01～03 有最终候选的两窗业务与事件实证。AC-04 的配置、选中、缩放、返回及错误路径已复验，F-08 在持续失败时给出明确诊断和受控退出，未证实可消除所有首帧失败。SD-01 见[共享合成](../specs/shell/rqhost-assembly-and-fidelity.md)，SD-02 见[桌面交互](../specs/shell/showdesk-ux-polish.md)，仍待独立签核。

启动器、设置、网格、平铺、四张状态卡与空曲库通知未在此次重新验收。沿用 `236d649:docs/reports/plan-117.md` 的历史 V-04 及缺口归属，不据此认定最终版通过。保留 143、InvalidSurface 首错、断显和联合验证债。Windows 继续暂缓。未开展其他计划、正式复审、合入或推送。

交接自检用时 0.740 s（两仓 diff、26 个递归 gitlink、其余九仓 detached 与清洁度、私有显示清理）及 0.427 s（12 处文档链接、两轮新增用例表与原始计时、签录和最终三件 SHA-256、配置字节及各轮返回码）。最终 41 项最长 0.582482 s，其中本次新增 25 项最长 0.105934 s。
