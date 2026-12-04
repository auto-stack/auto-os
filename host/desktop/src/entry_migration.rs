//! PLAN-092 T-04：旧 `kanban` 桌面入口（`desktop.conf` `dock_pinned` 与
//! `desktop-storage.json` `shell.desktop.icons` / `shell.dock.pinned` /
//! `shell.desktop.hidden`）到 `013-todo`（看板视图）的幂等持久化迁移与可回退备份。

use std::collections::HashSet;
use std::path::{Path, PathBuf};

const LEGACY_ID: &str = "kanban";
const TARGET_ID: &str = "013-todo";
const TARGET_VIEW_KEY: &str = "todo.initial_view";
const TARGET_VIEW_VAL: &str = "board";

fn backup_path_for(path: &Path) -> PathBuf {
    let mut os = path.as_os_str().to_os_string();
    os.push(".pre-os092.bak");
    PathBuf::from(os)
}

fn ensure_backup(path: &Path, original_bytes: &[u8]) -> Result<PathBuf, String> {
    let bak = backup_path_for(path);
    if !bak.exists() {
        std::fs::write(&bak, original_bytes)
            .map_err(|e| format!("write backup {}: {e}", bak.display()))?;
    }
    Ok(bak)
}

/// 将逗号分隔列表中的 `kanban` 迁移为 `013-todo`，去重并保持既有相邻项顺序。
pub fn migrate_id_csv(raw: &str) -> (String, bool) {
    let mut out: Vec<String> = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();
    let mut changed = false;
    for part in raw.split(',') {
        let trimmed = part.trim();
        if trimmed.is_empty() {
            continue;
        }
        let mapped = if trimmed == LEGACY_ID {
            changed = true;
            TARGET_ID
        } else {
            trimmed
        };
        if seen.insert(mapped.to_string()) {
            out.push(mapped.to_string());
        } else if trimmed == LEGACY_ID {
            changed = true;
        }
    }
    (out.join(","), changed)
}

pub fn migrate_desktop_conf(path: &Path) -> Result<Option<PathBuf>, String> {
    if !path.is_file() {
        return Ok(None);
    }
    let raw = std::fs::read_to_string(path)
        .map_err(|e| format!("read {}: {e}", path.display()))?;
    let mut lines: Vec<String> = Vec::new();
    let mut any_changed = false;
    for line in raw.lines() {
        let trimmed = line.trim_start();
        if trimmed.starts_with("dock_pinned") {
            if let (Some(q1), Some(q2)) = (line.find('"'), line.rfind('"')) {
                if q2 > q1 {
                    let inner = &line[q1 + 1..q2];
                    let (next_csv, ch) = migrate_id_csv(inner);
                    if ch {
                        any_changed = true;
                        let mut updated = String::new();
                        updated.push_str(&line[..q1 + 1]);
                        updated.push_str(&next_csv);
                        updated.push_str(&line[q2..]);
                        lines.push(updated);
                        continue;
                    }
                }
            }
        }
        lines.push(line.to_string());
    }
    if !any_changed {
        return Ok(None);
    }
    let bak = ensure_backup(path, raw.as_bytes())?;
    let mut next = lines.join("\n");
    if raw.ends_with('\n') {
        next.push('\n');
    }
    std::fs::write(path, next.as_bytes())
        .map_err(|e| format!("write {}: {e}", path.display()))?;
    Ok(Some(bak))
}

pub fn migrate_desktop_storage(path: &Path) -> Result<Option<PathBuf>, String> {
    if !path.is_file() {
        return Ok(None);
    }
    let raw = std::fs::read_to_string(path)
        .map_err(|e| format!("read {}: {e}", path.display()))?;
    let mut doc: serde_json::Value = serde_json::from_str(&raw)
        .map_err(|e| format!("parse {}: {e}", path.display()))?;
    let Some(obj) = doc.as_object_mut() else {
        return Ok(None);
    };
    let mut changed = false;
    for key in ["shell.dock.pinned", "shell.desktop.icons", "shell.desktop.hidden"] {
        if let Some(val) = obj.get(key).and_then(|v| v.as_str()).map(str::to_string) {
            let (next_csv, ch) = migrate_id_csv(&val);
            if ch {
                obj.insert(key.to_string(), serde_json::Value::String(next_csv));
                changed = true;
            }
        }
    }
    if !changed {
        return Ok(None);
    }
    obj.insert(
        TARGET_VIEW_KEY.to_string(),
        serde_json::Value::String(TARGET_VIEW_VAL.to_string()),
    );
    let bak = ensure_backup(path, raw.as_bytes())?;
    let next = serde_json::to_string_pretty(&doc).map_err(|e| e.to_string())?;
    std::fs::write(path, next.as_bytes())
        .map_err(|e| format!("write {}: {e}", path.display()))?;
    Ok(Some(bak))
}

#[allow(dead_code)]
pub fn rollback_from_backup(path: &Path) -> Result<bool, String> {
    let bak = backup_path_for(path);
    if !bak.is_file() {
        return Ok(false);
    }
    let bytes = std::fs::read(&bak)
        .map_err(|e| format!("read backup {}: {e}", bak.display()))?;
    std::fs::write(path, &bytes)
        .map_err(|e| format!("restore {}: {e}", path.display()))?;
    Ok(true)
}

fn resolve_desktop_conf_path() -> Option<PathBuf> {
    if let Some(p) = std::env::var_os("AUTO_DESKTOP_CONFIG") {
        return Some(PathBuf::from(p));
    }
    std::env::var_os("USERPROFILE")
        .or_else(|| std::env::var_os("HOME"))
        .map(|h| PathBuf::from(h).join(".config").join("autoos").join("desktop.conf"))
}

fn resolve_storage_path() -> Option<PathBuf> {
    std::env::var_os("AUTO_VM_STORAGE_FILE").map(PathBuf::from)
}

/// 在桌面启动前执行一次幂等入口迁移；若发生迁移则写回执文件。
pub fn migrate_legacy_kanban_entries() {
    let mut backups: Vec<String> = Vec::new();
    let mut receipt_dir: Option<PathBuf> = None;

    if let Some(conf) = resolve_desktop_conf_path() {
        match migrate_desktop_conf(&conf) {
            Ok(Some(bak)) => {
                receipt_dir = conf.parent().map(Path::to_path_buf);
                backups.push(bak.display().to_string());
                eprintln!("[entry-migration] migrated {} -> {}", LEGACY_ID, conf.display());
            }
            Ok(None) => {}
            Err(e) => eprintln!("[entry-migration] warn conf: {e}"),
        }
    }

    if let Some(storage) = resolve_storage_path() {
        match migrate_desktop_storage(&storage) {
            Ok(Some(bak)) => {
                if receipt_dir.is_none() {
                    receipt_dir = storage.parent().map(Path::to_path_buf);
                }
                backups.push(bak.display().to_string());
                eprintln!("[entry-migration] migrated {} -> {}", LEGACY_ID, storage.display());
            }
            Ok(None) => {}
            Err(e) => eprintln!("[entry-migration] warn storage: {e}"),
        }
    }

    if !backups.is_empty() {
        if let Some(dir) = receipt_dir {
            let receipt_path = dir.join("entry-migration-receipt.json");
            let receipt = serde_json::json!({
                "version": 1,
                "plan": "PLAN-092",
                "from": LEGACY_ID,
                "to": TARGET_ID,
                "target_view": TARGET_VIEW_VAL,
                "backups": backups,
            });
            if let Ok(bytes) = serde_json::to_vec_pretty(&receipt) {
                let _ = std::fs::write(&receipt_path, bytes);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use auto_ui_runtime::ui::app_registry;

    #[test]
    fn migrates_kanban_preserving_adjacent_pins_and_order() {
        let dir = std::env::temp_dir().join(format!("os092-mig-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();

        let conf = dir.join("desktop.conf");
        std::fs::write(
            &conf,
            "desktop {\n    dark_theme : true\n    dock_pinned : \"011-calculator,kanban,015-notes\"\n}\n",
        )
        .unwrap();
        let storage = dir.join("desktop-storage.json");
        std::fs::write(
            &storage,
            r#"{"shell.dock.pinned":"011-calculator,kanban,015-notes","shell.desktop.icons":"kanban,015-notes"}"#,
        )
        .unwrap();

        assert!(migrate_desktop_conf(&conf).unwrap().is_some());
        assert!(migrate_desktop_storage(&storage).unwrap().is_some());

        let conf_after = std::fs::read_to_string(&conf).unwrap();
        assert!(conf_after.contains("\"011-calculator,013-todo,015-notes\""));
        let st: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(&storage).unwrap()).unwrap();
        assert_eq!(st["shell.dock.pinned"], "011-calculator,013-todo,015-notes");
        assert_eq!(st["shell.desktop.icons"], "013-todo,015-notes");
        assert_eq!(st["todo.initial_view"], "board");

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn deduplicates_when_013_todo_already_pinned() {
        let (csv, changed) = migrate_id_csv("011-calculator,kanban,013-todo,015-notes");
        assert!(changed);
        assert_eq!(csv, "011-calculator,013-todo,015-notes");
    }

    #[test]
    fn idempotent_rerun_and_rollback_from_backup() {
        let dir = std::env::temp_dir().join(format!("os092-rb-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();

        let orig = "{\"shell.dock.pinned\":\"kanban,015-notes\"}\n";
        let storage = dir.join("desktop-storage.json");
        std::fs::write(&storage, orig).unwrap();

        assert!(migrate_desktop_storage(&storage).unwrap().is_some());
        // Second run is a no-op
        assert!(migrate_desktop_storage(&storage).unwrap().is_none());
        // Rollback restores exact original bytes
        assert!(rollback_from_backup(&storage).unwrap());
        assert_eq!(std::fs::read_to_string(&storage).unwrap(), orig);

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn v04_registry_discovery_excludes_kanban_even_with_sibling_repo() {
        let repo_root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join("..");
        let apps_dir = repo_root.join("apps");
        // Confirm historical sibling repo still exists on disk while retired from OS registry
        assert!(Path::new("D:/autostack/auto-kanban/pac.at").is_file());
        let extra = app_registry::manifest_repo_roots(&repo_root);
        let entries = app_registry::aggregate_scan(
            &apps_dir,
            &extra,
            &app_registry::ScanOptions::default(),
        );
        let ids: Vec<String> = entries.into_iter().map(|e| e.id).collect();
        assert!(ids.iter().any(|id| id == "013-todo"), "013-todo must be registered");
        assert!(!ids.iter().any(|id| id == "kanban"), "legacy kanban must not be registered");
    }
}
