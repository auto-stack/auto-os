#!/usr/bin/env python3
"""Reconcile the M3.5 app inventory against a frozen AutoOS tree and local sources."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

MANIFEST = "apps.manifest"
MODULES = ".gitmodules"
C01 = "docs/specs/release/m3-release-app-scope.md"
IMPORTS = "docs/reports/v0.6-app-import.json"
CLONES = "docs/design/strategy/app-development-clones.md"
WIN_AUDIT = "docs/reports/plan-095-a2r-audit.md"
SHARED = ("host/desktop/src/ace_host.rs", "host/desktop/src/linux_pkg.rs",
          "host/desktop/src/main.rs", "Cargo.lock")
EXTERNAL = {"../auto-musk/front/ace", "../auto-down/jade-garden/front/ace", "../jade-edit"}
ALIASES = {"jade-edit": "AutoJade", "jade-garden": "AutoJade"}  # C01 §1, §3.2 C08
SHA = re.compile(r"[a-f0-9]{40}")
KEY = re.compile(r"[a-z0-9][a-z0-9-]*")

# S5b checks, not registrations. Only apps.manifest declares products and paths.
CHECKS = {
    "015-notes": ("首发", "Notes 服务、Todo 降级、IME、XDG 数据", "中文编辑保存，拒写保稿，再保存并重启回读"),
    "027-file-manager": ("首发", "POSIX 权限、B06、auto-get 降级", "中文路径复制、打开、冲突及权限拒绝后核原件"),
    "auto-term": ("首发", "B08 PTY、libautoterm_core.so、shell", "输入、缩放、Ctrl+C、非零退出并核进程回收"),
    "028-launcher": ("首发", "B05 安装登记、真实 shell 与焦点", "搜索启动、回车聚焦、坏入口拒绝且无重复进程"),
    "os-config": ("首发", "autoos 配置服务、隔离 XDG 目录", "修改保存、重开回读、坏输入拒绝并恢复原配置"),
    "jade-edit": ("编辑阅读", "工程目录、字体与 IME", "打开大工程、输入保存和只读恢复"),
    "jade-garden": ("编辑阅读", "Garden 服务、网络", "读取文档，断网重连后核内容"),
    "018-book-reader": ("编辑阅读", "Notes 服务、字体、文本解析", "导入文本、搜索、翻页、重开读回及坏文件拒绝"),
    "023-realworld": ("编辑阅读", "草稿、网络", "编辑草稿并模拟提交失败后恢复"),
    "013-todo": ("编辑阅读", "工作项服务、持久化", "新增、切换完成、服务重启后回读"),
    "016-calendar": ("编辑阅读", "日历存储、工作项服务", "新增事件、切换月份、重开核事件"),
    "020-music-player": ("媒体", "音频输出、授权样本、媒体目录", "核播放控制与设备失联恢复"),
    "030-video-player": ("媒体", "B09 解码、GPU 与音频输出", "核首帧、定位、坏流恢复和关窗释放"),
    "029-photo-gallery": ("媒体", "照片目录、解码与 GPU", "打开、缩放、坏图跳过与重开"),
    "031-paint": ("媒体", "指针、画布与图片编码", "绘制、导出、只读失败保留画布"),
    "025-sys-monitor": ("工具", "sysinfo 与权限", "核两轮采样、拒绝态及关闭后停止采样"),
    "011-calculator": ("工具", "键盘、字体与缩放", "键入算式并核结果及除零恢复"),
    "012-clock": ("工具", "时区与前台计时", "切换时钟、倒计时到期、重开复位"),
    "014-weather": ("工具", "网络与天气接口", "查询、断网提示、恢复重试"),
    "024-charts": ("工具", "数据输入、字体与图形", "切换图表、核数据点、空数据恢复"),
    "026-database": ("工具", "数据库后端与隔离数据", "核真实读写、事务回滚和重开"),
    "auto-get": ("工具", "下载服务、网络与目标目录", "下载、取消、断点恢复和写入拒绝"),
    "039-syslog": ("工具", "桌面宿主日志注入", "新日志可见，关窗停止采样，再开回读"),
    "auto-musk": ("其他", "Musk 服务与隔离账号", "会话读写、服务失联和恢复"),
    "auto-scape": ("其他", "原生浏览器、GPU 与网络", "本地页导航、坏地址恢复和子进程回收"),
    "017-chat": ("其他", "会话身份、消息服务", "收发、离线提示、重连去重"),
    "036-tetris": ("其他", "键盘与定时器", "控制、暂停恢复和重新开局"),
    "037-klondike": ("其他", "指针与拖放", "移牌、非法移动拒绝与新局"),
    "038-minesweeper": ("其他", "指针与定时器", "翻格、标记、结束重开"),
}

TARGETS = {
    "spark_native": ("Spark", "aarch64", "X11", "S5b"),
    "spark_weston": ("Spark", "aarch64", "Weston/Wayland", "UI-279"),
    "arm_guest": ("Aunix ARM", "aarch64", "COSMIC/Wayland", "OS-103"),
    "aunix_ssh": ("Aunix", "x86_64", "CLI", "OS-102"),
    "windows_native": ("Windows", "x86_64", "Win32", "UI-278"),
    "aunix_wayland": ("Aunix", "x86_64", "COSMIC/Wayland", "OS-102"),
}


def require(value, reason):
    if not value:
        raise ValueError(reason)


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, f"duplicate key {key}")
        result[key] = value
    return result


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique)


def encode(doc):
    return (json.dumps(doc, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git(root, *cmd):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-C", str(root), "-c", "core.fsmonitor=false", *cmd],
        stderr=subprocess.PIPE,
    )


def plain(base, relative):
    """Never traverse an app checkout through a filesystem alias."""
    path = base
    for part in PurePosixPath(relative).parts:
        require(re.fullmatch(r"[a-zA-Z0-9_.-]+", part) and part != "..", "unsafe path component")
        path /= part
        linked = path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
        require(not linked, f"linked source {relative}")
    return path


def read_inputs(root, rev):
    require(Path(git(root, "rev-parse", "--show-toplevel").decode().strip()) == root, "wrong OS root")
    require(SHA.fullmatch(rev), "expected full Git revision")
    require(git(root, "ls-tree", rev, "apps") == git(root, "ls-tree", "HEAD", "apps"),
            "frozen app tree differs from HEAD")
    files = {}
    for name in (MANIFEST, MODULES, C01, IMPORTS, CLONES, WIN_AUDIT, *SHARED):
        raw = git(root, "show", f"{rev}:{name}")
        require(plain(root, name).read_bytes().replace(b"\r\n", b"\n") == raw.replace(b"\r\n", b"\n"),
                f"unfrozen input {name}")
        files[name] = raw
    return files


def gitlinks(root, rev):
    records = git(root, "ls-tree", "-rz", rev, "--", "apps").split(b"\0")
    pins = {}
    for record in filter(None, records):
        mode, _, tail = record.decode().split(" ", 2)
        sha, path = tail.split("\t", 1)
        if mode == "160000":
            pins[path] = sha
    config = git(root, "config", "--no-includes", "--blob", rev + ":" + MODULES,
                 "--get-regexp", r"^submodule\..*\.(path|url)$")
    props = unique(line.split(" ", 1) for line in config.decode().splitlines())
    paths = set()
    for key, path in props.items():
        if key.endswith(".path"):
            url = props.get(key[:-4] + "url", "")
            require(re.fullmatch("apps/[a-z0-9-]+", path) and path not in paths,
                    f"unexpected module {path}")
            require(owned_url(url, path.split("/")[1]), f"wrong module owner {path}")
            paths.add(path)
    require(paths == pins.keys(), ".gitmodules/gitlink mismatch")
    return pins


def owned_url(url, owner):
    return url.removesuffix(".git") in (f"https://github.com/auto-stack/{owner}",
                                       f"git@github.com:auto-stack/{owner}")


def parse_manifest(raw):
    apps = unique((item["id"], item) for item in decode(raw)["apps"])
    used_paths, used_ports = set(), set()
    for key, item in apps.items():
        require(KEY.fullmatch(key), "invalid id")
        path = item["repo"]
        require(path in EXTERNAL or re.fullmatch(r"apps/[a-z0-9-]+(?:/[a-z0-9-]+)*", path),
                f"unapproved root for {key}")
        require(path not in used_paths, f"duplicate root for {key}")
        used_paths.add(path)
        require(item["kind"] in ("local", "repo") and item["launch"] in ("ace", "native", "vm"),
                f"unknown kind or launch for {key}")
        require(item["status"] in ("active", "paused", "disabled"), f"unknown status for {key}")
        ports = item["ports"]
        require(isinstance(ports, list) and all(type(p) is int and 0 < p <= 65535 for p in ports),
                f"bad ports for {key}")
        require(not used_ports.intersection(ports) and len(ports) == len(set(ports)),
                f"port collision for {key}")
        used_ports.update(ports)
        if "daemon" in item:
            port = item["daemon"]["port"]
            require(type(port) is int and port in ports, f"undeclared daemon port for {key}")
    return apps


def frozen_scope(root, text):
    """Use the C01 source commit and its release table, not the current row count."""
    baseline = re.search(r"auto-os/apps\.manifest`（`([0-9a-f]{40})`", text)
    require(baseline, "missing C01 source revision")
    version = baseline[1]
    original = parse_manifest(git(root, "show", version + ":" + MANIFEST))
    scope = {}
    for line in text.splitlines():
        if not line.startswith("| "):
            continue
        cells = [s.strip() for s in line.split("|")]
        code = re.fullmatch(r"\*\*(?:W[34] · )?(C\d\d)\*\*", cells[1])
        if code:
            matches = re.findall(r"`([a-z0-9-]+)` \(`([^`]+)`", cells[2])
            require(matches, "invalid C01 row")
            for key, path in matches:
                require(key not in scope and original[key]["repo"] == path, f"C01 mismatch {key}")
                scope[key] = code[1]
        elif cells[1].isdigit() and cells[2].startswith("`"):
            key = cells[2].strip("`")
            require(original[key]["repo"] == cells[3].strip("`"), f"C01 deferred mismatch {key}")
            # Garden is listed again under deferred, governed by the C08 product decision.
            require(key not in scope or key == "jade-garden", f"C01 duplicate {key}")
            scope.setdefault(key, "延后")
    require(scope.keys() == original.keys() and set(scope.values()) == {
        "C03", "C04", "C05", "C06", "C07", "C08", "C09", "C10", "延后"
    }, "C01 table incomplete")
    return version, original, scope


def project(base, subdir, revision, owner=None):
    """Identify only the committed pac and registry entry, never claim buildability."""
    if owner:
        if not plain(base, ".git").exists():
            if plain(base, subdir + "/pac.at" if subdir else "pac.at").is_file():
                return {"state": "未核仓根"}
            return {"state": "未检出"}
        require(Path(git(base, "rev-parse", "--show-toplevel").decode().strip()) == base,
                f"wrong Git root for {owner}")
        require(owned_url(git(base, "config", "--local", "--get", "remote.origin.url")
                          .decode().strip(), owner), f"wrong repository for {owner}")
        revision = git(base, "rev-parse", "HEAD").decode().strip()
    identity = revision if owner else git(base, "rev-parse", f"{revision}:{subdir}").decode().strip()
    result = {"state": "缺工程", "version": identity}
    for name in ("pac.at", "app.at", "src/front/app.at"):
        rel = (PurePosixPath(subdir) / name).as_posix()
        path = plain(base, rel)
        if not path.is_file():
            if name == "pac.at":
                break
            continue
        raw = path.read_bytes()
        original = git(base, "show", f"{revision}:{rel}")
        if raw.replace(b"\r\n", b"\n") != original.replace(b"\r\n", b"\n"):
            result["state"] = "源码差异"
            return result
        if name == "pac.at":
            result["pac_sha256"] = digest(original)
            fields = dict(re.findall(r'^([a-z_]+):\s*"([a-z0-9_-]+)"', raw.decode(), re.M))
            result["pac"] = {k: fields[k] for k in ("name", "daemon", "render", "api") if k in fields}
        else:
            result.update(entry=name, entry_sha256=digest(original), state="已核入口")
            break
    return result


def sources(root, rev, item, pins):
    path = PurePosixPath(item["repo"])
    _, owner, *tail = path.parts
    require((item["kind"] == "local") == (str(path) == "apps/auto-syslog"),
            f"unexpected local source {path}")
    if item["kind"] == "local":
        local = project(root, str(path), rev)
        return {"owner": "auto-os", "state": local["state"], "local": local, "route": "容器"}
    sibling = project(plain(root.parent, owner), "/".join(tail), None, owner)
    if str(path) in EXTERNAL:
        return {"owner": owner, "state": sibling["state"], "sibling": sibling, "route": "登记"}
    module = next((p for p in (path, *path.parents) if str(p) in pins), None)
    require(module is not None, f"missing gitlink for {path}")
    pin = pins[str(module)]
    container = project(plain(root, str(module)), str(path.relative_to(module)), None, owner)
    state = container["state"]
    if container.get("version", pin) != pin:
        state = "错 pin"
    conflict = container["state"] != "未检出" and sibling != container
    if sibling["state"] != "未检出" and (sibling.get("version") != pin or conflict):
        state = "来源冲突"
    return {"owner": owner, "state": state, "pin": pin, "gitlink": str(module),
            "container": container, "sibling": sibling, "route": "登记" if tail else "容器优先"}


def windows_history(text):
    """Index OS-095 by source identity. A historical frame is never a current PASS."""
    pins = decode(text.split("```json", 1)[1].split("```", 1)[0])
    rows = unique((k, (sha, outcome)) for k, sha, outcome in re.findall(
        r"^\| ([a-z0-9-]+) \| `([a-f0-9]{12})` \| ([^|]+) \|", text, re.M))
    records = {}
    for pin in pins:
        key = pin["id"]
        prefix, outcome = rows[key]
        require(key not in records and SHA.fullmatch(pin["commit"]) and pin["commit"].startswith(prefix),
                "inconsistent OS-095 revision")
        records[key] = {"reference": WIN_AUDIT, "source": pin["commit"], "action": "A2R 首帧",
                        "process": "ui-desktop.exe", "result": outcome}
    require(records.keys() == rows.keys(), "missing OS-095 result")
    return records


def discover(root, apps, pins, imports, clones):
    known = {a["repo"].split("/")[1] for a in apps.values()}
    found = {p.split("/")[1] for p in pins}
    for folder in plain(root, "apps").iterdir():
        if folder.name not in known and folder.name not in ("common", "autostack"):
            if any(plain(root, f"apps/{folder.name}/{name}").is_file()
                   for name in ("pac.at", "app/pac.at", "auto/pac.at")):
                found.add(folder.name)
    imported = {a["name"] for a in imports["apps"] + imports["existingSubmodules"]}
    require(all(KEY.fullmatch(name) for name in imported), "invalid historical repository name")
    # Read the names only. Historical paths never authorize opening a checkout.
    owners = set(re.findall(r"^\| [^|]+ \| `D:/autostack/([a-z0-9-]+)(?:/|`)", clones, re.M))
    require({"auto-edit", "auto-shell", "auto-kanban"} <= owners, "unknown clone list format")
    return {
        "ecosystem_candidates": sorted(owners - known - {"auto-kanban", "auto-os"}),
        "unregistered": sorted(found - known),
        "import_only": sorted(imported - known),
        "retired": {"auto-kanban": "OS-092 → 013-todo"},
        "samples": ["auto-ui/examples/ui/002-counter", "ace-node-counter"],
        "historical_example": "auto-ui/examples/ui/015-notes",
        "system": "C01 §1 第 5 项 · OS-088 保留 COSMIC 等系统软件",
    }


def evidence(source, action):
    """No imported result can certify a current platform or a different operation."""
    records = {}
    revision = source.get("pin") or source.get("local", source.get("sibling", {})).get("version")
    for target, (host, isa, protocol, receiver) in TARGETS.items():
        desktop = target != "aunix_ssh"
        operations = ["build", "launch", "install", "restore"]
        if desktop:
            operations.append("interact")
        records[target] = {
            "host": host, "isa": isa, "protocol": protocol, "receiver": receiver,
            "process": None, "source_revision": revision, "proof": None,
            "action": action if desktop else "核 x64 ELF、依赖、CLI 与错误恢复",
            "stages": {op: "未验" for op in operations},
            "recheck": "应用提交、入口、服务、工具链、ABI、协议或安装候选变化",
        }
    return records


def entry(item, src, category):
    key = item["id"]
    batch, dependencies, action = CHECKS[key]
    require((batch == "首发") == (category in ("C03", "C04", "C05", "C06", "C07")),
            f"unreviewed launch scope {key}")
    result = {k: item[k] for k in ("id", "repo", "kind", "launch", "status", "ports")}
    daemon = item.get("daemon")
    # Never copy credentials, environment contents, private paths or command lines.
    build_method = "按应用复核可用后端和窗口"
    if item["launch"] == "native":
        build_method = "原生进程专项"
    elif batch == "首发":
        build_method = "AV 开发、A2R 安装及独立窗/RQ"
    result.update(
        product_id=ALIASES.get(key, key), source=src, c01=category,
        manifest_sha256=digest(encode(item)), daemon_port=daemon["port"] if daemon else None,
        batch=batch, dependencies=dependencies, check=action,
        build=build_method,
        owner=src["owner"], next_plan="S5b 待立",
        next_step=("核暂停原因" if item["status"] != "active" else
                   "核服务和构建条件" if src["state"] == "已核入口" else "补齐并核对登记源码"),
        evidence=evidence(src, action),
    )
    return result


def build(root, rev):
    files = read_inputs(root, rev)
    pins = gitlinks(root, rev)
    apps = parse_manifest(files[MANIFEST])
    baseline, original, scope = frozen_scope(root, files[C01].decode())
    missing = sorted(original.keys() - apps.keys())
    added = sorted(apps.keys() - original.keys())
    moved = {k: [original[k]["repo"], apps[k]["repo"]] for k in sorted(apps.keys() & original.keys())
             if original[k]["repo"] != apps[k]["repo"]}
    require(not (missing or added or moved),
            f"unreviewed C01 change: removed={missing} added={added} moved={moved}")
    require(set(CHECKS) == apps.keys(), "incomplete S5b consumer mapping")
    report = decode(files[IMPORTS])
    discovery = discover(root, apps, pins, report, files[CLONES].decode())
    old_frames = windows_history(files[WIN_AUDIT].decode())
    historical = unique((a["name"], a) for a in report["apps"] + report["existingSubmodules"])
    docs = {}
    products = defaultdict(list)
    for key, item in sorted(apps.items()):
        row = entry(item, sources(root, rev, item, pins), scope[key])
        previous = historical.get(row["owner"])
        if previous:
            require(previous.get("id", key) == key, f"historical id mismatch {key}")
            require(SHA.fullmatch(previous["commit"]), "bad import version")
            row["import_revision"] = previous["commit"]
        if key in old_frames:
            row["evidence"]["windows_native"]["history"] = old_frames[key]
        docs[key] = row
        products[row["product_id"]].append(key)
    counts = {
        "entries": len(docs), "products": len(products),
        "launch": sum(x["batch"] == "首发" for x in docs.values()),
        "sources": dict(Counter(x["source"]["state"] for x in docs.values())),
    }
    snapshot = {
        "format": "auto-os/m35-input/1", "os_revision": rev, "pins": pins,
        "sha256": {name: digest(raw) for name, raw in files.items()},
        "source_sha256": digest(encode({k: x["source"] for k, x in docs.items()})),
        "discovery_sha256": digest(encode(discovery)),
    }
    return {
        "format": "auto-os/m35-inventory/1", "inputs": snapshot,
        "baseline": {"revision": baseline, "entries": len(original),
                     "products": len({ALIASES.get(k, k) for k in original}),
                     "launch": sorted(k for k, v in scope.items() if v in ("C03", "C04", "C05", "C06", "C07"))},
        "counts": counts, "entries": docs, "products": dict(products), "discovery": discovery,
        "history": {
            "015-notes": {
                "source": "78d2b4a77a9a604708bd6cd4eeda03ebf69538b2",
                "record": "auto-ui@89b8491e93b688b7c28d21c3434a90499ca89ed0 · UI-276 X4",
                "target": "Aunix x86_64 Wayland",
                "observed": "ui-desktop 启动 Notes，独立窗存活 3.5s，RQ 首帧及失联 7ms 退出",
                "pending": "业务保存、安装恢复与 H4 仍待验",
            }
        },
    }


def render(doc):
    counts = doc["counts"]
    inputs = doc["inputs"]
    baseline = doc["baseline"]
    lines = [
        "# Spark 上的 Linux 应用清单", "",
        f"OS-101 · M3.5 S5a · AutoOS `{inputs['os_revision']}`",
        "",
        f"登记 **{counts['entries']} 个入口、{counts['products']} 个产品、{counts['launch']} 款首发**。"
        f"[C01](../specs/release/m3-release-app-scope.md) 冻结 {baseline['entries']} 个入口、"
        f"{baseline['products']} 个产品、{len(baseline['launch'])} 款首发。"
        "两个 Jade 入口都保留，按 AutoJade 一个产品计。"
        "C08～C10 是选配，C10 三选一。顺序为 S5b 的验证建议。",
        "",
        "本机来源统计为" + "、".join(f"{state} {n}" for state, n in sorted(counts['sources'].items())) + "。"
        "已核入口仅指 pac 与源入口匹配其 Git 版本。未检出行先补源，版本不符先交责任仓核对。"
        "详见[重建和验收规则](../specs/release/m35-linux-product-inventory.md)。",
        "",
        "四列依次记录 Spark ARM64 X11、Aunix x64 非图形、Windows 原生和 Aunix x64 Wayland。"
        "待验覆盖构建、启动、交互（仅图形）、安装和恢复。"
        "嵌套 Weston 与 ARM64 来宾另外记录，均待验。UI-278 和 OS-102 分别接收两端验证。",
    ]
    for batch in ("首发", "编辑阅读", "媒体", "工具", "其他"):
        lines.extend(["", "## " + batch, "",
                      "| 登记入口 | 责任仓与源码根 | OS pin 或来源 | 声明与端口 | C01 | Spark | x64 CLI | Windows | x64 GUI |",
                      "|---|---|---|---|---|---|---|---|---|"])
        rows = sorted((r for r in doc["entries"].values() if r["batch"] == batch),
                      key=lambda r: (r["c01"], r["id"]))
        for r in rows:
            src = r["source"]
            version = src.get("pin") or src.get("local", src.get("sibling", {})).get("version")
            tag = f"`{version[:10]}` " if version else ""
            ports = "、".join(map(str, r["ports"])) or "无"
            status = "" if r["status"] == "active" else " " + r["status"]
            marks = ["、".join(sorted(set(r["evidence"][t]["stages"].values()))) for t in
                     ("spark_native", "aunix_ssh", "windows_native", "aunix_wayland")]
            lines.append(f"| `{r['id']}`{status} | {r['owner']} · `{r['repo']}` | {tag}{src['state']} "
                         f"| {r['launch']} · {ports} | {r['c01']} | " + " | ".join(marks) + " |")
        lines.append("")
        for r in rows:
            lines.append(f"- **{r['id']}**　{r['dependencies']}。{r['check']}。")
    notes = doc["history"]["015-notes"]
    frames = [r["evidence"]["windows_native"]["history"] for r in doc["entries"].values()
              if "history" in r["evidence"]["windows_native"]]
    passed = sum(f["result"] == "通过" for f in frames)
    exclusions = doc["discovery"]
    lines.extend([
        "", "## 历史证据与范围", "",
        f"- [OS-095](plan-095-a2r-audit.md) 旧 Windows A2R 冷启动共 {len(frames)} 项，"
        f"{passed} 项见首帧，{len(frames) - passed} 项未见首帧。"
        "[OS-096](plan-096-delivery.md) 后续有安装与业务补验。"
        "[Lang-1324](../../../auto-lang/docs/reports/plan-1324-delivery.md) 的 Windows v12 已复核"
        " 29 个登记入口的启动和退出，版本、动作与本期分别记账。",
        "- [UI-276](../../../auto-ui/docs/plans/archive/276-m35-spark-notes-a2r-package-and-os-launch.md)"
        f" · {notes['record']}，`{notes['source'][:10]}`，{notes['target']}。{notes['observed']}。"
        f"{notes['pending']}。C01 记录的 Windows 用例按原版本保留。",
        "- 首发核 AV 开发、A2R 安装和独立窗/RQ。其余逐项确认后端与窗口，auto-scape 单验原生进程。"
        "变更应用版本、服务、工具链、ABI 或安装候选时重验受影响入口。",
        "- 平台样本 " + "、".join(exclusions["samples"]) + "。旧示例 " + exclusions["historical_example"]
        + " 单列。" + exclusions["system"] + "。",
        "- 仅历史导入可见的仓为 " + ("、".join(exclusions["import_only"]) or "无")
        + "。auto-kanban 已由 OS-092 退役，013-todo 承接。",
        "- [开发仓清单](../design/strategy/app-development-clones.md) 另列 "
        + "、".join(exclusions["ecosystem_candidates"]) + "。AutoEdit 与 Jade Edit 分开，"
        "由产品仓和 OS 负责人确认 Linux 入口与是否登记。应用目录与 gitlink 另发现的未登记候选为"
        + ("、".join(exclusions["unregistered"]) or "零") + "。",
        "", "## 可复算输入", "",
        f"对应 C01 原登记 `{baseline['revision']}`。本次输入摘要按 Git 原始字节计算。", "",
    ])
    lines.extend(f"- `{path}`　`{sha}`" for path, sha in sorted(inputs["sha256"].items()))
    return ("\n".join(lines) + "\n").encode()


def outputs(doc):
    return {"snapshot.json": encode(doc["inputs"]), "inventory.json": encode(doc),
            "m35-linux-product-inventory.md": render(doc)}


def identity(row):
    if row is None:
        return None
    return {"product_id": row["product_id"], "repo": row["repo"], "pin": row["source"].get("pin"),
            "status": row["status"], "owner": row["owner"]}


def compare(before, after):
    old, new = before["entries"], after["entries"]
    changes = {}
    for key in sorted(old.keys() | new.keys()):
        if old.get(key) != new.get(key):
            old_row, new_row = old.get(key, {}), new.get(key, {})
            changes[key] = {"old": identity(old.get(key)), "new": identity(new.get(key)),
                            "fields": sorted(k for k in old_row.keys() | new_row.keys()
                                             if old_row.get(k) != new_row.get(k))}
    tools = [name for name in SHARED
             if before["inputs"]["sha256"][name] != after["inputs"]["sha256"][name]]
    return {
        "changed_entries": changes, "shared_changes": tools,
        "recheck": sorted(old.keys() | new.keys()) if tools else sorted(changes),
        "discovery_changed": before["discovery"] != after["discovery"],
        "c01_changed": before["baseline"] != after["baseline"],
        "counts": [before["counts"], after["counts"]],
    }


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("build", help="record exact registration and observed project sources")
    make.add_argument("--out", type=Path, required=True)
    version = make.add_mutually_exclusive_group()
    version.add_argument("--snapshot", type=Path, help="require exact replay of a previous snapshot.json")
    version.add_argument("--revision", help="freeze a full AutoOS commit, default HEAD")
    check = commands.add_parser("verify", help="independently reconstruct and compare every output byte")
    check.add_argument("--input", type=Path, required=True)
    for cmd in (make, check):
        cmd.add_argument("--root", type=Path, required=True)
    diff = commands.add_parser("diff", help="compare two verified inventory directories")
    diff.add_argument("--before", type=Path, required=True)
    diff.add_argument("--after", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "diff":
        report = compare(*(decode((p / "inventory.json").read_bytes()) for p in (args.before, args.after)))
        print(encode(report).decode(), end="")
        return
    root = args.root.resolve(strict=True)
    path = args.input / "snapshot.json" if args.command == "verify" else args.snapshot
    snapshot = decode(path.read_bytes()) if path else None
    rev = snapshot["os_revision"] if path else args.revision or git(root, "rev-parse", "HEAD").decode().strip()
    doc = build(root, rev)
    if path:
        require(snapshot == doc["inputs"], "snapshot identity mismatch")
    blobs = outputs(doc)
    if args.command == "build":
        require(not args.out.resolve().is_relative_to(root), "keep snapshots outside the OS tree")
        args.out.mkdir(exist_ok=True, parents=True)
        require(not any(args.out.iterdir()), "output must be empty")
        for name, content in blobs.items():
            (args.out / name).write_bytes(content)
    else:
        for name, content in blobs.items():
            require((args.input / name).read_bytes() == content, f"reconstruction mismatch: {name}")
    print(json.dumps(doc["counts"], ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, subprocess.CalledProcessError) as exc:
        print(f"inventory rejected: {exc}", file=sys.stderr)
        sys.exit(1)
