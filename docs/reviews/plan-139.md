# PLAN-139 独立复审记录（ACS-21A 抽取 Lens Cap）

- **计划编号**：`PLAN-139`（`ACS-21A`）
- **合同**：`acs.lens/1`
- **复审轮次**：2 轮（Round-1 `155ded5` → `needs_fix`；Round-2 `41fcece` → **`pass`**）
- **复审方式**：独立只读子代理代码审计 + `cargo test` + `verify_acs_lens.py` + `/tmp` 实机对抗探测

## Round-1 发现与闭环（`155ded5` → `41fcece`）

| 级别 | 编号 | 问题摘要 | 修复提交与验证 |
|---|---|---|---|
| P1 | P1-1 | 非法 `caller` 绕过 `validate_id` 时原文落入 `acs-lens-audit.json` | `41fcece`：`sanitize_audit_caller` 统一脱敏为 `"<invalid_caller>"`，对抗探测确认零泄露 |
| P1 | P1-2 | 篡改的合法 JSON 审计状态未全字段校验；`fs::read` 无上限且存在 FIFO/TOCTOU 风险 | `41fcece`：`validate_audit_state` 严格白名单校验全部字段及 `next_seq < u64::MAX`；新增 `read_regular_file_bounded`（`fstat` + `(dev, ino)` + `take(max+1)`）；隔离文件单调去重并传播错误 |
| P1 | P1-3 | 锁文件/原子写/目录创建权限与 TOCTOU 竞态窗口及允许根路径 `/` | `41fcece`：Unix `mode(0o600)`/`DirBuilderExt::mode(0o700)`、先校验常规文件与 `(dev, ino)` 再 `chmod`、拒绝裸 `/` 与传播非 `NotFound` 错误 |
| P1 | P1-4 | CLI 在校验 `--acs-lens-op` 与参数前即创建 `--state-dir`，且只读 `discover` 触盘 | `41fcece`：先分派并严检全部参数再初始化 `LensService`；`discover` 拒绝 `--state-dir` 且零触盘 |
| P1 | P1-5 | `V-02` 零写入断言未隔离 `cwd`/`HOME`/`XDG_*`/`TMPDIR` | `41fcece`：`V-02` 全环境变量与 `cwd` 隔离至 `isolated_dir` 并验证目录为空 |
| P2 | P2-1 | `xml_escape` 未剔除 XML 1.0 非法控制字符导致 SVG 非良构 | `41fcece`：剔除非法控制字符并在 `V-03` 用 `ET.fromstring` 校验良构性 |
| P2 | P2-2 | 同毫秒对相同正文渲染两次 SVG 卡片会覆盖前一份 | `41fcece`：碰撞时使用单调 `TEMP_SEQ` 后缀消歧 |
| P2 | P2-3 | `region.x`/`region.y` 缺少有限幅值上界 | `41fcece`：限制 `+/-65536.0`（保留负坐标多屏支持） |
| P2 | P2-4 | 规范导出名 `extract_lens_context` 对齐与单测/E2E 覆盖补齐 | `41fcece`：导出 `extract_lens_context(url, title, body)` 并补齐未闭合围栏、4 进程并发锁、篡改 JSON 隔离等用例 |

## Round-2 结论

- **Verdict**：**`pass`**（`0 P0 / 0 P1 / 0 P2`）
- **验证摘要**：
  - `cargo test -p os-desktop --offline -- acs`：`43 passed; 0 failed`（含全部 `acs_lens` 测试，`acs_lens.rs` 0 warning）。
  - `python3 scripts/tests/verify_acs_lens.py --binary <ui-desktop> --case all`：`6/6 PASS`（V-01..V-06）。
  - 独立对抗探测 8/8 通过（含 FIFO 不阻塞拒绝、>2 MiB 审计文件隔离、`u64::MAX` 序列隔离、控制字符 SVG 良构、非法调用方零泄露、无效命令零建目录）。
