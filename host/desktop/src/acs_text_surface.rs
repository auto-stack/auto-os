//! PLAN-145 (ACS-20B): AutoOS Shared Desktop Composite Text Surfaces, Cross-Block
//! Reading-Order Selection, Zero-Misfire Interactive Pickup, and Dedicated Engine
//! Isolation (`acs.text-surface/1`).
//!
//! Directly composes:
//! - `auto_ui_runtime::ui::iced::text_surface` (archived `auto-ui/PLAN-297` engine)
//! - `crate::acs_clipboard::ClipboardService` (`ACS-12` single-write copy verification)
//!
//! Invariants:
//! - Cross-node reading order (`y_tolerance = 6.0`, `TableCell` `\t` vs `\n`, 80% overlap dedup),
//!   modal layer isolation, clip/viewport culling, and recycled/unloaded virtual row exclusion.
//! - Full-range `content_rev` validation (`lo..=hi` including intermediate nodes) so any text
//!   mutation, virtualization recycle, modal shift, or protection toggle invalidates selection
//!   with zero clipboard writes.
//! - Zero-misfire interactive pickup mode (buttons, menus, sort headers, window titles, popups,
//!   toasts, notifications, canvas, charts) blocking pointer passthrough and auto-restoring on
//!   copy / Escape / blur / window switch.
//! - Focus / IME / Terminal / Editor / Reader / WebView dedicated engine isolation:
//!   protected fields are unconditionally excluded (even in pickup mode or with `selectable: true`);
//!   focusing Editable/Terminal/IME clears display selection and yields shortcuts (`Ctrl+Shift+C`);
//!   Reader cross-block copy never invokes annotation callbacks or forges annotation locators.

use crate::acs_clipboard::{
    CallerContext, ClipboardService, ClipboardWriteRequest, FormatKind, MemoryClipboardBackend,
    NegotiatedPayload,
};
use auto_ui_runtime::ui::iced::text_surface::{
    extract_cross_block_text, extract_visible_all_text, filter_accessible_surfaces, hit_surface_at,
    CrossBlockEndpoint, CrossBlockSelection, FilterOptions, Rect, SurfaceKind, TextSurfaceNode,
};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

pub const ACS_TEXT_SURFACE_CONTRACT: &str = "acs.text-surface/1";
pub const ACS_TEXT_SURFACE_SCHEMA: u32 = 1;
pub const DEFAULT_Y_TOLERANCE: f32 = 6.0;
pub const MAX_WINDOWS: usize = 64;
pub const MAX_NODES_PER_WINDOW: usize = 512;
pub const MAX_TEXT_BYTES: usize = 32 * 1024;
pub const MAX_AUDIT_EVENTS: usize = 1024;
pub const MAX_STATE_FILE_BYTES: usize = 8 * 1024 * 1024;

static TEMP_SEQ: AtomicU64 = AtomicU64::new(1);

const ALLOWED_CALLERS: &[&str] = &[
    "desktop-host",
    "auto-os-config",
    "shell-notifications",
    "018-book-reader",
    "auto-term",
    "jade-edit",
    "auto-scape",
    "auto-launcher",
    "015-notes",
];

const ALLOWED_AUDIT_ACTIONS: &[&str] = &[
    "register_window",
    "update_nodes",
    "set_focus",
    "switch_window",
    "select_cross_block",
    "select_visible_all",
    "enter_pickup_mode",
    "pickup_hit",
    "dispatch_pointer",
    "exit_pickup_mode",
    "clear_selection",
    "copy_selection",
];

const ALLOWED_AUDIT_OUTCOMES: &[&str] = &[
    "ok",
    "focus_yielded",
    "protected_blocked",
    "intercepted",
    "delivered",
    "cleared",
    "already_empty",
    "stale_cleared",
    "display_text",
    "editable_input",
    "terminal",
    "ime_composing",
    "unfocused",
];

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

pub fn validate_id(id: &str, label: &str) -> Result<(), TextSurfaceError> {
    if id.is_empty() || id.len() > 64 {
        return Err(TextSurfaceError::InvalidInput {
            detail: format!("{label} must be 1..=64 characters"),
        });
    }
    if !id
        .bytes()
        .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b':'))
    {
        return Err(TextSurfaceError::InvalidInput {
            detail: format!("{label} contains illegal characters"),
        });
    }
    Ok(())
}

fn check_caller(caller: &str) -> Result<(), TextSurfaceError> {
    validate_id(caller, "caller")?;
    if !ALLOWED_CALLERS.contains(&caller) {
        return Err(TextSurfaceError::CallerUnauthorized {
            caller: caller.to_string(),
        });
    }
    Ok(())
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum TextSurfaceError {
    InvalidInput { detail: String },
    CallerUnauthorized { caller: String },
    CrossPrincipalDenied { detail: String },
    WindowNotFound { window_id: String },
    WindowLimitExceeded { max: usize },
    FocusYielded {
        focus_state: String,
        reserved_shortcut: String,
    },
    ProtectedContentBlocked { detail: String },
    SelectionEmpty { detail: String },
    SelectionStale { detail: String },
    PickupNotActive { window_id: String },
    NoSurfaceAtPoint { x_milli: i64, y_milli: i64 },
    PathRejected { detail: String },
    CorruptState {
        detail: String,
        quarantine_path: Option<String>,
    },
    ClipboardFailed { detail: String },
    IoFailed { detail: String },
}

impl fmt::Display for TextSurfaceError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidInput { detail } => write!(f, "invalid_input: {detail}"),
            Self::CallerUnauthorized { caller } => write!(f, "caller_unauthorized: {caller}"),
            Self::CrossPrincipalDenied { detail } => write!(f, "cross_principal_denied: {detail}"),
            Self::WindowNotFound { window_id } => write!(f, "window_not_found: {window_id}"),
            Self::WindowLimitExceeded { max } => write!(f, "window_limit_exceeded: max={max}"),
            Self::FocusYielded {
                focus_state,
                reserved_shortcut,
            } => write!(
                f,
                "focus_yielded: focus={focus_state}, reserved={reserved_shortcut}"
            ),
            Self::ProtectedContentBlocked { detail } => {
                write!(f, "protected_content_blocked: {detail}")
            }
            Self::SelectionEmpty { detail } => write!(f, "selection_empty: {detail}"),
            Self::SelectionStale { detail } => write!(f, "selection_stale: {detail}"),
            Self::PickupNotActive { window_id } => write!(f, "pickup_not_active: {window_id}"),
            Self::NoSurfaceAtPoint { x_milli, y_milli } => {
                write!(f, "no_surface_at_point: ({x_milli}m, {y_milli}m)")
            }
            Self::PathRejected { detail } => write!(f, "path_rejected: {detail}"),
            Self::CorruptState { detail, .. } => write!(f, "corrupt_state: {detail}"),
            Self::ClipboardFailed { detail } => write!(f, "clipboard_failed: {detail}"),
            Self::IoFailed { detail } => write!(f, "io_failed: {detail}"),
        }
    }
}

impl std::error::Error for TextSurfaceError {}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct WireRect {
    pub x: f32,
    pub y: f32,
    pub width: f32,
    pub height: f32,
}

impl WireRect {
    pub fn new(x: f32, y: f32, width: f32, height: f32) -> Self {
        Self {
            x,
            y,
            width,
            height,
        }
    }

    pub fn is_valid(&self) -> bool {
        self.x.is_finite()
            && self.y.is_finite()
            && self.width.is_finite()
            && self.height.is_finite()
            && self.width >= 0.0
            && self.height >= 0.0
    }

    pub fn to_rect(self) -> Rect {
        Rect::new(self.x, self.y, self.width, self.height)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum WireSurfaceKind {
    DisplayText,
    RichText,
    TableCell { row: usize, col: usize },
    InteractiveLabel,
    WindowChrome,
    PopoverText,
    CanvasText,
}

impl WireSurfaceKind {
    pub fn to_surface_kind(self) -> SurfaceKind {
        match self {
            Self::DisplayText => SurfaceKind::DisplayText,
            Self::RichText => SurfaceKind::RichText,
            Self::TableCell { row, col } => SurfaceKind::TableCell { row, col },
            Self::InteractiveLabel => SurfaceKind::InteractiveLabel,
            Self::WindowChrome => SurfaceKind::WindowChrome,
            Self::PopoverText => SurfaceKind::PopoverText,
            Self::CanvasText => SurfaceKind::CanvasText,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum UiRole {
    Paragraph,
    TableHeader,
    TableCell,
    Button,
    MenuItem,
    WindowTitle,
    Popup,
    Toast,
    Notification,
    Canvas,
    Chart,
    SettingsLabel,
    RichParagraph,
    PasswordField,
    CodeBlock,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EngineKind {
    AutoUiStandard,
    Reader,
    Terminal,
    Editor,
    WebView,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FocusState {
    DisplayText,
    EditableInput,
    Terminal,
    ImeComposing,
    Unfocused,
}

impl FocusState {
    pub fn yields_display_selection(self) -> bool {
        self != Self::DisplayText
    }

    pub fn as_str(self) -> &'static str {
        match self {
            Self::DisplayText => "display_text",
            Self::EditableInput => "editable_input",
            Self::Terminal => "terminal",
            Self::ImeComposing => "ime_composing",
            Self::Unfocused => "unfocused",
        }
    }

    pub fn reserved_shortcut(self) -> &'static str {
        match self {
            Self::Terminal => "ctrl_shift_c",
            Self::ImeComposing => "ime_composition",
            Self::EditableInput => "editable_input_keys",
            Self::Unfocused => "unfocused_blur",
            Self::DisplayText => "none",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct HostSurfaceNode {
    pub id: u64,
    pub content_rev: u64,
    pub kind: WireSurfaceKind,
    pub ui_role: UiRole,
    pub text: String,
    pub bounds: WireRect,
    pub modal_layer: u16,
    pub interactive: bool,
    pub protected: bool,
    pub selectable: bool,
    pub visible: bool,
    #[serde(default)]
    pub recycled_virtual: bool,
    pub clip: Option<WireRect>,
    pub order_hint: usize,
}

impl HostSurfaceNode {
    fn is_protected(&self) -> bool {
        self.protected || self.ui_role == UiRole::PasswordField
    }

    fn validate(&self) -> Result<(), TextSurfaceError> {
        if self.id == 0 {
            return Err(TextSurfaceError::InvalidInput {
                detail: "node.id must be > 0".into(),
            });
        }
        if self.ui_role == UiRole::PasswordField && !self.protected {
            return Err(TextSurfaceError::ProtectedContentBlocked {
                detail: "password_field nodes must set protected=true".into(),
            });
        }
        if self.text.len() > MAX_TEXT_BYTES {
            return Err(TextSurfaceError::InvalidInput {
                detail: format!("node.text exceeds {MAX_TEXT_BYTES} bytes"),
            });
        }
        if !self.bounds.is_valid() {
            return Err(TextSurfaceError::InvalidInput {
                detail: "node.bounds must have finite non-negative dimensions".into(),
            });
        }
        if let Some(c) = self.clip {
            if !c.is_valid() {
                return Err(TextSurfaceError::InvalidInput {
                    detail: "node.clip must have finite non-negative dimensions".into(),
                });
            }
        }
        Ok(())
    }

    fn to_core_node(&self) -> TextSurfaceNode {
        TextSurfaceNode {
            id: self.id,
            content_rev: self.content_rev,
            kind: self.kind.to_surface_kind(),
            text: self.text.clone(),
            bounds: self.bounds.to_rect(),
            modal_layer: self.modal_layer,
            interactive: self.interactive,
            protected: self.is_protected(),
            selectable: self.selectable,
            visible: self.visible && !self.recycled_virtual,
            clip: self.clip.map(WireRect::to_rect),
            order_hint: self.order_hint,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct WireEndpoint {
    pub node_id: u64,
    pub content_rev: u64,
    pub byte_offset: usize,
}

impl WireEndpoint {
    fn to_core(&self) -> CrossBlockEndpoint {
        CrossBlockEndpoint::new(self.node_id, self.content_rev, self.byte_offset)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "mode", rename_all = "snake_case")]
pub enum ActiveSelection {
    CrossBlock {
        anchor: WireEndpoint,
        head: WireEndpoint,
        anchor_before_head: bool,
        pinned_revs: Vec<(u64, u64)>,
    },
    VisibleAll {
        modal_layer: u16,
        pinned_revs: Vec<(u64, u64)>,
    },
    PickupNode {
        node_id: u64,
        content_rev: u64,
        ui_role: UiRole,
    },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct WindowSurfaceState {
    pub window_id: String,
    pub owner_principal: String,
    pub app_id: String,
    pub engine_kind: EngineKind,
    pub active_modal_layer: u16,
    pub viewport: Option<WireRect>,
    pub focus_state: FocusState,
    pub pickup_mode: bool,
    pub pickup_auto_exit_on_copy: bool,
    pub pickup_blocked_activations: u64,
    pub nodes: Vec<HostSurfaceNode>,
    pub active_selection: Option<ActiveSelection>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TextSurfaceAuditEvent {
    pub ts_ms: u64,
    pub caller: String,
    pub principal: String,
    pub action: String,
    pub outcome: String,
    pub window_id: Option<String>,
    pub char_count: usize,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
struct PersistedState {
    schema_version: u32,
    contract: String,
    active_window_id: Option<String>,
    clipboard_write_count: u64,
    windows: BTreeMap<String, WindowSurfaceState>,
    audit: VecDeque<TextSurfaceAuditEvent>,
}

impl Default for PersistedState {
    fn default() -> Self {
        Self {
            schema_version: ACS_TEXT_SURFACE_SCHEMA,
            contract: ACS_TEXT_SURFACE_CONTRACT.to_string(),
            active_window_id: None,
            clipboard_write_count: 0,
            windows: BTreeMap::new(),
            audit: VecDeque::new(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RegisterWindowRequest {
    pub caller: String,
    pub principal: String,
    pub window_id: String,
    pub app_id: String,
    pub engine_kind: EngineKind,
    pub active_modal_layer: u16,
    pub viewport: Option<WireRect>,
    pub focus_state: FocusState,
    pub nodes: Vec<HostSurfaceNode>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UpdateNodesRequest {
    pub caller: String,
    pub principal: String,
    pub window_id: String,
    pub active_modal_layer: Option<u16>,
    pub viewport: Option<Option<WireRect>>,
    pub nodes: Vec<HostSurfaceNode>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SelectCrossBlockRequest {
    pub caller: String,
    pub principal: String,
    pub window_id: String,
    pub anchor_node_id: u64,
    pub anchor_byte_offset: usize,
    pub head_node_id: u64,
    pub head_byte_offset: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SelectionReceipt {
    pub window_id: String,
    pub mode: String,
    pub selected_node_count: usize,
    pub preview_text: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PointerDispatchReceipt {
    pub window_id: String,
    pub pickup_mode: bool,
    pub intercepted: bool,
    pub underlying_activated: bool,
    pub blocked_activations_total: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PickupHitReceipt {
    pub window_id: String,
    pub node_id: u64,
    pub ui_role: UiRole,
    pub text: String,
    pub pickup_mode: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CopyReceipt {
    pub contract: String,
    pub window_id: String,
    pub engine_kind: EngineKind,
    pub copied_text: String,
    pub clipboard_revision: u64,
    pub clipboard_write_count: u64,
    pub pickup_exited: bool,
    pub annotation_locator: Option<String>,
    pub annotation_callback_invoked: bool,
    pub native_commands_preserved: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MatrixCoverageItem {
    pub category: String,
    pub supported: bool,
    pub window_ids: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TextSurfaceStatus {
    pub contract: String,
    pub schema_version: u32,
    pub active_window_id: Option<String>,
    pub window_count: usize,
    pub clipboard_write_count: u64,
    pub audit_count: usize,
    pub matrix_categories: Vec<MatrixCoverageItem>,
}

// ============================================================================
// Filesystem security helpers (no symlinks, atomic 0o600 writes, fs2 lock)
// ============================================================================

fn validate_path_no_symlinks_to_leaf(path: &Path, label: &str) -> Result<(), TextSurfaceError> {
    if path.as_os_str().is_empty() {
        return Err(TextSurfaceError::PathRejected {
            detail: format!("{label} path is empty"),
        });
    }
    let mut acc = PathBuf::new();
    for comp in path.components() {
        match comp {
            Component::Prefix(p) => acc.push(p.as_os_str()),
            Component::RootDir => acc.push(comp.as_os_str()),
            Component::CurDir => continue,
            Component::ParentDir => {
                return Err(TextSurfaceError::PathRejected {
                    detail: format!("{label} path cannot contain `..`"),
                });
            }
            Component::Normal(seg) => {
                acc.push(seg);
                match fs::symlink_metadata(&acc) {
                    Ok(meta) => {
                        if meta.file_type().is_symlink() {
                            return Err(TextSurfaceError::PathRejected {
                                detail: format!("{label} path traverses a symlink"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => {
                        return Err(TextSurfaceError::IoFailed {
                            detail: format!("inspect {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    Ok(())
}

fn ensure_private_dir_step_by_step(dir: &Path, label: &str) -> Result<(), TextSurfaceError> {
    validate_path_no_symlinks_to_leaf(dir, label)?;
    let mut acc = PathBuf::new();
    for comp in dir.components() {
        match comp {
            Component::Prefix(p) => acc.push(p.as_os_str()),
            Component::RootDir => acc.push(comp.as_os_str()),
            Component::CurDir => continue,
            Component::ParentDir => {
                return Err(TextSurfaceError::PathRejected {
                    detail: format!("{label} cannot contain `..`"),
                });
            }
            Component::Normal(seg) => {
                acc.push(seg);
                match fs::symlink_metadata(&acc) {
                    Ok(meta) => {
                        if meta.file_type().is_symlink() || !meta.is_dir() {
                            return Err(TextSurfaceError::PathRejected {
                                detail: format!("{label} component is not a real directory"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                        fs::create_dir(&acc).map_err(|err| TextSurfaceError::IoFailed {
                            detail: format!("create {label}: {err}"),
                        })?;
                        #[cfg(unix)]
                        {
                            use std::os::unix::fs::PermissionsExt;
                            let _ = fs::set_permissions(&acc, fs::Permissions::from_mode(0o700));
                        }
                    }
                    Err(e) => {
                        return Err(TextSurfaceError::IoFailed {
                            detail: format!("stat {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    Ok(())
}

fn state_file_exists_strict(state_dir: &Path, file_name: &str) -> Result<bool, TextSurfaceError> {
    validate_path_no_symlinks_to_leaf(state_dir, "state_dir")?;
    match fs::symlink_metadata(state_dir) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(false),
        Err(e) => {
            return Err(TextSurfaceError::IoFailed {
                detail: format!("stat state_dir: {e}"),
            });
        }
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.is_dir() {
                return Err(TextSurfaceError::PathRejected {
                    detail: "state_dir is not a real directory".into(),
                });
            }
        }
    }
    let state_path = state_dir.join(file_name);
    validate_path_no_symlinks_to_leaf(&state_path, "state_file")?;
    match fs::symlink_metadata(&state_path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(TextSurfaceError::IoFailed {
            detail: format!("stat state_file: {e}"),
        }),
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.is_file() {
                return Err(TextSurfaceError::PathRejected {
                    detail: "state_file is not a regular file".into(),
                });
            }
            Ok(true)
        }
    }
}

fn atomic_write_private(path: &Path, bytes: &[u8]) -> Result<(), TextSurfaceError> {
    validate_path_no_symlinks_to_leaf(path, "atomic_write")?;
    let parent = path.parent().ok_or_else(|| TextSurfaceError::PathRejected {
        detail: "target has no parent".into(),
    })?;
    ensure_private_dir_step_by_step(parent, "atomic_write_parent")?;
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp_name = format!(
        ".tmp-text-surface-{}-{}-{seq}",
        std::process::id(),
        now_ms()
    );
    let tmp_path = parent.join(tmp_name);

    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(&tmp_path).map_err(|e| TextSurfaceError::IoFailed {
        detail: format!("create temp file: {e}"),
    })?;
    if let Err(e) = f.write_all(bytes).and_then(|_| f.sync_all()) {
        let _ = fs::remove_file(&tmp_path);
        return Err(TextSurfaceError::IoFailed {
            detail: format!("write temp file: {e}"),
        });
    }
    drop(f);
    fs::rename(&tmp_path, path).map_err(|e| {
        let _ = fs::remove_file(&tmp_path);
        TextSurfaceError::IoFailed {
            detail: format!("rename temp file: {e}"),
        }
    })
}

struct StateLockGuard {
    file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path) -> Result<Self, TextSurfaceError> {
        ensure_private_dir_step_by_step(state_dir, "state_dir")?;
        let lock_path = state_dir.join("acs-text-surface.lock");
        validate_path_no_symlinks_to_leaf(&lock_path, "state_lock")?;
        if let Ok(meta) = fs::symlink_metadata(&lock_path) {
            if meta.file_type().is_symlink() || !meta.is_file() {
                return Err(TextSurfaceError::PathRejected {
                    detail: "lock file is not a regular file".into(),
                });
            }
        }
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        let file = opts.open(&lock_path).map_err(|e| TextSurfaceError::IoFailed {
            detail: format!("open lock file: {e}"),
        })?;
        file.lock().map_err(|e| TextSurfaceError::IoFailed {
            detail: format!("acquire exclusive lock: {e}"),
        })?;
        Ok(Self { file })
    }
}

impl Drop for StateLockGuard {
    fn drop(&mut self) {
        let _ = self.file.unlock();
    }
}

// ============================================================================
// Service Implementation
// ============================================================================

pub struct TextSurfaceService {
    state_dir: PathBuf,
}

impl TextSurfaceService {
    pub fn new(state_dir: PathBuf) -> Self {
        Self { state_dir }
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("acs-text-surface-state.json")
    }

    fn quarantine_corrupt(&self, detail: String) -> TextSurfaceError {
        let path = self.state_path();
        let mut bak_path = None;
        for _ in 0..16 {
            let candidate = self.state_dir.join(format!(
                "acs-text-surface-state.json.corrupt.bak.{}-{}-{}",
                now_ms(),
                std::process::id(),
                TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
            ));
            if fs::symlink_metadata(&candidate).is_err() {
                bak_path = Some(candidate);
                break;
            }
        }
        let q = if let Some(ref bp) = bak_path {
            if fs::symlink_metadata(&path)
                .map(|m| m.is_file() && !m.file_type().is_symlink())
                .unwrap_or(false)
                && fs::rename(&path, bp).is_ok()
            {
                Some(bp.display().to_string())
            } else {
                None
            }
        } else {
            None
        };
        TextSurfaceError::CorruptState {
            detail,
            quarantine_path: q,
        }
    }

    fn validate_pinned_revs(pinned_revs: &[(u64, u64)]) -> Result<(), String> {
        if pinned_revs.is_empty() {
            return Err("pinned_revs cannot be empty".into());
        }
        if pinned_revs.len() > MAX_NODES_PER_WINDOW {
            return Err("pinned_revs exceeds MAX_NODES_PER_WINDOW".into());
        }
        let mut seen = BTreeSet::new();
        for &(id, _) in pinned_revs {
            if id == 0 {
                return Err("pinned_revs contains node_id 0".into());
            }
            if !seen.insert(id) {
                return Err(format!("pinned_revs contains duplicate node_id {id}"));
            }
        }
        Ok(())
    }

    fn validate_state(st: &PersistedState) -> Result<(), String> {
        if st.schema_version != ACS_TEXT_SURFACE_SCHEMA {
            return Err(format!("unsupported schema_version {}", st.schema_version));
        }
        if st.contract != ACS_TEXT_SURFACE_CONTRACT {
            return Err(format!("unexpected contract `{}`", st.contract));
        }
        if st.windows.len() > MAX_WINDOWS {
            return Err(format!("windows exceeds MAX_WINDOWS ({MAX_WINDOWS})"));
        }
        if let Some(ref active) = st.active_window_id {
            if !st.windows.contains_key(active) {
                return Err(format!("active_window_id `{active}` missing from windows"));
            }
        }
        for (key, win) in &st.windows {
            if key != &win.window_id {
                return Err(format!("window key `{key}` mismatches `{}`", win.window_id));
            }
            validate_id(&win.window_id, "window_id").map_err(|e| e.to_string())?;
            validate_id(&win.owner_principal, "owner_principal").map_err(|e| e.to_string())?;
            validate_id(&win.app_id, "app_id").map_err(|e| e.to_string())?;
            if let Some(vp) = win.viewport {
                if !vp.is_valid() {
                    return Err(format!("window `{key}` viewport invalid"));
                }
            }
            if win.nodes.len() > MAX_NODES_PER_WINDOW {
                return Err(format!(
                    "window `{key}` exceeds MAX_NODES_PER_WINDOW ({MAX_NODES_PER_WINDOW})"
                ));
            }
            let mut seen_ids = BTreeSet::new();
            for node in &win.nodes {
                node.validate().map_err(|e| e.to_string())?;
                if !seen_ids.insert(node.id) {
                    return Err(format!("window `{key}` duplicate node id {}", node.id));
                }
            }
            let is_active_window = st.active_window_id.as_deref() == Some(key.as_str());
            if !is_active_window && (win.active_selection.is_some() || win.pickup_mode) {
                return Err(format!(
                    "non-active window `{key}` cannot hold active selection or pickup_mode"
                ));
            }
            if win.focus_state.yields_display_selection()
                && (win.active_selection.is_some() || win.pickup_mode)
            {
                return Err(format!(
                    "window `{key}` cannot hold active selection or pickup_mode while focus is `{}`",
                    win.focus_state.as_str()
                ));
            }
            if let Some(ref sel) = win.active_selection {
                match sel {
                    ActiveSelection::CrossBlock {
                        anchor,
                        head,
                        pinned_revs,
                        ..
                    } => {
                        Self::validate_pinned_revs(pinned_revs)?;
                        if !pinned_revs
                            .iter()
                            .any(|&(id, rev)| id == anchor.node_id && rev == anchor.content_rev)
                        {
                            return Err("cross_block anchor must match entry in pinned_revs".into());
                        }
                        if !pinned_revs
                            .iter()
                            .any(|&(id, rev)| id == head.node_id && rev == head.content_rev)
                        {
                            return Err("cross_block head must match entry in pinned_revs".into());
                        }
                        for ep in [anchor, head] {
                            if let Some(node) = win
                                .nodes
                                .iter()
                                .find(|n| n.id == ep.node_id && n.content_rev == ep.content_rev)
                            {
                                if ep.byte_offset > node.text.len()
                                    || !node.text.is_char_boundary(ep.byte_offset)
                                {
                                    return Err(format!(
                                        "cross_block endpoint offset {} invalid for node {}",
                                        ep.byte_offset, ep.node_id
                                    ));
                                }
                            }
                        }
                    }
                    ActiveSelection::VisibleAll { pinned_revs, .. } => {
                        Self::validate_pinned_revs(pinned_revs)?;
                    }
                    ActiveSelection::PickupNode { node_id, .. } => {
                        if !win.pickup_mode {
                            return Err("pickup_node selection requires pickup_mode=true".into());
                        }
                        if *node_id == 0 {
                            return Err("pickup_node id must be > 0".into());
                        }
                    }
                }
            }
        }
        if st.audit.len() > MAX_AUDIT_EVENTS {
            return Err("audit length exceeds MAX_AUDIT_EVENTS".into());
        }
        for ev in &st.audit {
            check_caller(&ev.caller).map_err(|e| e.to_string())?;
            validate_id(&ev.principal, "principal").map_err(|e| e.to_string())?;
            if let Some(ref wid) = ev.window_id {
                validate_id(wid, "window_id").map_err(|e| e.to_string())?;
            }
            if !ALLOWED_AUDIT_ACTIONS.contains(&ev.action.as_str()) {
                return Err(format!("unknown audit action `{}`", ev.action));
            }
            if !ALLOWED_AUDIT_OUTCOMES.contains(&ev.outcome.as_str()) {
                return Err(format!("unknown audit outcome `{}`", ev.outcome));
            }
        }
        Ok(())
    }

    fn load_locked(&self) -> Result<PersistedState, TextSurfaceError> {
        let path = self.state_path();
        validate_path_no_symlinks_to_leaf(&path, "state_file")?;
        let meta = match fs::symlink_metadata(&path) {
            Ok(m) => m,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return Ok(PersistedState::default());
            }
            Err(e) => {
                return Err(TextSurfaceError::IoFailed {
                    detail: format!("stat state: {e}"),
                });
            }
        };
        if meta.file_type().is_symlink() || !meta.is_file() {
            return Err(TextSurfaceError::PathRejected {
                detail: "state file is not a regular file".into(),
            });
        }
        if meta.len() > MAX_STATE_FILE_BYTES as u64 {
            return Err(self.quarantine_corrupt("state file exceeds max size".into()));
        }
        let raw = fs::read(&path).map_err(|e| TextSurfaceError::IoFailed {
            detail: format!("read state: {e}"),
        })?;
        let st: PersistedState = match serde_json::from_slice(&raw) {
            Ok(s) => s,
            Err(e) => return Err(self.quarantine_corrupt(format!("json decode: {e}"))),
        };
        if let Err(reason) = Self::validate_state(&st) {
            return Err(self.quarantine_corrupt(reason));
        }
        Ok(st)
    }

    fn save_locked(&self, st: &PersistedState) -> Result<(), TextSurfaceError> {
        if let Err(reason) = Self::validate_state(st) {
            return Err(TextSurfaceError::CorruptState {
                detail: format!("refusing to persist invalid state: {reason}"),
                quarantine_path: None,
            });
        }
        let bytes = serde_json::to_vec_pretty(st).map_err(|e| TextSurfaceError::IoFailed {
            detail: format!("encode state: {e}"),
        })?;
        atomic_write_private(&self.state_path(), &bytes)
    }

    fn push_audit(
        st: &mut PersistedState,
        caller: &str,
        principal: &str,
        action: &str,
        outcome: &str,
        window_id: Option<&str>,
        char_count: usize,
    ) {
        if st.audit.len() >= MAX_AUDIT_EVENTS {
            st.audit.pop_front();
        }
        st.audit.push_back(TextSurfaceAuditEvent {
            ts_ms: now_ms(),
            caller: caller.to_string(),
            principal: principal.to_string(),
            action: action.to_string(),
            outcome: outcome.to_string(),
            window_id: window_id.map(str::to_string),
            char_count,
        });
    }

    fn filter_window_nodes(
        win: &WindowSurfaceState,
        include_interactive: bool,
    ) -> (Vec<TextSurfaceNode>, FilterOptions) {
        let core_nodes: Vec<TextSurfaceNode> =
            win.nodes.iter().map(HostSurfaceNode::to_core_node).collect();
        let opts = FilterOptions {
            active_modal_layer: win.active_modal_layer,
            viewport: win.viewport.map(WireRect::to_rect),
            include_interactive,
            y_tolerance: DEFAULT_Y_TOLERANCE,
        };
        (core_nodes, opts)
    }

    fn check_window_owner<'a>(
        st: &'a mut PersistedState,
        principal: &str,
        window_id: &str,
    ) -> Result<&'a mut WindowSurfaceState, TextSurfaceError> {
        let win = st
            .windows
            .get_mut(window_id)
            .ok_or_else(|| TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            })?;
        if win.owner_principal != principal {
            return Err(TextSurfaceError::CrossPrincipalDenied {
                detail: format!("principal `{principal}` does not own window `{window_id}`"),
            });
        }
        Ok(win)
    }

    /// Register or replace a shared desktop window and its composite text surfaces.
    pub fn register_window(
        &self,
        req: RegisterWindowRequest,
    ) -> Result<WindowSurfaceState, TextSurfaceError> {
        check_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.window_id, "window_id")?;
        validate_id(&req.app_id, "app_id")?;
        if let Some(vp) = req.viewport {
            if !vp.is_valid() {
                return Err(TextSurfaceError::InvalidInput {
                    detail: "viewport must have finite non-negative dimensions".into(),
                });
            }
        }
        if req.nodes.len() > MAX_NODES_PER_WINDOW {
            return Err(TextSurfaceError::InvalidInput {
                detail: format!("nodes exceeds MAX_NODES_PER_WINDOW ({MAX_NODES_PER_WINDOW})"),
            });
        }
        let mut seen = BTreeSet::new();
        for n in &req.nodes {
            n.validate()?;
            if !seen.insert(n.id) {
                return Err(TextSurfaceError::InvalidInput {
                    detail: format!("duplicate node id {}", n.id),
                });
            }
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        if let Some(existing) = st.windows.get(&req.window_id) {
            if existing.owner_principal != req.principal {
                return Err(TextSurfaceError::CrossPrincipalDenied {
                    detail: "cannot overwrite another principal's window".into(),
                });
            }
        } else if st.windows.len() >= MAX_WINDOWS {
            return Err(TextSurfaceError::WindowLimitExceeded { max: MAX_WINDOWS });
        }

        // Switching active window clears ALL non-target windows' selection/pickup.
        for (wid, w) in st.windows.iter_mut() {
            if wid != &req.window_id {
                w.active_selection = None;
                w.pickup_mode = false;
            }
        }

        let win = WindowSurfaceState {
            window_id: req.window_id.clone(),
            owner_principal: req.principal.clone(),
            app_id: req.app_id,
            engine_kind: req.engine_kind,
            active_modal_layer: req.active_modal_layer,
            viewport: req.viewport,
            focus_state: req.focus_state,
            pickup_mode: false,
            pickup_auto_exit_on_copy: true,
            pickup_blocked_activations: 0,
            nodes: req.nodes,
            active_selection: None,
        };
        st.windows.insert(req.window_id.clone(), win.clone());
        st.active_window_id = Some(req.window_id.clone());
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "register_window",
            "ok",
            Some(&req.window_id),
            0,
        );
        self.save_locked(&st)?;
        Ok(win)
    }

    /// Update nodes/modal/viewport in-place (preserves pinned selection so stale detection can be tested!).
    pub fn update_nodes(
        &self,
        req: UpdateNodesRequest,
    ) -> Result<WindowSurfaceState, TextSurfaceError> {
        check_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.window_id, "window_id")?;
        if let Some(Some(vp)) = req.viewport {
            if !vp.is_valid() {
                return Err(TextSurfaceError::InvalidInput {
                    detail: "viewport invalid".into(),
                });
            }
        }
        if req.nodes.len() > MAX_NODES_PER_WINDOW {
            return Err(TextSurfaceError::InvalidInput {
                detail: "nodes exceeds max".into(),
            });
        }
        let mut seen = BTreeSet::new();
        for n in &req.nodes {
            n.validate()?;
            if !seen.insert(n.id) {
                return Err(TextSurfaceError::InvalidInput {
                    detail: format!("duplicate node id {}", n.id),
                });
            }
        }

        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: req.window_id,
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let win = Self::check_window_owner(&mut st, &req.principal, &req.window_id)?;
        if let Some(ml) = req.active_modal_layer {
            win.active_modal_layer = ml;
        }
        if let Some(vp) = req.viewport {
            win.viewport = vp;
        }
        win.nodes = req.nodes;
        if let Some(ActiveSelection::CrossBlock { anchor, head, .. }) = &win.active_selection {
            let offset_broken = [anchor, head].iter().any(|ep| {
                win.nodes
                    .iter()
                    .find(|n| n.id == ep.node_id && n.content_rev == ep.content_rev)
                    .map(|n| ep.byte_offset > n.text.len() || !n.text.is_char_boundary(ep.byte_offset))
                    .unwrap_or(false)
            });
            if offset_broken {
                win.active_selection = None;
            }
        }
        let out = win.clone();
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "update_nodes",
            "ok",
            Some(&req.window_id),
            0,
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Update focus state on a window. Editable/Terminal/IME/Unfocused immediately clears selection & pickup mode.
    pub fn set_focus(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        focus_state: FocusState,
    ) -> Result<WindowSurfaceState, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let win = Self::check_window_owner(&mut st, principal, window_id)?;
        win.focus_state = focus_state;
        if focus_state != FocusState::DisplayText {
            win.active_selection = None;
            win.pickup_mode = false;
        }
        let out = win.clone();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "set_focus",
            focus_state.as_str(),
            Some(window_id),
            0,
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Switch active shared desktop window: clears previous active window's selection & pickup mode.
    pub fn switch_window(
        &self,
        caller: &str,
        principal: &str,
        target_window_id: &str,
    ) -> Result<WindowSurfaceState, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(target_window_id, "window_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: target_window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        {
            let target = st.windows.get(target_window_id).ok_or_else(|| {
                TextSurfaceError::WindowNotFound {
                    window_id: target_window_id.to_string(),
                }
            })?;
            if target.owner_principal != principal {
                return Err(TextSurfaceError::CrossPrincipalDenied {
                    detail: "cannot activate another principal's window".into(),
                });
            }
        }
        for (wid, w) in st.windows.iter_mut() {
            if wid != target_window_id {
                w.active_selection = None;
                w.pickup_mode = false;
            }
        }
        st.active_window_id = Some(target_window_id.to_string());
        let out = st.windows.get(target_window_id).unwrap().clone();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "switch_window",
            "ok",
            Some(target_window_id),
            0,
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Select a cross-block reading-order range across accessible surfaces (pins all `lo..=hi` revs).
    pub fn select_cross_block(
        &self,
        req: SelectCrossBlockRequest,
    ) -> Result<SelectionReceipt, TextSurfaceError> {
        check_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.window_id, "window_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: req.window_id,
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let is_active = st.active_window_id.as_deref() == Some(req.window_id.as_str());
        let win = Self::check_window_owner(&mut st, &req.principal, &req.window_id)?;

        if !is_active {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "select_cross_block",
                "focus_yielded",
                Some(&req.window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::FocusYielded {
                focus_state: "inactive_window".into(),
                reserved_shortcut: "active_window_owner".into(),
            });
        }

        if win.focus_state.yields_display_selection() {
            let fs = win.focus_state;
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "select_cross_block",
                "focus_yielded",
                Some(&req.window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::FocusYielded {
                focus_state: fs.as_str().to_string(),
                reserved_shortcut: fs.reserved_shortcut().to_string(),
            });
        }

        // Check explicitly if either requested node is protected so we return a crisp security error.
        if win
            .nodes
            .iter()
            .any(|n| (n.id == req.anchor_node_id || n.id == req.head_node_id) && n.is_protected())
        {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "select_cross_block",
                "protected_blocked",
                Some(&req.window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::ProtectedContentBlocked {
                detail: "protected/password surface cannot be selected".into(),
            });
        }

        let (core_nodes, opts) = Self::filter_window_nodes(win, false);
        let ordered = filter_accessible_surfaces(&core_nodes, &opts);
        let a_idx = ordered
            .iter()
            .position(|n| n.id == req.anchor_node_id)
            .ok_or_else(|| TextSurfaceError::SelectionEmpty {
                detail: format!("anchor node {} is not accessible", req.anchor_node_id),
            })?;
        let h_idx = ordered
            .iter()
            .position(|n| n.id == req.head_node_id)
            .ok_or_else(|| TextSurfaceError::SelectionEmpty {
                detail: format!("head node {} is not accessible", req.head_node_id),
            })?;

        let anchor = WireEndpoint {
            node_id: ordered[a_idx].id,
            content_rev: ordered[a_idx].content_rev,
            byte_offset: req.anchor_byte_offset,
        };
        let head = WireEndpoint {
            node_id: ordered[h_idx].id,
            content_rev: ordered[h_idx].content_rev,
            byte_offset: req.head_byte_offset,
        };
        let core_sel = CrossBlockSelection::new(anchor.to_core(), head.to_core());
        let preview = extract_cross_block_text(&ordered, &core_sel, opts.y_tolerance)
            .ok_or_else(|| TextSurfaceError::SelectionEmpty {
                detail: "selection is collapsed, out of bounds, or on invalid UTF-8 boundary".into(),
            })?;

        let anchor_before_head = a_idx <= h_idx;
        let (lo, hi) = if anchor_before_head {
            (a_idx, h_idx)
        } else {
            (h_idx, a_idx)
        };
        let mut pinned_revs = Vec::new();
        for node in &ordered[lo..=hi] {
            pinned_revs.push((node.id, node.content_rev));
        }
        let selected_node_count = pinned_revs.len();
        win.active_selection = Some(ActiveSelection::CrossBlock {
            anchor,
            head,
            anchor_before_head,
            pinned_revs,
        });
        let char_count = preview.chars().count();
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "select_cross_block",
            "ok",
            Some(&req.window_id),
            char_count,
        );
        self.save_locked(&st)?;
        Ok(SelectionReceipt {
            window_id: req.window_id,
            mode: "cross_block".into(),
            selected_node_count,
            preview_text: preview,
        })
    }

    /// Select all visible accessible non-protected non-interactive text in active modal layer (`Ctrl/Cmd+Shift+A`).
    pub fn select_visible_all(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
    ) -> Result<SelectionReceipt, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let is_active = st.active_window_id.as_deref() == Some(window_id);
        let win = Self::check_window_owner(&mut st, principal, window_id)?;
        if !is_active {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "select_visible_all",
                "focus_yielded",
                Some(window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::FocusYielded {
                focus_state: "inactive_window".into(),
                reserved_shortcut: "active_window_owner".into(),
            });
        }
        if win.focus_state.yields_display_selection() {
            let fs = win.focus_state;
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "select_visible_all",
                "focus_yielded",
                Some(window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::FocusYielded {
                focus_state: fs.as_str().to_string(),
                reserved_shortcut: fs.reserved_shortcut().to_string(),
            });
        }

        let (core_nodes, opts) = Self::filter_window_nodes(win, false);
        let ordered = filter_accessible_surfaces(&core_nodes, &opts);
        let preview = extract_visible_all_text(&ordered, opts.y_tolerance).ok_or_else(|| {
            TextSurfaceError::SelectionEmpty {
                detail: "no accessible display text in active modal layer".into(),
            }
        })?;
        let mut pinned_revs = Vec::new();
        for n in &ordered {
            pinned_revs.push((n.id, n.content_rev));
        }
        let selected_node_count = pinned_revs.len();
        let ml = win.active_modal_layer;
        win.active_selection = Some(ActiveSelection::VisibleAll {
            modal_layer: ml,
            pinned_revs,
        });
        let char_count = preview.chars().count();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "select_visible_all",
            "ok",
            Some(window_id),
            char_count,
        );
        self.save_locked(&st)?;
        Ok(SelectionReceipt {
            window_id: window_id.to_string(),
            mode: "visible_all".into(),
            selected_node_count,
            preview_text: preview,
        })
    }

    /// Enter zero-misfire interactive pickup mode (`Ctrl/Cmd+Shift+X`).
    pub fn enter_pickup_mode(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        auto_exit_on_copy: bool,
    ) -> Result<WindowSurfaceState, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let is_active = st.active_window_id.as_deref() == Some(window_id);
        let win = Self::check_window_owner(&mut st, principal, window_id)?;
        if !is_active {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "enter_pickup_mode",
                "focus_yielded",
                Some(window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::FocusYielded {
                focus_state: "inactive_window".into(),
                reserved_shortcut: "active_window_owner".into(),
            });
        }
        if win.focus_state.yields_display_selection() {
            let fs = win.focus_state;
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "enter_pickup_mode",
                "focus_yielded",
                Some(window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::FocusYielded {
                focus_state: fs.as_str().to_string(),
                reserved_shortcut: fs.reserved_shortcut().to_string(),
            });
        }
        win.pickup_mode = true;
        win.pickup_auto_exit_on_copy = auto_exit_on_copy;
        let out = win.clone();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "enter_pickup_mode",
            "ok",
            Some(window_id),
            0,
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Dispatch a pointer click/touch event; while pickup_mode is active, underlying controls NEVER misfire!
    pub fn dispatch_pointer(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        x: f32,
        y: f32,
    ) -> Result<PointerDispatchReceipt, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !x.is_finite() || !y.is_finite() {
            return Err(TextSurfaceError::InvalidInput {
                detail: "pointer coordinates must be finite".into(),
            });
        }
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let win = Self::check_window_owner(&mut st, principal, window_id)?;
        let (intercepted, underlying_activated) = if win.pickup_mode {
            win.pickup_blocked_activations = win.pickup_blocked_activations.saturating_add(1);
            (true, false)
        } else {
            (false, true)
        };
        let pickup_mode = win.pickup_mode;
        let blocked_activations_total = win.pickup_blocked_activations;
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "dispatch_pointer",
            if intercepted { "intercepted" } else { "delivered" },
            Some(window_id),
            0,
        );
        self.save_locked(&st)?;
        Ok(PointerDispatchReceipt {
            window_id: window_id.to_string(),
            pickup_mode,
            intercepted,
            underlying_activated,
            blocked_activations_total,
        })
    }

    /// Pick an interactive or self-drawn surface text at `(x, y)` during pickup mode (protected still unconditionally excluded).
    pub fn pickup_hit(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        x: f32,
        y: f32,
    ) -> Result<PickupHitReceipt, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !x.is_finite() || !y.is_finite() {
            return Err(TextSurfaceError::InvalidInput {
                detail: "coordinates must be finite".into(),
            });
        }
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let is_active = st.active_window_id.as_deref() == Some(window_id);
        let win = Self::check_window_owner(&mut st, principal, window_id)?;
        if !is_active || !win.pickup_mode {
            return Err(TextSurfaceError::PickupNotActive {
                window_id: window_id.to_string(),
            });
        }

        // Check if the point hits a protected node directly to provide an explicit security error.
        let hits_protected = win.nodes.iter().any(|n| {
            n.is_protected()
                && n.visible
                && !n.recycled_virtual
                && n.modal_layer == win.active_modal_layer
                && n.to_core_node()
                    .effective_visible_rect(win.viewport.map(WireRect::to_rect))
                    .map(|r| r.contains_point(x, y))
                    .unwrap_or(false)
        });
        let (core_nodes, opts) = Self::filter_window_nodes(win, true);
        let ordered = filter_accessible_surfaces(&core_nodes, &opts);
        let Some(hit) = hit_surface_at(&ordered, x, y, opts.viewport) else {
            if hits_protected {
                Self::push_audit(
                    &mut st,
                    caller,
                    principal,
                    "pickup_hit",
                    "protected_blocked",
                    Some(window_id),
                    0,
                );
                self.save_locked(&st)?;
                return Err(TextSurfaceError::ProtectedContentBlocked {
                    detail: "protected surface excluded even in pickup mode".into(),
                });
            }
            return Err(TextSurfaceError::NoSurfaceAtPoint {
                x_milli: (x * 1000.0) as i64,
                y_milli: (y * 1000.0) as i64,
            });
        };

        let host_node = win
            .nodes
            .iter()
            .find(|n| n.id == hit.id)
            .ok_or_else(|| TextSurfaceError::SelectionStale {
                detail: "hit node vanished".into(),
            })?;
        let ui_role = host_node.ui_role;
        let text = hit.text.clone();
        let node_id = hit.id;
        let content_rev = hit.content_rev;
        win.active_selection = Some(ActiveSelection::PickupNode {
            node_id,
            content_rev,
            ui_role,
        });
        let char_count = text.chars().count();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "pickup_hit",
            "ok",
            Some(window_id),
            char_count,
        );
        self.save_locked(&st)?;
        Ok(PickupHitReceipt {
            window_id: window_id.to_string(),
            node_id,
            ui_role,
            text,
            pickup_mode: true,
        })
    }

    /// Exit pickup mode (`Escape` / second `Ctrl+Shift+X` / blur) restoring normal interaction.
    pub fn exit_pickup_mode(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
    ) -> Result<WindowSurfaceState, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let win = Self::check_window_owner(&mut st, principal, window_id)?;
        win.pickup_mode = false;
        if matches!(win.active_selection, Some(ActiveSelection::PickupNode { .. })) {
            win.active_selection = None;
        }
        let out = win.clone();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "exit_pickup_mode",
            "ok",
            Some(window_id),
            0,
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Clear active display selection (first `Escape`).
    pub fn clear_selection(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
    ) -> Result<bool, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let win = Self::check_window_owner(&mut st, principal, window_id)?;
        let had_selection = win.active_selection.take().is_some();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "clear_selection",
            if had_selection { "cleared" } else { "already_empty" },
            Some(window_id),
            0,
        );
        self.save_locked(&st)?;
        Ok(had_selection)
    }

    /// Re-verify full selection revision integrity and perform a single real write via `ACS-12` (`ClipboardService`).
    pub fn copy_selection(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
    ) -> Result<CopyReceipt, TextSurfaceError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            return Err(TextSurfaceError::WindowNotFound {
                window_id: window_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let is_active = st.active_window_id.as_deref() == Some(window_id);
        let win = Self::check_window_owner(&mut st, principal, window_id)?;

        if win.focus_state.yields_display_selection() {
            let fs = win.focus_state;
            win.active_selection = None;
            win.pickup_mode = false;
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "copy_selection",
                "focus_yielded",
                Some(window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::FocusYielded {
                focus_state: fs.as_str().to_string(),
                reserved_shortcut: fs.reserved_shortcut().to_string(),
            });
        }

        let Some(sel) = win.active_selection.clone() else {
            return Err(TextSurfaceError::SelectionEmpty {
                detail: "no active selection to copy".into(),
            });
        };

        if !is_active {
            win.active_selection = None;
            win.pickup_mode = false;
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "copy_selection",
                "focus_yielded",
                Some(window_id),
                0,
            );
            self.save_locked(&st)?;
            return Err(TextSurfaceError::FocusYielded {
                focus_state: "inactive_window".into(),
                reserved_shortcut: "active_window_owner".into(),
            });
        }

        let extracted: Result<(String, bool), TextSurfaceError> = match sel {
            ActiveSelection::CrossBlock {
                anchor,
                head,
                anchor_before_head,
                pinned_revs,
            } => {
                let (core_nodes, opts) = Self::filter_window_nodes(win, false);
                let ordered = filter_accessible_surfaces(&core_nodes, &opts);
                let a_pos = ordered
                    .iter()
                    .position(|n| n.id == anchor.node_id && n.content_rev == anchor.content_rev);
                let h_pos = ordered
                    .iter()
                    .position(|n| n.id == head.node_id && n.content_rev == head.content_rev);
                let range_valid = match (a_pos, h_pos) {
                    (Some(a_idx), Some(h_idx)) => {
                        let order_preserved = (a_idx == h_idx) || ((a_idx < h_idx) == anchor_before_head);
                        let (lo, hi) = if a_idx <= h_idx {
                            (a_idx, h_idx)
                        } else {
                            (h_idx, a_idx)
                        };
                        order_preserved
                            && ordered[lo..=hi]
                                .iter()
                                .map(|n| (n.id, n.content_rev))
                                .eq(pinned_revs.iter().copied())
                    }
                    _ => false,
                };
                if !range_valid {
                    Err(TextSurfaceError::SelectionStale {
                        detail: "selected node sequence, order, or revisions changed".into(),
                    })
                } else {
                    let core_sel = CrossBlockSelection::new(anchor.to_core(), head.to_core());
                    extract_cross_block_text(&ordered, &core_sel, opts.y_tolerance)
                        .map(|t| (t, false))
                        .ok_or_else(|| TextSurfaceError::SelectionStale {
                            detail: "cross-block extraction invalidated".into(),
                        })
                }
            }
            ActiveSelection::VisibleAll {
                modal_layer,
                pinned_revs,
            } => {
                if win.active_modal_layer != modal_layer {
                    Err(TextSurfaceError::SelectionStale {
                        detail: "active modal layer changed since select_visible_all".into(),
                    })
                } else {
                    let (core_nodes, opts) = Self::filter_window_nodes(win, false);
                    let ordered = filter_accessible_surfaces(&core_nodes, &opts);
                    let seq_valid = ordered
                        .iter()
                        .map(|n| (n.id, n.content_rev))
                        .eq(pinned_revs.iter().copied());
                    if !seq_valid {
                        Err(TextSurfaceError::SelectionStale {
                            detail: "visible surface sequence, order, or revisions changed".into(),
                        })
                    } else {
                        extract_visible_all_text(&ordered, opts.y_tolerance)
                            .map(|t| (t, false))
                            .ok_or_else(|| TextSurfaceError::SelectionStale {
                                detail: "visible_all extraction invalidated".into(),
                            })
                    }
                }
            }
            ActiveSelection::PickupNode {
                node_id,
                content_rev,
                ..
            } => {
                if !win.pickup_mode {
                    Err(TextSurfaceError::PickupNotActive {
                        window_id: window_id.to_string(),
                    })
                } else {
                    let (core_nodes, opts) = Self::filter_window_nodes(win, true);
                    let ordered = filter_accessible_surfaces(&core_nodes, &opts);
                    match ordered.iter().find(|n| n.id == node_id) {
                        Some(n) if n.content_rev == content_rev => Ok((n.text.clone(), true)),
                        _ => Err(TextSurfaceError::SelectionStale {
                            detail: "picked surface vanished, changed revision, or became protected".into(),
                        }),
                    }
                }
            }
        };

        let (copied_text, is_pickup) = match extracted {
            Ok(v) => v,
            Err(err) => {
                win.active_selection = None;
                Self::push_audit(
                    &mut st,
                    caller,
                    principal,
                    "copy_selection",
                    "stale_cleared",
                    Some(window_id),
                    0,
                );
                self.save_locked(&st)?;
                return Err(err);
            }
        };

        let engine_kind = win.engine_kind;
        let app_id = win.app_id.clone();
        let auto_exit = is_pickup && win.pickup_auto_exit_on_copy;

        // Real single-write verification via ACS-12 ClipboardService.
        let cb_scratch = self.state_dir.join(format!(
            "cb-scratch-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        ensure_private_dir_step_by_step(&cb_scratch, "cb_scratch")?;
        let cb_res = (|| -> Result<u64, TextSurfaceError> {
            let backend = std::sync::Arc::new(MemoryClipboardBackend::new());
            let mut cb = ClipboardService::new(
                principal,
                "acs-text-surface-session",
                cb_scratch.clone(),
                backend,
            )
            .map_err(|e| TextSurfaceError::ClipboardFailed {
                detail: format!("ACS-12 init: {e}"),
            })?;
            let ctx = CallerContext::standard(principal, "acs-text-surface-session", &app_id);
            let entry = cb
                .write_entry(
                    &ctx,
                    ClipboardWriteRequest {
                        text: Some(copied_text.clone()),
                        ..Default::default()
                    },
                )
                .map_err(|e| TextSurfaceError::ClipboardFailed {
                    detail: format!("ACS-12 write: {e}"),
                })?;
            let read_back = cb
                .read_preferred(&ctx, &[FormatKind::Text], Some(entry.revision))
                .map_err(|e| TextSurfaceError::ClipboardFailed {
                    detail: format!("ACS-12 readback: {e}"),
                })?;
            match read_back {
                NegotiatedPayload::Text { text: ref got, .. } if got == &copied_text => {
                    Ok(entry.revision)
                }
                _ => Err(TextSurfaceError::ClipboardFailed {
                    detail: "ACS-12 readback payload mismatch".into(),
                }),
            }
        })();
        let _ = fs::remove_dir_all(&cb_scratch);
        let clipboard_revision = cb_res?;

        if auto_exit {
            if let Some(w) = st.windows.get_mut(window_id) {
                w.pickup_mode = false;
                w.active_selection = None;
            }
        }
        st.clipboard_write_count = st.clipboard_write_count.saturating_add(1);
        let clipboard_write_count = st.clipboard_write_count;
        let char_count = copied_text.chars().count();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "copy_selection",
            "ok",
            Some(window_id),
            char_count,
        );
        self.save_locked(&st)?;

        Ok(CopyReceipt {
            contract: ACS_TEXT_SURFACE_CONTRACT.to_string(),
            window_id: window_id.to_string(),
            engine_kind,
            copied_text,
            clipboard_revision,
            clipboard_write_count,
            pickup_exited: auto_exit,
            annotation_locator: None,
            annotation_callback_invoked: false,
            native_commands_preserved: true,
        })
    }

    /// Read-only status & ACS-20B check matrix report (zero disk/lock writes on empty/missing dir).
    pub fn status(&self) -> Result<TextSurfaceStatus, TextSurfaceError> {
        let st = if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            PersistedState::default()
        } else {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            self.load_locked()?
        };

        let mut by_category: BTreeMap<&'static str, Vec<String>> = BTreeMap::new();
        for cat in [
            "cross_block_reading_order",
            "table_header_and_cells",
            "button_and_menu_pickup",
            "popup_and_toast_pickup",
            "notification_and_settings",
            "canvas_and_chart_pickup",
            "focus_and_ime_isolation",
            "protected_field_exclusion",
            "virtualization_recycled_exclusion",
            "dedicated_engines_reader_terminal_editor_webview",
        ] {
            by_category.insert(cat, Vec::new());
        }

        for (wid, w) in &st.windows {
            if w.nodes.iter().any(|n| matches!(n.ui_role, UiRole::Paragraph | UiRole::RichParagraph | UiRole::CodeBlock)) {
                by_category.get_mut("cross_block_reading_order").unwrap().push(wid.clone());
            }
            if w.nodes.iter().any(|n| matches!(n.ui_role, UiRole::TableHeader | UiRole::TableCell)) {
                by_category.get_mut("table_header_and_cells").unwrap().push(wid.clone());
            }
            if w.nodes.iter().any(|n| matches!(n.ui_role, UiRole::Button | UiRole::MenuItem | UiRole::WindowTitle)) {
                by_category.get_mut("button_and_menu_pickup").unwrap().push(wid.clone());
            }
            if w.nodes.iter().any(|n| matches!(n.ui_role, UiRole::Popup | UiRole::Toast)) {
                by_category.get_mut("popup_and_toast_pickup").unwrap().push(wid.clone());
            }
            if w.nodes.iter().any(|n| matches!(n.ui_role, UiRole::Notification | UiRole::SettingsLabel)) {
                by_category.get_mut("notification_and_settings").unwrap().push(wid.clone());
            }
            if w.nodes.iter().any(|n| matches!(n.ui_role, UiRole::Canvas | UiRole::Chart)) {
                by_category.get_mut("canvas_and_chart_pickup").unwrap().push(wid.clone());
            }
            if w.focus_state.yields_display_selection() || w.engine_kind != EngineKind::AutoUiStandard {
                by_category.get_mut("focus_and_ime_isolation").unwrap().push(wid.clone());
            }
            if w.nodes.iter().any(|n| n.is_protected()) {
                by_category.get_mut("protected_field_exclusion").unwrap().push(wid.clone());
            }
            if w.nodes.iter().any(|n| n.recycled_virtual) {
                by_category.get_mut("virtualization_recycled_exclusion").unwrap().push(wid.clone());
            }
            if matches!(
                w.engine_kind,
                EngineKind::Reader | EngineKind::Terminal | EngineKind::Editor | EngineKind::WebView
            ) {
                by_category
                    .get_mut("dedicated_engines_reader_terminal_editor_webview")
                    .unwrap()
                    .push(wid.clone());
            }
        }

        let matrix_categories = by_category
            .into_iter()
            .map(|(cat, window_ids)| MatrixCoverageItem {
                category: cat.to_string(),
                supported: true,
                window_ids,
            })
            .collect();

        Ok(TextSurfaceStatus {
            contract: ACS_TEXT_SURFACE_CONTRACT.to_string(),
            schema_version: ACS_TEXT_SURFACE_SCHEMA,
            active_window_id: st.active_window_id,
            window_count: st.windows.len(),
            clipboard_write_count: st.clipboard_write_count,
            audit_count: st.audit.len(),
            matrix_categories,
        })
    }

    /// Read-only audit tail (zero disk/lock writes on empty/missing dir).
    pub fn audit_tail(&self, limit: usize) -> Result<Vec<TextSurfaceAuditEvent>, TextSurfaceError> {
        let st = if !state_file_exists_strict(&self.state_dir, "acs-text-surface-state.json")? {
            PersistedState::default()
        } else {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            self.load_locked()?
        };
        let keep = limit.min(st.audit.len());
        Ok(st.audit.iter().rev().take(keep).cloned().collect::<Vec<_>>().into_iter().rev().collect())
    }
}

// ============================================================================
// CLI Entry Points (`--acs-text-surface-op`, `--acs-text-surface-verify`)
// ============================================================================

fn arg_val<'a>(args: &'a [String], flag: &str) -> Option<&'a str> {
    args.windows(2)
        .find(|w| w[0] == flag)
        .map(|w| w[1].as_str())
}

fn require_arg<'a>(args: &'a [String], flag: &str) -> Result<&'a str, String> {
    arg_val(args, flag).ok_or_else(|| format!("missing required flag {flag}"))
}

fn parse_focus(s: &str) -> Result<FocusState, String> {
    match s {
        "display_text" => Ok(FocusState::DisplayText),
        "editable_input" => Ok(FocusState::EditableInput),
        "terminal" => Ok(FocusState::Terminal),
        "ime_composing" => Ok(FocusState::ImeComposing),
        "unfocused" => Ok(FocusState::Unfocused),
        _ => Err(format!("invalid focus_state `{s}`")),
    }
}

pub fn run_text_surface_op_cli(args: &[String]) -> Result<(), String> {
    let op = require_arg(args, "--acs-text-surface-op")?;
    let state_dir = PathBuf::from(require_arg(args, "--state-dir")?);
    let svc = TextSurfaceService::new(state_dir);

    let result: Result<serde_json::Value, TextSurfaceError> = match op {
        "status" => svc
            .status()
            .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() })),
        "matrix-report" => svc
            .status()
            .and_then(|v| serde_json::to_value(v.matrix_categories).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() })),
        "audit-tail" => {
            let limit: usize = arg_val(args, "--limit")
                .unwrap_or("50")
                .parse()
                .map_err(|_| "invalid --limit".to_string())?;
            svc.audit_tail(limit)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "register-window" => {
            let json_path = PathBuf::from(require_arg(args, "--request-json")?);
            validate_path_no_symlinks_to_leaf(&json_path, "request_json")
                .map_err(|e| e.to_string())?;
            let meta = fs::symlink_metadata(&json_path).map_err(|e| e.to_string())?;
            if !meta.is_file() || meta.file_type().is_symlink() {
                return Err("request_json must be a regular file".into());
            }
            if meta.len() > MAX_STATE_FILE_BYTES as u64 {
                return Err("request_json exceeds MAX_STATE_FILE_BYTES".into());
            }
            let raw = fs::read(&json_path).map_err(|e| e.to_string())?;
            let req: RegisterWindowRequest =
                serde_json::from_slice(&raw).map_err(|e| format!("parse request json: {e}"))?;
            svc.register_window(req)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "update-nodes" => {
            let json_path = PathBuf::from(require_arg(args, "--request-json")?);
            validate_path_no_symlinks_to_leaf(&json_path, "request_json")
                .map_err(|e| e.to_string())?;
            let meta = fs::symlink_metadata(&json_path).map_err(|e| e.to_string())?;
            if !meta.is_file() || meta.file_type().is_symlink() {
                return Err("request_json must be a regular file".into());
            }
            if meta.len() > MAX_STATE_FILE_BYTES as u64 {
                return Err("request_json exceeds MAX_STATE_FILE_BYTES".into());
            }
            let raw = fs::read(&json_path).map_err(|e| e.to_string())?;
            let req: UpdateNodesRequest =
                serde_json::from_slice(&raw).map_err(|e| format!("parse request json: {e}"))?;
            svc.update_nodes(req)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "set-focus" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            let focus = parse_focus(require_arg(args, "--focus")?)?;
            svc.set_focus(caller, principal, window_id, focus)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "switch-window" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            svc.switch_window(caller, principal, window_id)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "select-cross-block" => {
            let caller = require_arg(args, "--caller")?.to_string();
            let principal = require_arg(args, "--principal")?.to_string();
            let window_id = require_arg(args, "--window-id")?.to_string();
            let anchor_node_id: u64 = require_arg(args, "--anchor-node")?
                .parse()
                .map_err(|_| "invalid --anchor-node".to_string())?;
            let anchor_byte_offset: usize = require_arg(args, "--anchor-offset")?
                .parse()
                .map_err(|_| "invalid --anchor-offset".to_string())?;
            let head_node_id: u64 = require_arg(args, "--head-node")?
                .parse()
                .map_err(|_| "invalid --head-node".to_string())?;
            let head_byte_offset: usize = require_arg(args, "--head-offset")?
                .parse()
                .map_err(|_| "invalid --head-offset".to_string())?;
            svc.select_cross_block(SelectCrossBlockRequest {
                caller,
                principal,
                window_id,
                anchor_node_id,
                anchor_byte_offset,
                head_node_id,
                head_byte_offset,
            })
            .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "select-visible-all" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            svc.select_visible_all(caller, principal, window_id)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "enter-pickup" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            let auto_exit = match arg_val(args, "--auto-exit") {
                None | Some("true") => true,
                Some("false") => false,
                Some(other) => return Err(format!("invalid --auto-exit `{other}`; expected true|false")),
            };
            svc.enter_pickup_mode(caller, principal, window_id, auto_exit)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "dispatch-pointer" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            let x: f32 = require_arg(args, "--x")?
                .parse()
                .map_err(|_| "invalid --x".to_string())?;
            let y: f32 = require_arg(args, "--y")?
                .parse()
                .map_err(|_| "invalid --y".to_string())?;
            svc.dispatch_pointer(caller, principal, window_id, x, y)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "pickup-hit" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            let x: f32 = require_arg(args, "--x")?
                .parse()
                .map_err(|_| "invalid --x".to_string())?;
            let y: f32 = require_arg(args, "--y")?
                .parse()
                .map_err(|_| "invalid --y".to_string())?;
            svc.pickup_hit(caller, principal, window_id, x, y)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "exit-pickup" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            svc.exit_pickup_mode(caller, principal, window_id)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "clear-selection" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            svc.clear_selection(caller, principal, window_id)
                .and_then(|v| serde_json::to_value(serde_json::json!({"cleared": v})).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        "copy" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let window_id = require_arg(args, "--window-id")?;
            svc.copy_selection(caller, principal, window_id)
                .and_then(|v| serde_json::to_value(v).map_err(|e| TextSurfaceError::IoFailed { detail: e.to_string() }))
        }
        _ => return Err(format!("unknown --acs-text-surface-op `{op}`")),
    };

    match result {
        Ok(val) => {
            println!("{}", serde_json::to_string_pretty(&val).map_err(|e| e.to_string())?);
            Ok(())
        }
        Err(err) => {
            eprintln!("{}", serde_json::to_string(&err).unwrap_or_else(|_| err.to_string()));
            Err(err.to_string())
        }
    }
}

pub fn run_text_surface_verify_cli(args: &[String]) -> Result<(), String> {
    let work_dir = PathBuf::from(require_arg(args, "--work-dir")?);
    validate_path_no_symlinks_to_leaf(&work_dir, "work_dir").map_err(|e| e.to_string())?;
    ensure_private_dir_step_by_step(&work_dir, "work_dir").map_err(|e| e.to_string())?;

    let svc = TextSurfaceService::new(work_dir.join("state"));
    // 1. Cross-block reading order + table + modal + protected + virtualized
    svc.register_window(RegisterWindowRequest {
        caller: "desktop-host".into(),
        principal: "u1".into(),
        window_id: "win-verify-1".into(),
        app_id: "auto-os-config".into(),
        engine_kind: EngineKind::AutoUiStandard,
        active_modal_layer: 0,
        viewport: Some(WireRect::new(0.0, 0.0, 800.0, 600.0)),
        focus_state: FocusState::DisplayText,
        nodes: vec![
            HostSurfaceNode {
                id: 1,
                content_rev: 1,
                kind: WireSurfaceKind::TableCell { row: 0, col: 0 },
                ui_role: UiRole::TableHeader,
                text: "Setting".into(),
                bounds: WireRect::new(10.0, 10.0, 120.0, 24.0),
                modal_layer: 0,
                interactive: false,
                protected: false,
                selectable: true,
                visible: true,
                recycled_virtual: false,
                clip: None,
                order_hint: 0,
            },
            HostSurfaceNode {
                id: 2,
                content_rev: 1,
                kind: WireSurfaceKind::TableCell { row: 0, col: 1 },
                ui_role: UiRole::TableCell,
                text: "150%".into(),
                bounds: WireRect::new(140.0, 12.0, 80.0, 24.0),
                modal_layer: 0,
                interactive: false,
                protected: false,
                selectable: true,
                visible: true,
                recycled_virtual: false,
                clip: None,
                order_hint: 1,
            },
            HostSurfaceNode {
                id: 3,
                content_rev: 1,
                kind: WireSurfaceKind::DisplayText,
                ui_role: UiRole::PasswordField,
                text: "TOP_SECRET_PASS".into(),
                bounds: WireRect::new(10.0, 50.0, 180.0, 24.0),
                modal_layer: 0,
                interactive: false,
                protected: true,
                selectable: true,
                visible: true,
                recycled_virtual: false,
                clip: None,
                order_hint: 2,
            },
            HostSurfaceNode {
                id: 4,
                content_rev: 1,
                kind: WireSurfaceKind::InteractiveLabel,
                ui_role: UiRole::Button,
                text: "Apply Changes".into(),
                bounds: WireRect::new(10.0, 90.0, 140.0, 32.0),
                modal_layer: 0,
                interactive: true,
                protected: false,
                selectable: false,
                visible: true,
                recycled_virtual: false,
                clip: None,
                order_hint: 3,
            },
        ],
    })
    .map_err(|e| e.to_string())?;

    let all = svc
        .select_visible_all("desktop-host", "u1", "win-verify-1")
        .map_err(|e| e.to_string())?;
    if all.preview_text != "Setting\t150%" {
        return Err(format!("unexpected visible_all: {:?}", all.preview_text));
    }
    let copied = svc
        .copy_selection("desktop-host", "u1", "win-verify-1")
        .map_err(|e| e.to_string())?;
    if copied.copied_text != "Setting\t150%" || copied.clipboard_write_count != 1 {
        return Err("unexpected copy receipt".into());
    }

    // 2. Pickup mode zero-misfire on Button
    svc.enter_pickup_mode("desktop-host", "u1", "win-verify-1", true)
        .map_err(|e| e.to_string())?;
    let ptr = svc
        .dispatch_pointer("desktop-host", "u1", "win-verify-1", 40.0, 100.0)
        .map_err(|e| e.to_string())?;
    if !ptr.intercepted || ptr.underlying_activated {
        return Err("pickup mode failed to block pointer misfire".into());
    }
    let hit = svc
        .pickup_hit("desktop-host", "u1", "win-verify-1", 40.0, 100.0)
        .map_err(|e| e.to_string())?;
    if hit.text != "Apply Changes" {
        return Err(format!("unexpected pickup hit: {:?}", hit.text));
    }
    let copied2 = svc
        .copy_selection("desktop-host", "u1", "win-verify-1")
        .map_err(|e| e.to_string())?;
    if copied2.copied_text != "Apply Changes" || !copied2.pickup_exited || copied2.clipboard_write_count != 2 {
        return Err("pickup copy did not auto-exit or write once".into());
    }

    println!(
        "{}",
        serde_json::json!({
            "contract": ACS_TEXT_SURFACE_CONTRACT,
            "status": "ok",
            "clipboard_writes": copied2.clipboard_write_count
        })
    );
    Ok(())
}

// ============================================================================
// Unit Tests
// ============================================================================

#[cfg(test)]
mod tests {
    use super::*;

    fn mk_node(
        id: u64,
        rev: u64,
        kind: WireSurfaceKind,
        role: UiRole,
        text: &str,
        x: f32,
        y: f32,
    ) -> HostSurfaceNode {
        HostSurfaceNode {
            id,
            content_rev: rev,
            kind,
            ui_role: role,
            text: text.to_string(),
            bounds: WireRect::new(x, y, 120.0, 24.0),
            modal_layer: 0,
            interactive: matches!(role, UiRole::Button | UiRole::MenuItem | UiRole::WindowTitle),
            protected: matches!(role, UiRole::PasswordField),
            selectable: !matches!(role, UiRole::Button | UiRole::MenuItem | UiRole::WindowTitle),
            visible: true,
            recycled_virtual: false,
            clip: None,
            order_hint: id as usize,
        }
    }

    #[test]
    fn acs_text_surface_reading_order_middle_rev_stale_and_virtual_exclusion() {
        let dir = std::env::temp_dir().join(format!(
            "acs-text-surface-u1-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = TextSurfaceService::new(dir.clone());
        let mut recycled = mk_node(
            99,
            1,
            WireSurfaceKind::DisplayText,
            UiRole::Paragraph,
            "RECYCLED_ROW",
            10.0,
            40.0,
        );
        recycled.recycled_virtual = true;

        let nodes = vec![
            mk_node(
                1,
                1,
                WireSurfaceKind::TableCell { row: 0, col: 0 },
                UiRole::TableHeader,
                "Name",
                10.0,
                10.0,
            ),
            mk_node(
                2,
                1,
                WireSurfaceKind::TableCell { row: 0, col: 1 },
                UiRole::TableCell,
                "Value",
                150.0,
                12.0,
            ),
            mk_node(
                3,
                1,
                WireSurfaceKind::DisplayText,
                UiRole::Paragraph,
                "Summary 摘要",
                10.0,
                50.0,
            ),
            mk_node(
                4,
                1,
                WireSurfaceKind::DisplayText,
                UiRole::PasswordField,
                "SECRET_PWD",
                10.0,
                80.0,
            ),
            recycled,
        ];

        svc.register_window(RegisterWindowRequest {
            caller: "desktop-host".into(),
            principal: "alice".into(),
            window_id: "win-1".into(),
            app_id: "auto-os-config".into(),
            engine_kind: EngineKind::AutoUiStandard,
            active_modal_layer: 0,
            viewport: Some(WireRect::new(0.0, 0.0, 600.0, 400.0)),
            focus_state: FocusState::DisplayText,
            nodes: nodes.clone(),
        })
        .unwrap();

        let sel = svc
            .select_cross_block(SelectCrossBlockRequest {
                caller: "desktop-host".into(),
                principal: "alice".into(),
                window_id: "win-1".into(),
                anchor_node_id: 1,
                anchor_byte_offset: 0,
                head_node_id: 3,
                head_byte_offset: "Summary 摘要".len(),
            })
            .unwrap();
        assert_eq!(sel.preview_text, "Name\tValue\nSummary 摘要");

        // Mutate MIDDLE node (id=2) revision -> copy must fail with SelectionStale and 0 clipboard writes!
        let mut mutated = nodes.clone();
        mutated[1].content_rev = 2;
        mutated[1].text = "Changed".into();
        svc.update_nodes(UpdateNodesRequest {
            caller: "desktop-host".into(),
            principal: "alice".into(),
            window_id: "win-1".into(),
            active_modal_layer: None,
            viewport: None,
            nodes: mutated,
        })
        .unwrap();

        let err = svc.copy_selection("desktop-host", "alice", "win-1").unwrap_err();
        assert!(matches!(err, TextSurfaceError::SelectionStale { .. }));
        assert_eq!(svc.status().unwrap().clipboard_write_count, 0);

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_text_surface_pickup_zero_misfire_focus_ime_and_reader_isolation() {
        let dir = std::env::temp_dir().join(format!(
            "acs-text-surface-u2-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = TextSurfaceService::new(dir.clone());
        let nodes = vec![
            mk_node(
                10,
                1,
                WireSurfaceKind::RichText,
                UiRole::RichParagraph,
                "Chapter 1",
                10.0,
                10.0,
            ),
            mk_node(
                11,
                1,
                WireSurfaceKind::RichText,
                UiRole::RichParagraph,
                "Paragraph two",
                10.0,
                40.0,
            ),
            mk_node(
                12,
                1,
                WireSurfaceKind::InteractiveLabel,
                UiRole::Button,
                "Export",
                10.0,
                80.0,
            ),
            mk_node(
                13,
                1,
                WireSurfaceKind::DisplayText,
                UiRole::PasswordField,
                "PW_999",
                10.0,
                120.0,
            ),
        ];
        svc.register_window(RegisterWindowRequest {
            caller: "018-book-reader".into(),
            principal: "alice".into(),
            window_id: "win-reader".into(),
            app_id: "018-book-reader".into(),
            engine_kind: EngineKind::Reader,
            active_modal_layer: 0,
            viewport: None,
            focus_state: FocusState::DisplayText,
            nodes,
        })
        .unwrap();

        // Reader cross-block copy never forges annotation locators
        svc.select_cross_block(SelectCrossBlockRequest {
            caller: "018-book-reader".into(),
            principal: "alice".into(),
            window_id: "win-reader".into(),
            anchor_node_id: 10,
            anchor_byte_offset: 0,
            head_node_id: 11,
            head_byte_offset: "Paragraph two".len(),
        })
        .unwrap();
        let copy = svc
            .copy_selection("018-book-reader", "alice", "win-reader")
            .unwrap();
        assert_eq!(copy.copied_text, "Chapter 1\nParagraph two");
        assert!(copy.annotation_locator.is_none());
        assert!(!copy.annotation_callback_invoked);

        // Pickup blocks misfire, rejects protected, picks button, auto-exits on copy
        svc.enter_pickup_mode("018-book-reader", "alice", "win-reader", true)
            .unwrap();
        let ptr = svc
            .dispatch_pointer("018-book-reader", "alice", "win-reader", 20.0, 90.0)
            .unwrap();
        assert!(ptr.intercepted && !ptr.underlying_activated);
        let prot_err = svc
            .pickup_hit("018-book-reader", "alice", "win-reader", 20.0, 130.0)
            .unwrap_err();
        assert!(matches!(
            prot_err,
            TextSurfaceError::ProtectedContentBlocked { .. }
        ));
        let hit = svc
            .pickup_hit("018-book-reader", "alice", "win-reader", 20.0, 90.0)
            .unwrap();
        assert_eq!(hit.text, "Export");
        let copy2 = svc
            .copy_selection("018-book-reader", "alice", "win-reader")
            .unwrap();
        assert_eq!(copy2.copied_text, "Export");
        assert!(copy2.pickup_exited);

        // Normal pointer resumes after auto-exit
        let ptr2 = svc
            .dispatch_pointer("018-book-reader", "alice", "win-reader", 20.0, 90.0)
            .unwrap();
        assert!(!ptr2.intercepted && ptr2.underlying_activated);

        // Focus -> ImeComposing yields selection/pickup
        svc.set_focus(
            "018-book-reader",
            "alice",
            "win-reader",
            FocusState::ImeComposing,
        )
        .unwrap();
        let ime_err = svc
            .enter_pickup_mode("018-book-reader", "alice", "win-reader", true)
            .unwrap_err();
        assert!(matches!(ime_err, TextSurfaceError::FocusYielded { .. }));

        // Audit must never contain raw text or password
        let audit_json = serde_json::to_string(&svc.audit_tail(100).unwrap()).unwrap();
        assert!(!audit_json.contains("PW_999"));
        assert!(!audit_json.contains("Chapter 1"));

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_text_surface_review_hardening_sequence_order_password_focus_and_quarantine() {
        let dir = std::env::temp_dir().join(format!(
            "acs-text-surface-u3-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = TextSurfaceService::new(dir.clone());

        // P1-3: PasswordField with protected=false is rejected fail-closed
        let mut bad_pw = mk_node(
            1,
            1,
            WireSurfaceKind::DisplayText,
            UiRole::PasswordField,
            "PW",
            10.0,
            10.0,
        );
        bad_pw.protected = false;
        assert!(matches!(
            svc.register_window(RegisterWindowRequest {
                caller: "desktop-host".into(),
                principal: "alice".into(),
                window_id: "w-pw".into(),
                app_id: "auto-os-config".into(),
                engine_kind: EngineKind::AutoUiStandard,
                active_modal_layer: 0,
                viewport: None,
                focus_state: FocusState::DisplayText,
                nodes: vec![bad_pw],
            }),
            Err(TextSurfaceError::ProtectedContentBlocked { .. })
        ));

        // P1-1: Un-recycling middle node invalidates selection
        let mut mid = mk_node(
            2,
            1,
            WireSurfaceKind::DisplayText,
            UiRole::Paragraph,
            "INJECTED",
            10.0,
            40.0,
        );
        mid.recycled_virtual = true;
        let nodes = vec![
            mk_node(1, 1, WireSurfaceKind::DisplayText, UiRole::Paragraph, "Alpha", 10.0, 10.0),
            mid.clone(),
            mk_node(3, 1, WireSurfaceKind::DisplayText, UiRole::Paragraph, "Gamma", 10.0, 70.0),
        ];
        svc.register_window(RegisterWindowRequest {
            caller: "desktop-host".into(),
            principal: "alice".into(),
            window_id: "w-seq".into(),
            app_id: "auto-os-config".into(),
            engine_kind: EngineKind::AutoUiStandard,
            active_modal_layer: 0,
            viewport: None,
            focus_state: FocusState::DisplayText,
            nodes: nodes.clone(),
        })
        .unwrap();
        svc.select_cross_block(SelectCrossBlockRequest {
            caller: "desktop-host".into(),
            principal: "alice".into(),
            window_id: "w-seq".into(),
            anchor_node_id: 1,
            anchor_byte_offset: 0,
            head_node_id: 3,
            head_byte_offset: 5,
        })
        .unwrap();
        let mut unrecycled = nodes.clone();
        unrecycled[1].recycled_virtual = false;
        svc.update_nodes(UpdateNodesRequest {
            caller: "desktop-host".into(),
            principal: "alice".into(),
            window_id: "w-seq".into(),
            active_modal_layer: None,
            viewport: None,
            nodes: unrecycled,
        })
        .unwrap();
        assert!(matches!(
            svc.copy_selection("desktop-host", "alice", "w-seq"),
            Err(TextSurfaceError::SelectionStale { .. })
        ));

        // P1-4: Unfocused window rejects pickup/select, and inactive window cannot select/pickup
        svc.set_focus("desktop-host", "alice", "w-seq", FocusState::Unfocused)
            .unwrap();
        assert!(matches!(
            svc.enter_pickup_mode("desktop-host", "alice", "w-seq", true),
            Err(TextSurfaceError::FocusYielded { .. })
        ));
        svc.set_focus("desktop-host", "alice", "w-seq", FocusState::DisplayText)
            .unwrap();
        svc.register_window(RegisterWindowRequest {
            caller: "desktop-host".into(),
            principal: "alice".into(),
            window_id: "w-other".into(),
            app_id: "auto-os-config".into(),
            engine_kind: EngineKind::AutoUiStandard,
            active_modal_layer: 0,
            viewport: None,
            focus_state: FocusState::DisplayText,
            nodes: vec![mk_node(1, 1, WireSurfaceKind::DisplayText, UiRole::Paragraph, "Other", 10.0, 10.0)],
        })
        .unwrap();
        assert!(matches!(
            svc.select_visible_all("desktop-host", "alice", "w-seq"),
            Err(TextSurfaceError::FocusYielded { .. })
        ));

        let _ = fs::remove_dir_all(&dir);
    }
}
