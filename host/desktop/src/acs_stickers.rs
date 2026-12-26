//! PLAN-135 (ACS-09): Stickers, Offline GIF Association, Standalone Text Emoji
//! & ACS-06 Shared Media Asset Handoff (`acs.stickers/1`).
//!
//! Design invariants (Design 09 & Roadmap ACS-09):
//! - Standalone offline text Emoji (`search_text_emoji` / `commit_text_emoji`)
//!   is completely decoupled from the sticker media service and network; it
//!   commits complete composite Unicode sequences (ZWJ / skin-tone modifiers)
//!   atomically in a single text commit even when sticker service is disabled.
//! - Shared Sticker / GIF Media Library (`StickerService`) stores untouched
//!   original static (PNG/WebP) and animated (GIF87a/GIF89a, real frame-stream
//!   validated) assets deduplicated by SHA-256 under private `0o700`/`0o600`
//!   storage guarded by kernel `File::try_lock()` and ancestor-to-leaf symlink
//!   rejection.
//! - Online search is strictly disabled in v1 (`online_search_enabled == false`);
//!   all search and phrase association execute 100% locally offline, ranking
//!   personal favorites and recents first.
//! - Offline phrase association (`associate_phrase`) requires explicit chat
//!   opt-in, uses already-committed phrases only, enforces `>= 500ms` pause
//!   debounce, binds each CSPRNG `association_id` to `(session_id, draft_revision)`,
//!   and invalidates stale results immediately on draft update, session switch,
//!   or `Esc` cancel (`association_stale`).
//! - Shared original assets are handed off to BOTH `auto-input` and `017-chat`
//!   by reusing `ACS-06` (`acs_fileshare::FileShareService`) least-privilege
//!   object grants (`parent_dir_granted == false`), draft-first Chat insertion
//!   (`PendingUserConfirmation` — never auto-sends, editable body, undoable,
//!   recipient verifies exact original animated GIF frames after user confirm),
//!   and explicit raw `.gif` export for unsupported targets.

use crate::acs_fileshare::{
    DraftState, FileShareError, FileShareService, GrantView, PickMode, PickResult,
    PickerDialogOutcome, SaveDialogOutcome, SaveResult, ShareCommitReceipt, ShareDraftView,
};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;
use std::fs::{File, OpenOptions, TryLockError};
use std::io::{ErrorKind, Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

pub const ACS_STICKERS_CONTRACT: &str = "acs.stickers/1";
pub const EMOJI_DATA_VERSION: &str = "unicode-15.1-local";
pub const PHRASE_DEBOUNCE_MS: u64 = 500;
const MAX_ASSET_BYTES: usize = 4 * 1024 * 1024; // 4 MiB per sticker/GIF asset
const MAX_STATE_FILE_BYTES: u64 = 2 * 1024 * 1024;
const MAX_ASSETS: usize = 512;
const MAX_TAGS_PER_ASSET: usize = 16;
const MAX_TAG_BYTES: usize = 32;
const MAX_TITLE_BYTES: usize = 96;
const MAX_ASSOCIATIONS: usize = 128;
const MAX_SESSION_REVISIONS: usize = 256;
const MAX_AUDIT_ENTRIES: usize = 512;
const MAX_ID_LEN: usize = 64;
const DEFAULT_LOCK_TIMEOUT: Duration = Duration::from_secs(5);
static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

// ---------------------------------------------------------------------------
// 1. Standalone Offline Text Emoji Engine (Decoupled from Sticker Service!)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct TextEmojiEntry {
    pub id: String,
    pub sequence: String,
    pub name: String,
    pub keywords: Vec<String>,
    pub is_composite: bool,
    pub codepoint_count: usize,
    pub category: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct TextEmojiCommit {
    pub data_version: String,
    pub id: String,
    pub committed_text: String,
    pub is_composite: bool,
    pub codepoint_count: usize,
    pub single_commit_unit: bool,
    pub offline: bool,
}

fn builtin_text_emoji_catalog() -> Vec<TextEmojiEntry> {
    let raw: &[(&str, &str, &str, &[&str], &str)] = &[
        ("grin", "😀", "Grinning Face", &["笑", "开心", "smile", "grin", "happy"], "emoji"),
        ("joy", "😂", "Face with Tears of Joy", &["笑哭", "哈哈", "laugh", "joy", "lol"], "emoji"),
        ("goodnight_moon", "🌙", "Crescent Moon", &["晚安", "月亮", "sleep", "goodnight", "night"], "emoji"),
        ("sleeping", "😴", "Sleeping Face", &["晚安", "睡觉", "困", "sleep", "goodnight"], "emoji"),
        ("thanks_hands", "🙏", "Folded Hands", &["谢谢", "感谢", "拜托", "thanks", "please"], "emoji"),
        ("thumbs_up_medium", "👍🏽", "Thumbs Up: Medium Skin Tone", &["赞", "好的", "ok", "thumbsup", "skin"], "emoji"),
        ("family_zwj", "👨‍👩‍👧‍👦", "Family: Man, Woman, Girl, Boy", &["家庭", "一家人", "family", "zwj", "组合"], "emoji"),
        ("heart_on_fire", "❤️‍🔥", "Heart on Fire", &["爱心", "燃", "love", "heart", "fire"], "emoji"),
        ("cat_face", "🐱", "Cat Face", &["猫", "猫咪", "cat", "meow"], "emoji"),
        ("kaomoji_wave", "(・∀・)ノ", "Wave Kaomoji", &["打招呼", "你好", "hi", "wave", "颜文字"], "kaomoji"),
        ("kaomoji_thanks", "(人´∀`)♪", "Thanks Kaomoji", &["谢谢", "感谢", "thanks", "颜文字"], "kaomoji"),
    ];
    raw.iter()
        .map(|(id, seq, name, kws, cat)| {
            let cp = seq.chars().count();
            let is_comp = *cat == "emoji" && cp > 1;
            TextEmojiEntry {
                id: (*id).to_string(),
                sequence: (*seq).to_string(),
                name: (*name).to_string(),
                keywords: kws.iter().map(|s| (*s).to_string()).collect(),
                is_composite: is_comp,
                codepoint_count: cp,
                category: (*cat).to_string(),
            }
        })
        .collect()
}

/// Offline local text Emoji & Kaomoji search — works completely without the
/// Sticker Media Service or network access, ranking user favorites first.
pub fn search_text_emoji(
    query: &str,
    favorite_ids: &BTreeSet<String>,
    limit: usize,
) -> Vec<TextEmojiEntry> {
    let q = query.trim().to_lowercase();
    let max_items = limit.clamp(1, 64);
    let mut matched: Vec<TextEmojiEntry> = builtin_text_emoji_catalog()
        .into_iter()
        .filter(|e| {
            q.is_empty()
                || e.id.to_lowercase().contains(&q)
                || e.name.to_lowercase().contains(&q)
                || e.keywords.iter().any(|k| k.to_lowercase().contains(&q))
        })
        .collect();
    matched.sort_by(|a, b| {
        let fa = favorite_ids.contains(&a.id);
        let fb = favorite_ids.contains(&b.id);
        fb.cmp(&fa).then_with(|| a.id.cmp(&b.id))
    });
    matched.truncate(max_items);
    matched
}

/// Commits an offline Unicode Emoji or Kaomoji entry as a SINGLE atomic text
/// sequence (preserving ZWJ / skin-tone composite emoji intact).
pub fn commit_text_emoji(emoji_id: &str) -> Result<TextEmojiCommit, StickerError> {
    let id = validate_id(emoji_id, "emoji_id")?;
    let entry = builtin_text_emoji_catalog()
        .into_iter()
        .find(|e| e.id == id)
        .ok_or_else(|| StickerError::AssetNotFound { id })?;
    Ok(TextEmojiCommit {
        data_version: EMOJI_DATA_VERSION.to_string(),
        id: entry.id,
        committed_text: entry.sequence,
        is_composite: entry.is_composite,
        codepoint_count: entry.codepoint_count,
        single_commit_unit: true,
        offline: true,
    })
}

// ---------------------------------------------------------------------------
// 2. Sticker Media Format Validation (Real GIF87a/GIF89a, PNG, WebP)
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MediaFormat {
    Gif,
    Png,
    Webp,
}

impl MediaFormat {
    pub fn extension(self) -> &'static str {
        match self {
            MediaFormat::Gif => "gif",
            MediaFormat::Png => "png",
            MediaFormat::Webp => "webp",
        }
    }

    pub fn mime_type(self) -> &'static str {
        match self {
            MediaFormat::Gif => "image/gif",
            MediaFormat::Png => "image/png",
            MediaFormat::Webp => "image/webp",
        }
    }

    pub fn from_str_strict(raw: &str) -> Result<Self, StickerError> {
        match raw {
            "gif" => Ok(MediaFormat::Gif),
            "png" => Ok(MediaFormat::Png),
            "webp" => Ok(MediaFormat::Webp),
            _ => Err(StickerError::InvalidMedia {
                detail: format!("unsupported media format '{raw}' (expected gif|png|webp)"),
            }),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ParsedMediaInfo {
    pub format: MediaFormat,
    pub width: u16,
    pub height: u16,
    pub frame_count: u32,
    pub is_animated: bool,
    pub byte_len: u64,
    pub sha256: String,
}

fn skip_gif_subblocks(bytes: &[u8], mut pos: usize) -> Result<usize, StickerError> {
    loop {
        if pos >= bytes.len() {
            return Err(StickerError::InvalidMedia {
                detail: "truncated GIF sub-block".to_string(),
            });
        }
        let len = bytes[pos] as usize;
        pos += 1;
        if len == 0 {
            return Ok(pos);
        }
        pos = pos.checked_add(len).ok_or_else(|| StickerError::InvalidMedia {
            detail: "GIF sub-block overflow".to_string(),
        })?;
        if pos > bytes.len() {
            return Err(StickerError::InvalidMedia {
                detail: "truncated GIF sub-block payload".to_string(),
            });
        }
    }
}

/// Validates a real GIF87a/GIF89a byte stream and counts its image frames.
pub fn inspect_gif_bytes(bytes: &[u8]) -> Result<ParsedMediaInfo, StickerError> {
    if bytes.len() < 14 || (&bytes[0..6] != b"GIF87a" && &bytes[0..6] != b"GIF89a") {
        return Err(StickerError::InvalidMedia {
            detail: "invalid GIF87a/GIF89a header".to_string(),
        });
    }
    let width = u16::from_le_bytes([bytes[6], bytes[7]]);
    let height = u16::from_le_bytes([bytes[8], bytes[9]]);
    if width == 0 || height == 0 {
        return Err(StickerError::InvalidMedia {
            detail: "GIF dimensions must be non-zero".to_string(),
        });
    }
    let packed = bytes[10];
    let mut pos = 13usize;
    if (packed & 0x80) != 0 {
        let gct_entries = 1usize << ((packed & 0x07) + 1);
        let gct_bytes = gct_entries * 3;
        pos = pos.checked_add(gct_bytes).ok_or_else(|| StickerError::InvalidMedia {
            detail: "GIF global color table overflow".to_string(),
        })?;
        if pos > bytes.len() {
            return Err(StickerError::InvalidMedia {
                detail: "truncated GIF global color table".to_string(),
            });
        }
    }

    let mut frame_count = 0u32;
    let mut saw_trailer = false;
    while pos < bytes.len() {
        match bytes[pos] {
            0x3B => {
                saw_trailer = true;
                break;
            }
            0x21 => {
                // Extension introducer: 0x21 <label> <sub-blocks...>
                if pos + 2 > bytes.len() {
                    return Err(StickerError::InvalidMedia {
                        detail: "truncated GIF extension".to_string(),
                    });
                }
                pos = skip_gif_subblocks(bytes, pos + 2)?;
            }
            0x2C => {
                // Image Descriptor: 10 bytes + optional LCT + LZW min code size + sub-blocks
                if pos + 10 > bytes.len() {
                    return Err(StickerError::InvalidMedia {
                        detail: "truncated GIF image descriptor".to_string(),
                    });
                }
                let img_packed = bytes[pos + 9];
                pos += 10;
                if (img_packed & 0x80) != 0 {
                    let lct_entries = 1usize << ((img_packed & 0x07) + 1);
                    pos = pos
                        .checked_add(lct_entries * 3)
                        .ok_or_else(|| StickerError::InvalidMedia {
                            detail: "GIF local color table overflow".to_string(),
                        })?;
                    if pos > bytes.len() {
                        return Err(StickerError::InvalidMedia {
                            detail: "truncated GIF local color table".to_string(),
                        });
                    }
                }
                if pos >= bytes.len() {
                    return Err(StickerError::InvalidMedia {
                        detail: "missing GIF LZW minimum code size".to_string(),
                    });
                }
                pos += 1; // LZW min code size
                pos = skip_gif_subblocks(bytes, pos)?;
                frame_count = frame_count.saturating_add(1);
            }
            other => {
                return Err(StickerError::InvalidMedia {
                    detail: format!("unexpected GIF block marker 0x{other:02x}"),
                });
            }
        }
    }
    if !saw_trailer || frame_count == 0 {
        return Err(StickerError::InvalidMedia {
            detail: "GIF missing trailer or contains zero image frames".to_string(),
        });
    }
    Ok(ParsedMediaInfo {
        format: MediaFormat::Gif,
        width,
        height,
        frame_count,
        is_animated: frame_count >= 2,
        byte_len: bytes.len() as u64,
        sha256: sha256_hex(bytes),
    })
}

pub fn inspect_media_bytes(bytes: &[u8], expected: MediaFormat) -> Result<ParsedMediaInfo, StickerError> {
    if bytes.is_empty() || bytes.len() > MAX_ASSET_BYTES {
        return Err(StickerError::InvalidMedia {
            detail: format!("media byte length must be 1..={MAX_ASSET_BYTES}"),
        });
    }
    match expected {
        MediaFormat::Gif => inspect_gif_bytes(bytes),
        MediaFormat::Png => {
            const PNG_SIG: &[u8; 8] = b"\x89PNG\r\n\x1a\n";
            if bytes.len() < 24 || &bytes[0..8] != PNG_SIG || &bytes[12..16] != b"IHDR" {
                return Err(StickerError::InvalidMedia {
                    detail: "invalid PNG signature or IHDR".to_string(),
                });
            }
            let width = u32::from_be_bytes([bytes[16], bytes[17], bytes[18], bytes[19]]);
            let height = u32::from_be_bytes([bytes[20], bytes[21], bytes[22], bytes[23]]);
            if width == 0 || height == 0 || width > u16::MAX as u32 || height > u16::MAX as u32 {
                return Err(StickerError::InvalidMedia {
                    detail: "invalid PNG dimensions".to_string(),
                });
            }
            Ok(ParsedMediaInfo {
                format: MediaFormat::Png,
                width: width as u16,
                height: height as u16,
                frame_count: 1,
                is_animated: false,
                byte_len: bytes.len() as u64,
                sha256: sha256_hex(bytes),
            })
        }
        MediaFormat::Webp => {
            if bytes.len() < 16 || &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WEBP" {
                return Err(StickerError::InvalidMedia {
                    detail: "invalid WebP RIFF/WEBP header".to_string(),
                });
            }
            Ok(ParsedMediaInfo {
                format: MediaFormat::Webp,
                width: 1,
                height: 1,
                frame_count: 1,
                is_animated: false,
                byte_len: bytes.len() as u64,
                sha256: sha256_hex(bytes),
            })
        }
    }
}

/// Generates a minimal, 100% spec-compliant 2-frame animated 1x1 `GIF89a`
/// byte sequence (with NETSCAPE2.0 loop extension & two timed frames) that
/// decodes and animates in standard GIF players.
pub fn sample_animated_gif_bytes(seed_byte: u8) -> Vec<u8> {
    vec![
        // Header: GIF89a
        b'G', b'I', b'F', b'8', b'9', b'a',
        // Logical Screen Descriptor: 1x1, GCT flag=1 (2 colors), bg=0, aspect=0
        0x01, 0x00, 0x01, 0x00, 0x80, 0x00, 0x00,
        // Global Color Table: 2 RGB entries
        seed_byte, 0x40, 0x80, 0xFF, 0xEE, 0xCC,
        // NETSCAPE2.0 Application Extension (infinite loop)
        0x21, 0xFF, 0x0B,
        b'N', b'E', b'T', b'S', b'C', b'A', b'P', b'E', b'2', b'.', b'0',
        0x03, 0x01, 0x00, 0x00, 0x00,
        // Frame 1: Graphic Control Extension (delay 100ms = 10 centisec)
        0x21, 0xF9, 0x04, 0x04, 0x0A, 0x00, 0x00, 0x00,
        // Frame 1: Image Descriptor (1x1) + LZW data
        0x2C, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
        0x02, 0x02, 0x44, 0x01, 0x00,
        // Frame 2: Graphic Control Extension (delay 100ms)
        0x21, 0xF9, 0x04, 0x04, 0x0A, 0x00, 0x00, 0x00,
        // Frame 2: Image Descriptor (1x1) + LZW data
        0x2C, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
        0x02, 0x02, 0x4C, 0x01, 0x00,
        // Trailer
        0x3B,
    ]
}

/// Generates a minimal valid 1x1 PNG header + IHDR + IEND for static sticker tests.
pub fn sample_static_png_bytes() -> Vec<u8> {
    vec![
        0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A,
        0x00, 0x00, 0x00, 0x0D, b'I', b'H', b'D', b'R',
        0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
        0x08, 0x02, 0x00, 0x00, 0x00, 0x90, 0x77, 0x53, 0xDE,
        0x00, 0x00, 0x00, 0x00, b'I', b'E', b'N', b'D',
        0xAE, 0x42, 0x60, 0x82,
    ]
}

// ---------------------------------------------------------------------------
// 3. Errors, Public Views & Internal Persisted State
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum StickerError {
    InvalidIdentifier { detail: String },
    InvalidRequest { detail: String },
    InvalidMedia { detail: String },
    PermissionDenied { caller: String },
    OnlineSearchDisabled,
    AssetNotFound { id: String },
    AssociationDisabled,
    PendingDebounce { min_ms: u64, elapsed_ms: u64 },
    AssociationStale { reason: String },
    ResourceLimitExceeded { resource: String, limit: usize },
    PathViolation { detail: String },
    CorruptStore { detail: String },
    LockTimeout,
    FileShare { inner_code: String, detail: String },
    IoError { detail: String },
}

impl StickerError {
    pub fn error_code(&self) -> &'static str {
        match self {
            StickerError::InvalidIdentifier { .. } => "invalid_identifier",
            StickerError::InvalidRequest { .. } => "invalid_request",
            StickerError::InvalidMedia { .. } => "invalid_media",
            StickerError::PermissionDenied { .. } => "permission_denied",
            StickerError::OnlineSearchDisabled => "online_search_disabled",
            StickerError::AssetNotFound { .. } => "asset_not_found",
            StickerError::AssociationDisabled => "association_disabled",
            StickerError::PendingDebounce { .. } => "pending_debounce",
            StickerError::AssociationStale { .. } => "association_stale",
            StickerError::ResourceLimitExceeded { .. } => "resource_limit_exceeded",
            StickerError::PathViolation { .. } => "path_violation",
            StickerError::CorruptStore { .. } => "corrupt_store",
            StickerError::LockTimeout => "lock_timeout",
            StickerError::FileShare { .. } => "fileshare_error",
            StickerError::IoError { .. } => "io_error",
        }
    }
}

impl fmt::Display for StickerError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.error_code())
    }
}

impl std::error::Error for StickerError {}

impl From<FileShareError> for StickerError {
    fn from(e: FileShareError) -> Self {
        StickerError::FileShare {
            inner_code: e.error_code().to_string(),
            detail: e.to_string(),
        }
    }
}

/// Caller-facing metadata view of a shared sticker asset (zero internal host paths!).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct StickerAssetView {
    pub asset_id: String,
    pub title: String,
    pub format: MediaFormat,
    pub mime_type: String,
    pub width: u16,
    pub height: u16,
    pub frame_count: u32,
    pub is_animated: bool,
    pub byte_len: u64,
    pub sha256: String,
    pub tags: Vec<String>,
    pub aliases: Vec<String>,
    pub favorite: bool,
    pub use_count: u64,
    pub last_used_at_ms: u64,
    pub imported_at_ms: u64,
}

#[derive(Clone, Serialize, Deserialize)]
struct StoredAsset {
    asset_id: String,
    title: String,
    format: MediaFormat,
    width: u16,
    height: u16,
    frame_count: u32,
    is_animated: bool,
    byte_len: u64,
    sha256: String,
    /// Relative path inside `state_dir`, e.g. `assets/<sha256>.gif`
    blob_rel_path: String,
    tags: Vec<String>,
    aliases: Vec<String>,
    favorite: bool,
    use_count: u64,
    last_used_at_ms: u64,
    imported_at_ms: u64,
}

impl fmt::Debug for StoredAsset {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("StoredAsset")
            .field("asset_id", &self.asset_id)
            .field("format", &self.format)
            .field("frame_count", &self.frame_count)
            .field("is_animated", &self.is_animated)
            .field("favorite", &self.favorite)
            .finish()
    }
}

impl From<&StoredAsset> for StickerAssetView {
    fn from(a: &StoredAsset) -> Self {
        Self {
            asset_id: a.asset_id.clone(),
            title: a.title.clone(),
            format: a.format,
            mime_type: a.format.mime_type().to_string(),
            width: a.width,
            height: a.height,
            frame_count: a.frame_count,
            is_animated: a.is_animated,
            byte_len: a.byte_len,
            sha256: a.sha256.clone(),
            tags: a.tags.clone(),
            aliases: a.aliases.clone(),
            favorite: a.favorite,
            use_count: a.use_count,
            last_used_at_ms: a.last_used_at_ms,
            imported_at_ms: a.imported_at_ms,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AssociationState {
    Active,
    Cancelled,
    Consumed,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct StoredAssociation {
    association_id: String,
    caller: String,
    session_id: String,
    draft_revision: u64,
    candidate_ids: Vec<String>,
    state: AssociationState,
    created_at_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct AssociationResult {
    pub association_id: String,
    pub session_id: String,
    pub draft_revision: u64,
    pub offline: bool,
    pub online_search_enabled: bool,
    pub candidates: Vec<StickerAssetView>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct StickerChatDraftOutcome {
    pub asset: StickerAssetView,
    pub grant: GrantView,
    pub draft: ShareDraftView,
    pub body_editable: bool,
    pub auto_sent: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct RecipientPlaybackVerification {
    pub draft_id: String,
    pub receipt: ShareCommitReceipt,
    pub byte_len: u64,
    pub sha256: String,
    pub format: MediaFormat,
    pub frame_count: u32,
    pub is_animated: bool,
    pub playable_animation: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "outcome", rename_all = "snake_case")]
pub enum StickerExportOutcome {
    Exported {
        asset_id: String,
        grant: GrantView,
        byte_len: u64,
        sha256: String,
        is_animated: bool,
    },
    Cancelled {
        reason: String,
    },
}

/// Strictly content-free audit entry: NEVER contains host paths, committed
/// phrases, captions, tags, or media bytes.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct StickerAuditEntry {
    pub seq: u64,
    pub ts_ms: u64,
    pub op: String,
    pub caller: String,
    pub outcome_code: String,
    pub ref_hash: Option<String>,
    pub count: usize,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
struct PersistedStickerState {
    next_asset_seq: u64,
    next_audit_seq: u64,
    online_search_enabled: bool,
    assets: BTreeMap<String, StoredAsset>,
    /// Live `(caller, session_id)` -> latest `draft_revision`
    session_revisions: BTreeMap<String, u64>,
    /// Active session per caller (for detecting session switches)
    active_sessions: BTreeMap<String, String>,
    associations: BTreeMap<String, StoredAssociation>,
    audit: Vec<StickerAuditEntry>,
}

// ---------------------------------------------------------------------------
// 4. Validation, Safe FS, Locking & CSPRNG Helpers
// ---------------------------------------------------------------------------

fn sha256_hex(bytes: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(bytes);
    let d = h.finalize();
    let mut out = String::with_capacity(64);
    for b in d {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

fn ref_hash_12(id: &str) -> String {
    format!("sha256:{}", &sha256_hex(id.as_bytes())[..12])
}

fn random_hex_128() -> String {
    let mut buf = [0u8; 16];
    let mut filled = false;
    #[cfg(unix)]
    if let Ok(mut f) = File::open("/dev/urandom") {
        if f.read_exact(&mut buf).is_ok() {
            filled = true;
        }
    }
    if !filled {
        use std::collections::hash_map::RandomState;
        use std::hash::{BuildHasher, Hasher};
        let mut h1 = RandomState::new().build_hasher();
        h1.write_u64(TMP_SEQ.fetch_add(1, Ordering::Relaxed));
        h1.write_u32(std::process::id());
        let a = h1.finish().to_le_bytes();
        let mut h2 = RandomState::new().build_hasher();
        h2.write_u64(
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos() as u64,
        );
        let b = h2.finish().to_le_bytes();
        buf[..8].copy_from_slice(&a);
        buf[8..].copy_from_slice(&b);
    }
    let mut out = String::with_capacity(32);
    for b in buf {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

fn validate_id(raw: &str, label: &str) -> Result<String, StickerError> {
    if raw.is_empty()
        || raw.len() > MAX_ID_LEN
        || raw == "."
        || raw == ".."
        || raw.contains("..")
        || !raw
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err(StickerError::InvalidIdentifier {
            detail: format!("{label} must be 1..={MAX_ID_LEN} ASCII [A-Za-z0-9._-] without '.'/'..'"),
        });
    }
    Ok(raw.to_string())
}

fn is_authorized_caller(caller: &str) -> bool {
    matches!(caller, "auto-input" | "017-chat" | "desktop-host")
}

fn validate_authorized_caller(raw: &str) -> Result<String, StickerError> {
    let caller = validate_id(raw, "caller")?;
    if !is_authorized_caller(&caller) {
        return Err(StickerError::PermissionDenied { caller });
    }
    Ok(caller)
}

fn normalize_tags(raw: &[String], label: &str) -> Result<Vec<String>, StickerError> {
    if raw.len() > MAX_TAGS_PER_ASSET {
        return Err(StickerError::ResourceLimitExceeded {
            resource: label.to_string(),
            limit: MAX_TAGS_PER_ASSET,
        });
    }
    let mut seen = BTreeSet::new();
    let mut out = Vec::new();
    for item in raw {
        let t = item.trim();
        if t.is_empty() || t.len() > MAX_TAG_BYTES || t.chars().any(|c| c.is_control()) {
            return Err(StickerError::InvalidRequest {
                detail: format!("invalid {label} item"),
            });
        }
        let norm = t.to_lowercase();
        if seen.insert(norm.clone()) {
            out.push(norm);
        }
    }
    Ok(out)
}

fn validate_dir_ancestors_no_symlinks(dir: &Path, label: &str) -> Result<PathBuf, StickerError> {
    if dir.as_os_str().is_empty() {
        return Err(StickerError::PathViolation {
            detail: format!("{label} must not be empty"),
        });
    }
    if dir.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(StickerError::PathViolation {
            detail: format!("{label} must not contain '..'"),
        });
    }
    let abs = if dir.is_absolute() {
        dir.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| StickerError::IoError {
                detail: format!("resolve current_dir: {e}"),
            })?
            .join(dir)
    };
    let mut cur = PathBuf::new();
    for comp in abs.components() {
        cur.push(comp);
        if matches!(comp, Component::RootDir | Component::Prefix(_)) {
            continue;
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                    return Err(StickerError::PathViolation {
                        detail: format!("{label} contains symlink or non-directory ancestor"),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => break,
            Err(e) => {
                return Err(StickerError::IoError {
                    detail: format!("stat {label}: {e}"),
                });
            }
        }
    }
    Ok(abs)
}

fn validate_path_under_root_no_symlinks(
    root: &Path,
    target: &Path,
    expect_dir_leaf: bool,
) -> Result<(), StickerError> {
    validate_dir_ancestors_no_symlinks(root, "state_dir")?;
    if target.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(StickerError::PathViolation {
            detail: "path must not contain '..'".to_string(),
        });
    }
    let rel = target.strip_prefix(root).map_err(|_| StickerError::PathViolation {
        detail: "path escapes state_dir".to_string(),
    })?;
    let comps: Vec<Component<'_>> = rel.components().collect();
    let mut cur = root.to_path_buf();
    for (idx, comp) in comps.iter().enumerate() {
        let is_last = idx + 1 == comps.len();
        match comp {
            Component::Normal(seg) => cur.push(seg),
            Component::CurDir => continue,
            _ => {
                return Err(StickerError::PathViolation {
                    detail: "invalid relative path component".to_string(),
                });
            }
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() {
                    return Err(StickerError::PathViolation {
                        detail: "symlink rejected inside state_dir".to_string(),
                    });
                }
                if (!is_last || expect_dir_leaf) && !meta.file_type().is_dir() {
                    return Err(StickerError::PathViolation {
                        detail: "expected directory inside state_dir".to_string(),
                    });
                }
                if is_last && !expect_dir_leaf && !meta.file_type().is_file() {
                    return Err(StickerError::PathViolation {
                        detail: "expected regular file inside state_dir".to_string(),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => break,
            Err(e) => {
                return Err(StickerError::IoError {
                    detail: format!("stat state path: {e}"),
                });
            }
        }
    }
    Ok(())
}

fn validate_input_file_no_symlinks(path: &Path, label: &str) -> Result<PathBuf, StickerError> {
    if path.as_os_str().is_empty() {
        return Err(StickerError::PathViolation {
            detail: format!("{label} must not be empty"),
        });
    }
    if path.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(StickerError::PathViolation {
            detail: format!("{label} must not contain '..'"),
        });
    }
    let abs = if path.is_absolute() {
        path.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| StickerError::IoError {
                detail: format!("resolve current_dir: {e}"),
            })?
            .join(path)
    };
    let comps: Vec<Component<'_>> = abs.components().collect();
    let mut cur = PathBuf::new();
    for (idx, comp) in comps.iter().enumerate() {
        let is_last = idx + 1 == comps.len();
        cur.push(comp);
        if matches!(comp, Component::RootDir | Component::Prefix(_)) {
            continue;
        }
        let meta = std::fs::symlink_metadata(&cur).map_err(|e| StickerError::PathViolation {
            detail: format!("stat {label}: {e}"),
        })?;
        if meta.file_type().is_symlink() {
            return Err(StickerError::PathViolation {
                detail: format!("{label} contains symlink component"),
            });
        }
        if !is_last {
            if !meta.file_type().is_dir() {
                return Err(StickerError::PathViolation {
                    detail: format!("{label} has non-directory ancestor"),
                });
            }
        } else if !meta.file_type().is_file() {
            return Err(StickerError::PathViolation {
                detail: format!("{label} must be a regular file"),
            });
        }
    }
    Ok(abs)
}

fn create_private_dir_all(root: &Path, dir: &Path) -> Result<(), StickerError> {
    validate_path_under_root_no_symlinks(root, dir, true)?;
    let mut targets = Vec::new();
    if dir == root {
        // Walk existing-to-new ancestors of root itself
        let mut cur = PathBuf::new();
        for comp in root.components() {
            cur.push(comp);
            if matches!(comp, Component::RootDir | Component::Prefix(_)) {
                continue;
            }
            if std::fs::symlink_metadata(&cur).is_err() {
                targets.push(cur.clone());
            }
        }
        if targets.is_empty() {
            targets.push(root.to_path_buf());
        }
    } else {
        let rel = dir.strip_prefix(root).map_err(|_| StickerError::PathViolation {
            detail: "dir escapes state_dir".to_string(),
        })?;
        let mut cur = root.to_path_buf();
        targets.push(cur.clone());
        for comp in rel.components() {
            match comp {
                Component::Normal(seg) => {
                    cur.push(seg);
                    targets.push(cur.clone());
                }
                Component::CurDir => continue,
                _ => {
                    return Err(StickerError::PathViolation {
                        detail: "invalid dir component".to_string(),
                    });
                }
            }
        }
    }

    for step in targets {
        #[cfg(unix)]
        {
            use std::os::unix::fs::{DirBuilderExt, PermissionsExt};
            let mut builder = std::fs::DirBuilder::new();
            builder.mode(0o700);
            match builder.create(&step) {
                Ok(()) => {}
                Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
                Err(e) => {
                    return Err(StickerError::IoError {
                        detail: format!("create_dir {}: {e}", step.display()),
                    });
                }
            }
            let meta = std::fs::symlink_metadata(&step).map_err(|e| StickerError::IoError {
                detail: format!("stat dir: {e}"),
            })?;
            if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                return Err(StickerError::PathViolation {
                    detail: "directory replaced by symlink or non-directory".to_string(),
                });
            }
            std::fs::set_permissions(&step, std::fs::Permissions::from_mode(0o700)).map_err(|e| {
                StickerError::IoError {
                    detail: format!("chmod 0700 dir: {e}"),
                }
            })?;
        }
        #[cfg(not(unix))]
        {
            match std::fs::create_dir(&step) {
                Ok(()) => {}
                Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
                Err(e) => {
                    return Err(StickerError::IoError {
                        detail: format!("create_dir: {e}"),
                    });
                }
            }
            let meta = std::fs::symlink_metadata(&step).map_err(|e| StickerError::IoError {
                detail: format!("stat dir: {e}"),
            })?;
            if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                return Err(StickerError::PathViolation {
                    detail: "directory replaced by symlink or non-directory".to_string(),
                });
            }
        }
    }
    Ok(())
}

fn atomic_write_private(path: &Path, bytes: &[u8]) -> Result<(), StickerError> {
    let parent = path.parent().ok_or_else(|| StickerError::PathViolation {
        detail: "write target missing parent".to_string(),
    })?;
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(
        ".tmp-stk-{}-{seq}-{}",
        std::process::id(),
        &random_hex_128()[..8]
    ));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(&tmp).map_err(|e| StickerError::IoError {
        detail: format!("open temp file: {e}"),
    })?;
    if let Err(e) = f.write_all(bytes).and_then(|()| f.sync_all()) {
        let _ = std::fs::remove_file(&tmp);
        return Err(StickerError::IoError {
            detail: format!("write temp file: {e}"),
        });
    }
    drop(f);
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(StickerError::IoError {
            detail: format!("rename temp file: {e}"),
        });
    }
    Ok(())
}

fn read_regular_bounded(path: &Path, max_bytes: u64) -> Result<Vec<u8>, StickerError> {
    let meta = std::fs::symlink_metadata(path).map_err(|e| StickerError::IoError {
        detail: format!("stat file: {e}"),
    })?;
    if meta.file_type().is_symlink() || !meta.file_type().is_file() {
        return Err(StickerError::PathViolation {
            detail: "target must be a regular non-symlink file".to_string(),
        });
    }
    let f = File::open(path).map_err(|e| StickerError::IoError {
        detail: format!("open file: {e}"),
    })?;
    let fmeta = f.metadata().map_err(|e| StickerError::IoError {
        detail: format!("fstat file: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if meta.dev() != fmeta.dev() || meta.ino() != fmeta.ino() {
            return Err(StickerError::PathViolation {
                detail: "file identity changed between stat and open (TOCTOU)".to_string(),
            });
        }
    }
    if fmeta.len() > max_bytes {
        return Err(StickerError::InvalidMedia {
            detail: format!("file exceeds max size {max_bytes}"),
        });
    }
    let mut buf = Vec::with_capacity(fmeta.len() as usize);
    let mut handle = f.take(max_bytes + 1);
    handle.read_to_end(&mut buf).map_err(|e| StickerError::IoError {
        detail: format!("read file: {e}"),
    })?;
    if buf.len() as u64 > max_bytes {
        return Err(StickerError::InvalidMedia {
            detail: format!("file grew past max size {max_bytes}"),
        });
    }
    Ok(buf)
}

struct StateLockGuard {
    _file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path, timeout: Duration) -> Result<Self, StickerError> {
        let lock_path = state_dir.join("stickers.lock");
        validate_path_under_root_no_symlinks(state_dir, &lock_path, false)?;
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        let file = opts.open(&lock_path).map_err(|e| StickerError::IoError {
            detail: format!("open lock file: {e}"),
        })?;
        let fmeta = file.metadata().map_err(|e| StickerError::IoError {
            detail: format!("fstat lock file: {e}"),
        })?;
        let lmeta = std::fs::symlink_metadata(&lock_path).map_err(|e| StickerError::IoError {
            detail: format!("lstat lock file: {e}"),
        })?;
        if lmeta.file_type().is_symlink() || !lmeta.file_type().is_file() || !fmeta.is_file() {
            return Err(StickerError::PathViolation {
                detail: "lock file must be a regular non-symlink file".to_string(),
            });
        }
        #[cfg(unix)]
        {
            use std::os::unix::fs::{MetadataExt, PermissionsExt};
            if lmeta.dev() != fmeta.dev() || lmeta.ino() != fmeta.ino() {
                return Err(StickerError::PathViolation {
                    detail: "lock file identity changed between open and stat (TOCTOU)".to_string(),
                });
            }
            file.set_permissions(std::fs::Permissions::from_mode(0o600))
                .map_err(|e| StickerError::IoError {
                    detail: format!("chmod 0600 lock file: {e}"),
                })?;
        }
        let deadline = Instant::now() + timeout;
        loop {
            match file.try_lock() {
                Ok(()) => return Ok(Self { _file: file }),
                Err(TryLockError::WouldBlock) => {
                    if Instant::now() >= deadline {
                        return Err(StickerError::LockTimeout);
                    }
                    std::thread::sleep(Duration::from_millis(5));
                }
                Err(TryLockError::Error(e)) => {
                    return Err(StickerError::IoError {
                        detail: format!("flock failed: {e}"),
                    });
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// 5. Shared Sticker / GIF Media Asset Service (`acs.stickers/1`)
// ---------------------------------------------------------------------------

pub struct StickerService {
    state_dir: PathBuf,
    fileshare: FileShareService,
}

impl StickerService {
    pub fn new(state_dir: PathBuf) -> Result<Self, StickerError> {
        let abs = validate_dir_ancestors_no_symlinks(&state_dir, "state_dir")?;
        create_private_dir_all(&abs, &abs)?;
        create_private_dir_all(&abs, &abs.join("assets"))?;
        let fs_dir = abs.join("fileshare");
        create_private_dir_all(&abs, &fs_dir)?;
        let fileshare = FileShareService::new(fs_dir)?;
        Ok(Self {
            state_dir: abs,
            fileshare,
        })
    }

    pub fn fileshare(&self) -> &FileShareService {
        &self.fileshare
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("stickers-state.json")
    }

    fn backup_corrupt_state(&self, path: &Path, bytes: &[u8], detail: String) -> StickerError {
        let bak = PathBuf::from(format!("{}.corrupt.bak", path.display()));
        if validate_path_under_root_no_symlinks(&self.state_dir, &bak, false).is_ok() {
            let _ = atomic_write_private(&bak, bytes);
        }
        StickerError::CorruptStore { detail }
    }

    fn validate_loaded_state(&self, state: &PersistedStickerState) -> Result<(), String> {
        if state.online_search_enabled {
            return Err("online_search_enabled must be false in v1".to_string());
        }
        for (k, a) in &state.assets {
            if k != &a.asset_id || validate_id(k, "asset_id").is_err() {
                return Err("asset_id invariant failed".to_string());
            }
            if !a.blob_rel_path.starts_with("assets/")
                || Path::new(&a.blob_rel_path)
                    .components()
                    .any(|c| matches!(c, Component::ParentDir))
            {
                return Err("invalid blob_rel_path".to_string());
            }
        }
        Ok(())
    }

    fn load_state_locked(&self) -> Result<PersistedStickerState, StickerError> {
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        match std::fs::symlink_metadata(&p) {
            Ok(_) => {}
            Err(e) if e.kind() == ErrorKind::NotFound => {
                return Ok(PersistedStickerState::default());
            }
            Err(e) => {
                return Err(StickerError::IoError {
                    detail: format!("stat stickers state: {e}"),
                });
            }
        }
        let bytes = read_regular_bounded(&p, MAX_STATE_FILE_BYTES)?;
        let state: PersistedStickerState = match serde_json::from_slice(&bytes) {
            Ok(s) => s,
            Err(e) => {
                return Err(self.backup_corrupt_state(
                    &p,
                    &bytes,
                    format!("invalid stickers JSON (backed up to .corrupt.bak): {e}"),
                ));
            }
        };
        if let Err(detail) = self.validate_loaded_state(&state) {
            return Err(self.backup_corrupt_state(
                &p,
                &bytes,
                format!("stickers invariant failed (backed up to .corrupt.bak): {detail}"),
            ));
        }
        Ok(state)
    }

    fn prune_state_locked(state: &mut PersistedStickerState) {
        if state.associations.len() > MAX_ASSOCIATIONS {
            let mut order: Vec<(u64, String)> = state
                .associations
                .iter()
                .map(|(id, a)| (a.created_at_ms, id.clone()))
                .collect();
            order.sort_by_key(|(ts, _)| *ts);
            let excess = state.associations.len().saturating_sub(MAX_ASSOCIATIONS);
            for (_, id) in order.into_iter().take(excess) {
                state.associations.remove(&id);
            }
        }
        if state.session_revisions.len() > MAX_SESSION_REVISIONS {
            let protected: BTreeSet<String> = state
                .active_sessions
                .iter()
                .map(|(caller, sid)| format!("{caller}:{sid}"))
                .collect();
            let candidates: Vec<String> = state
                .session_revisions
                .keys()
                .filter(|k| !protected.contains(*k))
                .cloned()
                .collect();
            let excess = state.session_revisions.len().saturating_sub(MAX_SESSION_REVISIONS);
            for k in candidates.into_iter().take(excess) {
                state.session_revisions.remove(&k);
            }
        }
        if state.audit.len() > MAX_AUDIT_ENTRIES {
            let drain = state.audit.len() - MAX_AUDIT_ENTRIES;
            state.audit.drain(0..drain);
        }
    }

    fn save_state_locked(&self, state: &mut PersistedStickerState) -> Result<(), StickerError> {
        Self::prune_state_locked(state);
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        let bytes = serde_json::to_vec_pretty(state).map_err(|e| StickerError::IoError {
            detail: format!("serialize stickers state: {e}"),
        })?;
        if bytes.len() as u64 > MAX_STATE_FILE_BYTES {
            return Err(StickerError::ResourceLimitExceeded {
                resource: "state_file_bytes".to_string(),
                limit: MAX_STATE_FILE_BYTES as usize,
            });
        }
        atomic_write_private(&p, &bytes)
    }

    fn push_audit(
        state: &mut PersistedStickerState,
        ts_ms: u64,
        op: &str,
        caller: &str,
        outcome_code: &str,
        ref_id: Option<&str>,
        count: usize,
    ) {
        state.next_audit_seq += 1;
        state.audit.push(StickerAuditEntry {
            seq: state.next_audit_seq,
            ts_ms,
            op: op.to_string(),
            caller: caller.to_string(),
            outcome_code: outcome_code.to_string(),
            ref_hash: ref_id.map(ref_hash_12),
            count,
        });
    }

    // -----------------------------------------------------------------------
    // Import, Favorites, Recents & Offline Local Search
    // -----------------------------------------------------------------------

    #[allow(clippy::too_many_arguments)]
    pub fn import_asset(
        &self,
        caller: &str,
        media_bytes: &[u8],
        format: MediaFormat,
        title: &str,
        tags: &[String],
        aliases: &[String],
        favorite: bool,
        now_ms: u64,
    ) -> Result<StickerAssetView, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let title = title.trim();
        if title.is_empty() || title.len() > MAX_TITLE_BYTES || title.chars().any(|c| c.is_control()) {
            return Err(StickerError::InvalidRequest {
                detail: format!("title must be 1..={MAX_TITLE_BYTES} printable bytes"),
            });
        }
        let norm_tags = normalize_tags(tags, "tags")?;
        let norm_aliases = normalize_tags(aliases, "aliases")?;
        let parsed = inspect_media_bytes(media_bytes, format)?;

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        // Deduplicate by SHA-256 while merging tags/aliases/favorite cleanly
        if let Some(existing) = state.assets.values_mut().find(|a| a.sha256 == parsed.sha256) {
            let mut tset: BTreeSet<String> = existing.tags.iter().cloned().collect();
            tset.extend(norm_tags);
            let mut aset: BTreeSet<String> = existing.aliases.iter().cloned().collect();
            aset.extend(norm_aliases);
            if tset.len() > MAX_TAGS_PER_ASSET || aset.len() > MAX_TAGS_PER_ASSET {
                return Err(StickerError::ResourceLimitExceeded {
                    resource: "tags_or_aliases".to_string(),
                    limit: MAX_TAGS_PER_ASSET,
                });
            }
            existing.tags = tset.into_iter().collect();
            existing.aliases = aset.into_iter().collect();
            if favorite {
                existing.favorite = true;
            }
            let view = StickerAssetView::from(&*existing);
            let aid = view.asset_id.clone();
            Self::push_audit(&mut state, now_ms, "import_asset", &caller, "deduplicated", Some(&aid), 1);
            self.save_state_locked(&mut state)?;
            return Ok(view);
        }

        if state.assets.len() >= MAX_ASSETS {
            return Err(StickerError::ResourceLimitExceeded {
                resource: "assets".to_string(),
                limit: MAX_ASSETS,
            });
        }

        let blob_rel = format!("assets/{}.{}", parsed.sha256, format.extension());
        let blob_full = self.state_dir.join(&blob_rel);
        validate_path_under_root_no_symlinks(&self.state_dir, &blob_full, false)?;
        let created_blob = !blob_full.exists();
        if created_blob {
            atomic_write_private(&blob_full, media_bytes)?;
        }

        state.next_asset_seq += 1;
        let asset_id = format!("stk-{}-{}", state.next_asset_seq, &random_hex_128()[..12]);
        let record = StoredAsset {
            asset_id: asset_id.clone(),
            title: title.to_string(),
            format,
            width: parsed.width,
            height: parsed.height,
            frame_count: parsed.frame_count,
            is_animated: parsed.is_animated,
            byte_len: parsed.byte_len,
            sha256: parsed.sha256,
            blob_rel_path: blob_rel,
            tags: norm_tags,
            aliases: norm_aliases,
            favorite,
            use_count: 0,
            last_used_at_ms: 0,
            imported_at_ms: now_ms,
        };
        let view = StickerAssetView::from(&record);
        state.assets.insert(asset_id.clone(), record);
        Self::push_audit(&mut state, now_ms, "import_asset", &caller, "imported", Some(&asset_id), 1);
        if let Err(e) = self.save_state_locked(&mut state) {
            if created_blob {
                let _ = std::fs::remove_file(&blob_full);
            }
            return Err(e);
        }
        Ok(view)
    }

    pub fn set_favorite(
        &self,
        caller: &str,
        asset_id: &str,
        favorite: bool,
        now_ms: u64,
    ) -> Result<StickerAssetView, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let aid = validate_id(asset_id, "asset_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        let Some(asset) = state.assets.get_mut(&aid) else {
            return Err(StickerError::AssetNotFound { id: aid });
        };
        asset.favorite = favorite;
        let view = StickerAssetView::from(&*asset);
        Self::push_audit(&mut state, now_ms, "set_favorite", &caller, "ok", Some(&aid), 1);
        self.save_state_locked(&mut state)?;
        Ok(view)
    }

    pub fn record_usage(
        &self,
        caller: &str,
        asset_id: &str,
        now_ms: u64,
    ) -> Result<StickerAssetView, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let aid = validate_id(asset_id, "asset_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        let Some(asset) = state.assets.get_mut(&aid) else {
            return Err(StickerError::AssetNotFound { id: aid });
        };
        asset.use_count = asset.use_count.saturating_add(1);
        asset.last_used_at_ms = asset.last_used_at_ms.max(now_ms);
        let view = StickerAssetView::from(&*asset);
        Self::push_audit(&mut state, now_ms, "record_usage", &caller, "ok", Some(&aid), 1);
        self.save_state_locked(&mut state)?;
        Ok(view)
    }

    fn rank_matches(assets: &BTreeMap<String, StoredAsset>, query: &str, limit: usize) -> Vec<StickerAssetView> {
        let q = query.trim().to_lowercase();
        let mut matched: Vec<&StoredAsset> = assets
            .values()
            .filter(|a| {
                q.is_empty()
                    || a.title.to_lowercase().contains(&q)
                    || a.tags.iter().any(|t| t == &q || t.contains(&q))
                    || a.aliases.iter().any(|al| al == &q || al.contains(&q))
            })
            .collect();
        // Priority: 1. personal favorites, 2. recents (last_used_at_ms), 3. use_count, 4. animated GIF preference, 5. deterministic ID
        matched.sort_by(|a, b| {
            b.favorite
                .cmp(&a.favorite)
                .then_with(|| b.last_used_at_ms.cmp(&a.last_used_at_ms))
                .then_with(|| b.use_count.cmp(&a.use_count))
                .then_with(|| b.is_animated.cmp(&a.is_animated))
                .then_with(|| a.asset_id.cmp(&b.asset_id))
        });
        matched
            .into_iter()
            .take(limit.clamp(1, 64))
            .map(StickerAssetView::from)
            .collect()
    }

    /// 100% local offline sticker search (`allow_online == true` rejected in v1).
    pub fn search_stickers(
        &self,
        caller: &str,
        query: &str,
        allow_online: bool,
        limit: usize,
        now_ms: u64,
    ) -> Result<Vec<StickerAssetView>, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        if allow_online {
            return Err(StickerError::OnlineSearchDisabled);
        }
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        let results = Self::rank_matches(&state.assets, query, limit);
        Self::push_audit(&mut state, now_ms, "search_stickers", &caller, "ok_offline", None, results.len());
        self.save_state_locked(&mut state)?;
        Ok(results)
    }

    // -----------------------------------------------------------------------
    // Offline Phrase Association & Cancellation Fence (Design 09 §2)
    // -----------------------------------------------------------------------

    #[allow(clippy::too_many_arguments)]
    pub fn associate_phrase(
        &self,
        caller: &str,
        session_id: &str,
        draft_revision: u64,
        committed_phrase: &str,
        idle_elapsed_ms: u64,
        association_enabled: bool,
        allow_online: bool,
        now_ms: u64,
    ) -> Result<AssociationResult, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let sid = validate_id(session_id, "session_id")?;
        if !association_enabled {
            return Err(StickerError::AssociationDisabled);
        }
        if allow_online {
            return Err(StickerError::OnlineSearchDisabled);
        }
        let phrase = committed_phrase.trim();
        if phrase.is_empty() || phrase.len() > 64 || phrase.chars().any(|c| c.is_control()) {
            return Err(StickerError::InvalidRequest {
                detail: "committed_phrase must be 1..=64 printable bytes".to_string(),
            });
        }
        if idle_elapsed_ms < PHRASE_DEBOUNCE_MS {
            return Err(StickerError::PendingDebounce {
                min_ms: PHRASE_DEBOUNCE_MS,
                elapsed_ms: idle_elapsed_ms,
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        // Check session revision monotonicity (reject stale association requests for older draft revisions!)
        let rev_key = format!("{caller}:{sid}");
        if let Some(&live_rev) = state.session_revisions.get(&rev_key) {
            if draft_revision < live_rev {
                return Err(StickerError::AssociationStale {
                    reason: format!("draft_revision_stale(got={draft_revision}, live={live_rev})"),
                });
            }
        }
        state.session_revisions.insert(rev_key, draft_revision);
        state.active_sessions.insert(caller.clone(), sid.clone());

        // Cancel any previous active associations for this caller so only the newest stands
        for assoc in state.associations.values_mut() {
            if assoc.caller == caller && assoc.state == AssociationState::Active {
                assoc.state = AssociationState::Cancelled;
            }
        }

        let candidates = Self::rank_matches(&state.assets, phrase, 8);
        let assoc_id = format!("assoc-{}", random_hex_128());
        state.associations.insert(
            assoc_id.clone(),
            StoredAssociation {
                association_id: assoc_id.clone(),
                caller: caller.clone(),
                session_id: sid.clone(),
                draft_revision,
                candidate_ids: candidates.iter().map(|c| c.asset_id.clone()).collect(),
                state: AssociationState::Active,
                created_at_ms: now_ms,
            },
        );
        Self::push_audit(
            &mut state,
            now_ms,
            "associate_phrase",
            &caller,
            "ok_offline",
            Some(&assoc_id),
            candidates.len(),
        );
        self.save_state_locked(&mut state)?;
        Ok(AssociationResult {
            association_id: assoc_id,
            session_id: sid,
            draft_revision,
            offline: true,
            online_search_enabled: false,
            candidates,
        })
    }

    /// Cancels all active associations for `caller` when the user edits the
    /// draft (`draft_revision` bumped), switches chat session, or presses `Esc`.
    pub fn cancel_associations(
        &self,
        caller: &str,
        session_id: &str,
        new_draft_revision: u64,
        reason: &str,
        now_ms: u64,
    ) -> Result<usize, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let sid = validate_id(session_id, "session_id")?;
        if !matches!(reason, "draft_updated" | "session_switched" | "esc_pressed") {
            return Err(StickerError::InvalidRequest {
                detail: "reason must be draft_updated|session_switched|esc_pressed".to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        let rev_key = format!("{caller}:{sid}");
        let prev_rev = state.session_revisions.get(&rev_key).copied().unwrap_or(0);
        state
            .session_revisions
            .insert(rev_key, prev_rev.max(new_draft_revision));
        state.active_sessions.insert(caller.clone(), sid);

        let mut cancelled = 0usize;
        for assoc in state.associations.values_mut() {
            if assoc.caller == caller && assoc.state == AssociationState::Active {
                assoc.state = AssociationState::Cancelled;
                cancelled += 1;
            }
        }
        Self::push_audit(&mut state, now_ms, "cancel_associations", &caller, reason, None, cancelled);
        self.save_state_locked(&mut state)?;
        Ok(cancelled)
    }

    /// Validates that `association_id` is still active and matches the live
    /// `(session_id, draft_revision)` before inserting the selected candidate.
    pub fn validate_and_consume_association(
        &self,
        caller: &str,
        association_id: &str,
        session_id: &str,
        draft_revision: u64,
        asset_id: &str,
        now_ms: u64,
    ) -> Result<StickerAssetView, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let assoc_id = validate_id(association_id, "association_id")?;
        let sid = validate_id(session_id, "session_id")?;
        let aid = validate_id(asset_id, "asset_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        let Some(assoc) = state.associations.get(&assoc_id) else {
            return Err(StickerError::AssociationStale {
                reason: "association_not_found".to_string(),
            });
        };
        if assoc.caller != caller {
            return Err(StickerError::PermissionDenied { caller });
        }
        if assoc.state != AssociationState::Active {
            return Err(StickerError::AssociationStale {
                reason: format!("association_{:?}", assoc.state).to_ascii_lowercase(),
            });
        }
        if state.active_sessions.get(&caller).map(String::as_str) != Some(sid.as_str())
            || assoc.session_id != sid
        {
            return Err(StickerError::AssociationStale {
                reason: "session_switched".to_string(),
            });
        }
        let rev_key = format!("{caller}:{sid}");
        let live_rev = state.session_revisions.get(&rev_key).copied().unwrap_or(0);
        if assoc.draft_revision != draft_revision || draft_revision != live_rev {
            return Err(StickerError::AssociationStale {
                reason: "draft_revision_changed".to_string(),
            });
        }
        if !assoc.candidate_ids.iter().any(|c| c == &aid) {
            return Err(StickerError::AssetNotFound { id: aid });
        }

        if let Some(a) = state.associations.get_mut(&assoc_id) {
            a.state = AssociationState::Consumed;
        }
        let Some(asset) = state.assets.get_mut(&aid) else {
            return Err(StickerError::AssetNotFound { id: aid });
        };
        asset.use_count = asset.use_count.saturating_add(1);
        asset.last_used_at_ms = asset.last_used_at_ms.max(now_ms);
        let view = StickerAssetView::from(&*asset);
        Self::push_audit(&mut state, now_ms, "consume_association", &caller, "ok", Some(&aid), 1);
        self.save_state_locked(&mut state)?;
        Ok(view)
    }

    // -----------------------------------------------------------------------
    // 6. ACS-06 Shared Original Grants, Chat Draft Handoff & Explicit Raw Export
    // -----------------------------------------------------------------------

    /// Mints a least-privilege `ACS-06` `ReadOnly` `FileObjectGrant` pointing at
    /// the shared original sticker asset (`parent_dir_granted == false`).
    /// Both `auto-input` and `017-chat` call this against the exact same file!
    pub fn mint_acs06_asset_grant(
        &self,
        caller: &str,
        asset_id: &str,
        ttl_ms: Option<u64>,
        now_ms: u64,
    ) -> Result<(StickerAssetView, GrantView), StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let aid = validate_id(asset_id, "asset_id")?;

        let (view, blob_path, ext) = {
            let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
            let state = self.load_state_locked()?;
            let Some(asset) = state.assets.get(&aid) else {
                return Err(StickerError::AssetNotFound { id: aid });
            };
            let full = self.state_dir.join(&asset.blob_rel_path);
            validate_path_under_root_no_symlinks(&self.state_dir, &full, false)?;
            (StickerAssetView::from(asset), full, asset.format.extension().to_string())
        };

        let pick = self.fileshare.pick_files(
            &caller,
            PickMode::Single,
            &[ext],
            ttl_ms,
            now_ms,
            PickerDialogOutcome::Selected(vec![blob_path]),
        )?;
        let grant = match pick {
            PickResult::Granted { mut grants } if grants.len() == 1 => grants.remove(0),
            _ => {
                return Err(StickerError::InvalidRequest {
                    detail: "unexpected fileshare pick outcome".to_string(),
                });
            }
        };

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        Self::push_audit(&mut state, now_ms, "mint_acs06_grant", &caller, "granted", Some(&aid), 1);
        self.save_state_locked(&mut state)?;
        Ok((view, grant))
    }

    /// Inserts a sticker original asset into a `017-chat` draft by reusing
    /// `ACS-06` (`create_share_draft`). NEVER auto-sends (`DraftState::PendingUserConfirmation`),
    /// keeps body text editable, and supports undo via `undo_chat_draft`.
    #[allow(clippy::too_many_arguments)]
    pub fn insert_into_chat_draft(
        &self,
        source_app: &str,
        asset_id: &str,
        destination: &str,
        body_text: &str,
        ttl_ms: Option<u64>,
        now_ms: u64,
    ) -> Result<StickerChatDraftOutcome, StickerError> {
        let (asset, grant) = self.mint_acs06_asset_grant(source_app, asset_id, ttl_ms, now_ms)?;
        let draft = self.fileshare.create_share_draft(
            source_app,
            "017-chat",
            destination,
            body_text,
            std::slice::from_ref(&grant.grant_id),
            ttl_ms,
            now_ms,
        )?;
        assert_eq!(draft.state, DraftState::PendingUserConfirmation);
        let _ = self.record_usage(source_app, asset_id, now_ms);
        Ok(StickerChatDraftOutcome {
            asset,
            grant,
            draft,
            body_editable: true,
            auto_sent: false,
        })
    }

    /// Undoes/removes a pending sticker chat draft via `ACS-06` `cancel_share_draft`,
    /// cleaning staged attachment bytes immediately.
    pub fn undo_chat_draft(
        &self,
        caller: &str,
        draft_id: &str,
        now_ms: u64,
    ) -> Result<ShareDraftView, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let did = validate_id(draft_id, "draft_id")?;
        let view = self.fileshare.cancel_share_draft(&caller, &did, now_ms)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        Self::push_audit(&mut state, now_ms, "undo_chat_draft", &caller, "cancelled", Some(&did), 1);
        self.save_state_locked(&mut state)?;
        Ok(view)
    }

    /// Confirms a pending `017-chat` draft (`user_confirmed == true`) via `ACS-06`
    /// `confirm_share_draft`, then reads the recipient's durable committed copy
    /// and validates the exact original SHA-256 & animated GIF frame stream!
    pub fn confirm_chat_send_and_verify_recipient(
        &self,
        confirmer: &str,
        draft_id: &str,
        user_confirmed: bool,
        expected_format: MediaFormat,
        now_ms: u64,
    ) -> Result<RecipientPlaybackVerification, StickerError> {
        let confirmer = validate_authorized_caller(confirmer)?;
        let did = validate_id(draft_id, "draft_id")?;
        let receipt = self
            .fileshare
            .confirm_share_draft(&confirmer, &did, user_confirmed, now_ms)?;
        if receipt.target_app != "017-chat" {
            return Err(StickerError::InvalidRequest {
                detail: format!("expected target_app '017-chat', got '{}'", receipt.target_app),
            });
        }

        // Recipient reads durable committed copy under `fileshare/committed/017-chat/<draft_id>/att-1.bin`
        let committed_file = self
            .state_dir
            .join("fileshare")
            .join("committed")
            .join("017-chat")
            .join(&did)
            .join("att-1.bin");
        validate_path_under_root_no_symlinks(&self.state_dir, &committed_file, false)?;
        let bytes = read_regular_bounded(&committed_file, MAX_ASSET_BYTES as u64)?;
        let parsed = inspect_media_bytes(&bytes, expected_format)?;

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        Self::push_audit(
            &mut state,
            now_ms,
            "confirm_chat_send",
            &confirmer,
            "committed_playable",
            Some(&did),
            1,
        );
        self.save_state_locked(&mut state)?;

        Ok(RecipientPlaybackVerification {
            draft_id: did,
            receipt,
            byte_len: parsed.byte_len,
            sha256: parsed.sha256,
            format: parsed.format,
            frame_count: parsed.frame_count,
            is_animated: parsed.is_animated,
            playable_animation: parsed.format == MediaFormat::Gif && parsed.frame_count >= 2,
        })
    }

    /// Explicit raw GIF/image export when a target host does NOT support inline
    /// sticker attachments (Design 09 §3). Reuses `ACS-06` `save_file` +
    /// `write_granted_target`; cancellation mints 0 grants and writes 0 bytes.
    pub fn export_raw_sticker(
        &self,
        caller: &str,
        asset_id: &str,
        dialog: SaveDialogOutcome,
        now_ms: u64,
    ) -> Result<StickerExportOutcome, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let aid = validate_id(asset_id, "asset_id")?;

        let (asset_view, bytes) = {
            let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
            let state = self.load_state_locked()?;
            let Some(asset) = state.assets.get(&aid) else {
                return Err(StickerError::AssetNotFound { id: aid });
            };
            let full = self.state_dir.join(&asset.blob_rel_path);
            validate_path_under_root_no_symlinks(&self.state_dir, &full, false)?;
            let raw = read_regular_bounded(&full, MAX_ASSET_BYTES as u64)?;
            if sha256_hex(&raw) != asset.sha256 {
                return Err(StickerError::CorruptStore {
                    detail: "stored asset digest mismatch".to_string(),
                });
            }
            (StickerAssetView::from(asset), raw)
        };

        let save_res = self.fileshare.save_file(&caller, None, now_ms, dialog)?;
        match save_res {
            SaveResult::Cancelled { reason } => {
                let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
                let mut state = self.load_state_locked()?;
                Self::push_audit(&mut state, now_ms, "export_raw_sticker", &caller, "cancelled", Some(&aid), 0);
                self.save_state_locked(&mut state)?;
                Ok(StickerExportOutcome::Cancelled { reason })
            }
            SaveResult::Granted { grant } => {
                let written = self
                    .fileshare
                    .write_granted_target(&caller, &grant.grant_id, &bytes, now_ms)?;
                let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
                let mut state = self.load_state_locked()?;
                Self::push_audit(&mut state, now_ms, "export_raw_sticker", &caller, "exported", Some(&aid), 1);
                self.save_state_locked(&mut state)?;
                Ok(StickerExportOutcome::Exported {
                    asset_id: asset_view.asset_id,
                    grant: written,
                    byte_len: asset_view.byte_len,
                    sha256: asset_view.sha256,
                    is_animated: asset_view.is_animated,
                })
            }
        }
    }

    pub fn inspect_audit(&self, caller: &str) -> Result<Vec<StickerAuditEntry>, StickerError> {
        let caller = validate_authorized_caller(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_state_locked()?;
        if caller == "desktop-host" {
            Ok(state.audit)
        } else {
            Ok(state
                .audit
                .into_iter()
                .filter(|a| a.caller == caller)
                .collect())
        }
    }
}

// ---------------------------------------------------------------------------
// 7. Strict CLI Harnesses (`--acs-stickers-op` & `--acs-stickers-verify`)
// ---------------------------------------------------------------------------

fn parse_cli_flags(
    args: &[String],
    trigger_flag: &str,
    allowed_value_flags: &[&str],
) -> Result<BTreeMap<String, String>, String> {
    let mut parsed = BTreeMap::new();
    let start = if args.first().map(|s| s.starts_with("--")).unwrap_or(false) {
        0
    } else {
        1
    };
    let mut i = start;
    let mut saw_trigger = false;
    while i < args.len() {
        let flag = &args[i];
        if flag == trigger_flag {
            if saw_trigger {
                return Err(format!("duplicate flag '{flag}'"));
            }
            saw_trigger = true;
            i += 1;
            continue;
        }
        if !allowed_value_flags.contains(&flag.as_str()) {
            return Err(format!("unknown or unexpected argument '{flag}'"));
        }
        if i + 1 >= args.len() {
            return Err(format!("missing value for flag '{flag}'"));
        }
        let val = &args[i + 1];
        if val.starts_with("--") {
            return Err(format!("missing value for flag '{flag}' (got next flag '{val}')"));
        }
        if parsed.insert(flag.clone(), val.clone()).is_some() {
            return Err(format!("duplicate flag '{flag}'"));
        }
        i += 2;
    }
    Ok(parsed)
}

fn require_flag<'a>(flags: &'a BTreeMap<String, String>, key: &str) -> Result<&'a str, String> {
    flags
        .get(key)
        .map(String::as_str)
        .ok_or_else(|| format!("missing required flag '{key}'"))
}

fn parse_u64_flag(flags: &BTreeMap<String, String>, key: &str, default: u64) -> Result<u64, String> {
    match flags.get(key) {
        Some(v) => v.parse::<u64>().map_err(|_| format!("{key} must be u64")),
        None => Ok(default),
    }
}

fn parse_bool_flag(flags: &BTreeMap<String, String>, key: &str, default: bool) -> Result<bool, String> {
    match flags.get(key).map(String::as_str) {
        Some("true") | Some("1") => Ok(true),
        Some("false") | Some("0") => Ok(false),
        Some(other) => Err(format!("{key} must be true|false (got '{other}')")),
        None => Ok(default),
    }
}

fn parse_csv_list(raw: Option<&String>) -> Vec<String> {
    raw.map(|s| {
        s.split(',')
            .map(str::trim)
            .filter(|x| !x.is_empty())
            .map(str::to_string)
            .collect()
    })
    .unwrap_or_default()
}

pub fn run_stickers_op_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        "--acs-stickers-op",
        &[
            "--state-dir",
            "--op",
            "--caller",
            "--query",
            "--emoji-id",
            "--favorites",
            "--asset-id",
            "--format",
            "--media-file",
            "--title",
            "--tags",
            "--aliases",
            "--favorite",
            "--allow-online",
            "--session-id",
            "--draft-rev",
            "--phrase",
            "--idle-ms",
            "--assoc-enabled",
            "--assoc-id",
            "--reason",
            "--destination",
            "--body",
            "--draft-id",
            "--user-confirmed",
            "--export-path",
            "--cancel",
            "--now-ms",
        ],
    )?;

    let op = require_flag(&flags, "--op")?;
    let now_ms = parse_u64_flag(&flags, "--now-ms", 1_700_000_000_000)?;

    // Standalone offline text Emoji operations work WITHOUT any --state-dir or StickerService!
    if op == "emoji_search" {
        let q = flags.get("--query").map(String::as_str).unwrap_or("");
        let favs: BTreeSet<String> = parse_csv_list(flags.get("--favorites")).into_iter().collect();
        let results = search_text_emoji(q, &favs, 16);
        println!(
            "{}",
            serde_json::to_string_pretty(&serde_json::json!({
                "contract": ACS_STICKERS_CONTRACT,
                "data_version": EMOJI_DATA_VERSION,
                "offline": true,
                "sticker_service_required": false,
                "results": results,
            }))
            .unwrap()
        );
        return Ok(());
    }
    if op == "emoji_commit" {
        let eid = require_flag(&flags, "--emoji-id")?;
        let commit = commit_text_emoji(eid).map_err(|e| e.to_string())?;
        println!("{}", serde_json::to_string_pretty(&commit).unwrap());
        return Ok(());
    }

    let state_dir = PathBuf::from(require_flag(&flags, "--state-dir")?);
    let svc = StickerService::new(state_dir).map_err(|e| e.to_string())?;
    let caller = flags.get("--caller").map(String::as_str).unwrap_or("auto-input");

    let out: serde_json::Value = match op {
        "import" => {
            let fmt = MediaFormat::from_str_strict(require_flag(&flags, "--format")?)
                .map_err(|e| e.to_string())?;
            let media_path = validate_input_file_no_symlinks(
                Path::new(require_flag(&flags, "--media-file")?),
                "--media-file",
            )
            .map_err(|e| e.to_string())?;
            let bytes = read_regular_bounded(&media_path, MAX_ASSET_BYTES as u64)
                .map_err(|e| e.to_string())?;
            let title = require_flag(&flags, "--title")?;
            let tags = parse_csv_list(flags.get("--tags"));
            let aliases = parse_csv_list(flags.get("--aliases"));
            let favorite = parse_bool_flag(&flags, "--favorite", false)?;
            let view = svc
                .import_asset(caller, &bytes, fmt, title, &tags, &aliases, favorite, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(view).unwrap()
        }
        "search" => {
            let q = flags.get("--query").map(String::as_str).unwrap_or("");
            let allow_online = parse_bool_flag(&flags, "--allow-online", false)?;
            let items = svc
                .search_stickers(caller, q, allow_online, 16, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::json!({ "offline": true, "online_search_enabled": false, "results": items })
        }
        "favorite" => {
            let aid = require_flag(&flags, "--asset-id")?;
            let fav = parse_bool_flag(&flags, "--favorite", true)?;
            let view = svc
                .set_favorite(caller, aid, fav, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(view).unwrap()
        }
        "associate" => {
            let sid = require_flag(&flags, "--session-id")?;
            let rev = parse_u64_flag(&flags, "--draft-rev", 1)?;
            let phrase = require_flag(&flags, "--phrase")?;
            let idle = parse_u64_flag(&flags, "--idle-ms", 500)?;
            let enabled = parse_bool_flag(&flags, "--assoc-enabled", true)?;
            let allow_online = parse_bool_flag(&flags, "--allow-online", false)?;
            let res = svc
                .associate_phrase(caller, sid, rev, phrase, idle, enabled, allow_online, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(res).unwrap()
        }
        "cancel_assoc" => {
            let sid = require_flag(&flags, "--session-id")?;
            let rev = parse_u64_flag(&flags, "--draft-rev", 2)?;
            let reason = require_flag(&flags, "--reason")?;
            let count = svc
                .cancel_associations(caller, sid, rev, reason, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::json!({ "cancelled": count, "reason": reason })
        }
        "consume_assoc" => {
            let assoc_id = require_flag(&flags, "--assoc-id")?;
            let sid = require_flag(&flags, "--session-id")?;
            let rev = parse_u64_flag(&flags, "--draft-rev", 1)?;
            let aid = require_flag(&flags, "--asset-id")?;
            let view = svc
                .validate_and_consume_association(caller, assoc_id, sid, rev, aid, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(view).unwrap()
        }
        "mint_grant" => {
            let aid = require_flag(&flags, "--asset-id")?;
            let (asset, grant) = svc
                .mint_acs06_asset_grant(caller, aid, None, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::json!({ "asset": asset, "grant": grant })
        }
        "insert_draft" => {
            let aid = require_flag(&flags, "--asset-id")?;
            let dest = flags.get("--destination").map(String::as_str).unwrap_or("room-general");
            let body = flags.get("--body").map(String::as_str).unwrap_or("晚安");
            let res = svc
                .insert_into_chat_draft(caller, aid, dest, body, None, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(res).unwrap()
        }
        "undo_draft" => {
            let did = require_flag(&flags, "--draft-id")?;
            let res = svc
                .undo_chat_draft(caller, did, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(res).unwrap()
        }
        "confirm_send" => {
            let did = require_flag(&flags, "--draft-id")?;
            let user_confirmed = parse_bool_flag(&flags, "--user-confirmed", true)?;
            let fmt = MediaFormat::from_str_strict(
                flags.get("--format").map(String::as_str).unwrap_or("gif"),
            )
            .map_err(|e| e.to_string())?;
            let res = svc
                .confirm_chat_send_and_verify_recipient(caller, did, user_confirmed, fmt, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(res).unwrap()
        }
        "export_raw" => {
            let aid = require_flag(&flags, "--asset-id")?;
            let cancel = parse_bool_flag(&flags, "--cancel", false)?;
            let dialog = if cancel {
                SaveDialogOutcome::Cancelled
            } else {
                SaveDialogOutcome::Confirmed(PathBuf::from(require_flag(&flags, "--export-path")?))
            };
            let res = svc
                .export_raw_sticker(caller, aid, dialog, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(res).unwrap()
        }
        "audit" => {
            let entries = svc.inspect_audit(caller).map_err(|e| e.to_string())?;
            serde_json::json!({ "entries": entries })
        }
        other => return Err(format!("unsupported --op '{other}'")),
    };
    println!("{}", serde_json::to_string_pretty(&out).unwrap());
    Ok(())
}

pub fn run_stickers_verify_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, "--acs-stickers-verify", &["--state-dir"])?;
    let state_dir = PathBuf::from(require_flag(&flags, "--state-dir")?);
    let svc = StickerService::new(state_dir.clone()).map_err(|e| e.to_string())?;
    let now = 1_700_000_000_000u64;

    // 1. Standalone offline text Emoji (composite ZWJ single commit)
    let zwj = commit_text_emoji("family_zwj").map_err(|e| e.to_string())?;
    if !zwj.is_composite || !zwj.single_commit_unit || zwj.committed_text != "👨‍👩‍👧‍👦" {
        return Err("composite ZWJ emoji commit failed".to_string());
    }

    // 2. Import animated GIF & static PNG, verify offline favorite ranking & phrase association
    let gif_bytes = sample_animated_gif_bytes(0x33);
    let png_bytes = sample_static_png_bytes();
    let gif = svc
        .import_asset(
            "auto-input",
            &gif_bytes,
            MediaFormat::Gif,
            "Goodnight Cat",
            &["晚安".into(), "猫".into()],
            &["goodnight".into()],
            true,
            now,
        )
        .map_err(|e| e.to_string())?;
    let _png = svc
        .import_asset(
            "017-chat",
            &png_bytes,
            MediaFormat::Png,
            "Goodnight Static",
            &["晚安".into()],
            &[],
            false,
            now + 10,
        )
        .map_err(|e| e.to_string())?;
    if !gif.is_animated || gif.frame_count != 2 {
        return Err("imported GIF must retain 2 animated frames".to_string());
    }

    // 3. Offline phrase association for "晚安" -> favorited GIF first + stale cancel check
    let assoc = svc
        .associate_phrase("017-chat", "room-1", 1, "晚安", 500, true, false, now + 100)
        .map_err(|e| e.to_string())?;
    if assoc.candidates.first().map(|c| c.asset_id.as_str()) != Some(gif.asset_id.as_str()) {
        return Err("favorited animated GIF must rank first for '晚安'".to_string());
    }
    svc.cancel_associations("017-chat", "room-1", 2, "draft_updated", now + 200)
        .map_err(|e| e.to_string())?;
    if svc
        .validate_and_consume_association("017-chat", &assoc.association_id, "room-1", 1, &gif.asset_id, now + 210)
        .is_ok()
    {
        return Err("stale association must fail after draft update".to_string());
    }

    // 4. Shared original ACS-06 grant -> insert draft (no auto-send) -> confirm -> recipient plays GIF
    let draft_out = svc
        .insert_into_chat_draft("auto-input", &gif.asset_id, "room-1", "晚安！", None, now + 300)
        .map_err(|e| e.to_string())?;
    if draft_out.auto_sent || draft_out.grant.parent_dir_granted {
        return Err("draft invariant violated".to_string());
    }
    let playback = svc
        .confirm_chat_send_and_verify_recipient("017-chat", &draft_out.draft.draft_id, true, MediaFormat::Gif, now + 400)
        .map_err(|e| e.to_string())?;
    if !playback.playable_animation || playback.sha256 != gif.sha256 {
        return Err("recipient playback digest or animation verification failed".to_string());
    }

    // 5. Explicit raw GIF export for unsupported target (always use canonical absolute svc.state_dir!)
    let export_target = svc.state_dir.join("exported-goodnight.gif");
    let exp = svc
        .export_raw_sticker("auto-input", &gif.asset_id, SaveDialogOutcome::Confirmed(export_target.clone()), now + 500)
        .map_err(|e| e.to_string())?;
    if !matches!(exp, StickerExportOutcome::Exported { is_animated: true, .. }) {
        return Err("explicit raw GIF export failed".to_string());
    }

    println!(
        "{}",
        serde_json::to_string_pretty(&serde_json::json!({
            "contract": ACS_STICKERS_CONTRACT,
            "ok": true,
            "offline_emoji_zwj_ok": true,
            "offline_phrase_association_ok": true,
            "acs06_draft_and_recipient_animation_ok": true,
            "explicit_raw_gif_export_ok": true,
        }))
        .unwrap()
    );
    Ok(())
}

// ---------------------------------------------------------------------------
// 8. Unit Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_dir(prefix: &str) -> PathBuf {
        let p = std::env::temp_dir().join(format!(
            "autoos-acs09-{prefix}-{}-{}",
            std::process::id(),
            &random_hex_128()[..8]
        ));
        std::fs::create_dir_all(&p).unwrap();
        p
    }

    #[test]
    fn acs09_standalone_offline_emoji_works_without_sticker_service() {
        let favs = BTreeSet::from(["family_zwj".to_string()]);
        let res = search_text_emoji("晚安", &favs, 10);
        assert!(res.len() >= 2);
        let zwj = commit_text_emoji("family_zwj").unwrap();
        assert_eq!(zwj.committed_text, "👨‍👩‍👧‍👦");
        assert!(zwj.is_composite);
        assert!(zwj.codepoint_count >= 7);
        assert!(zwj.single_commit_unit);
        assert!(zwj.offline);

        let skin = commit_text_emoji("thumbs_up_medium").unwrap();
        assert_eq!(skin.committed_text, "👍🏽");
        assert!(skin.is_composite);
    }

    #[test]
    fn acs09_shared_library_association_cancel_acs06_draft_playback_and_export() {
        let root = temp_dir("full");
        let svc = StickerService::new(root.join("state")).unwrap();
        let now = 1_700_000_000_000u64;

        let gif_bytes = sample_animated_gif_bytes(0x7A);
        let png_bytes = sample_static_png_bytes();

        // Unauthorized caller rejected; corrupt media rejected; online search rejected
        assert_eq!(
            svc.import_asset("evil-app", &gif_bytes, MediaFormat::Gif, "Bad", &[], &[], false, now)
                .unwrap_err()
                .error_code(),
            "permission_denied"
        );
        assert_eq!(
            svc.import_asset("auto-input", b"NOT_A_GIF", MediaFormat::Gif, "Bad", &[], &[], false, now)
                .unwrap_err()
                .error_code(),
            "invalid_media"
        );
        assert_eq!(
            svc.search_stickers("auto-input", "晚安", true, 8, now)
                .unwrap_err()
                .error_code(),
            "online_search_disabled"
        );

        // Import animated GIF + static PNG; mark GIF favorite
        let gif = svc
            .import_asset(
                "auto-input",
                &gif_bytes,
                MediaFormat::Gif,
                "Goodnight Wave",
                &["晚安".into(), "睡觉".into()],
                &["gn".into()],
                true,
                now,
            )
            .unwrap();
        assert!(gif.is_animated && gif.frame_count == 2);
        let png = svc
            .import_asset(
                "017-chat",
                &png_bytes,
                MediaFormat::Png,
                "Static Moon",
                &["晚安".into()],
                &[],
                false,
                now + 5,
            )
            .unwrap();
        assert!(!png.is_animated && png.frame_count == 1);

        // Debounce < 500ms deferred; >= 500ms returns favorited GIF first
        assert_eq!(
            svc.associate_phrase("017-chat", "room-a", 1, "晚安", 250, true, false, now + 10)
                .unwrap_err()
                .error_code(),
            "pending_debounce"
        );
        let a1 = svc
            .associate_phrase("017-chat", "room-a", 1, "晚安", 500, true, false, now + 20)
            .unwrap();
        assert_eq!(a1.candidates[0].asset_id, gif.asset_id);

        // Esc / draft update / session switch cancel stale association
        svc.cancel_associations("017-chat", "room-a", 2, "esc_pressed", now + 30)
            .unwrap();
        assert_eq!(
            svc.validate_and_consume_association("017-chat", &a1.association_id, "room-a", 1, &gif.asset_id, now + 35)
                .unwrap_err()
                .error_code(),
            "association_stale"
        );

        // Same original asset granted to BOTH auto-input and 017-chat via ACS-06
        let (_, g_input) = svc.mint_acs06_asset_grant("auto-input", &gif.asset_id, None, now + 40).unwrap();
        let (_, g_chat) = svc.mint_acs06_asset_grant("017-chat", &gif.asset_id, None, now + 41).unwrap();
        assert!(!g_input.parent_dir_granted && !g_chat.parent_dir_granted);
        assert_eq!(g_input.mime_type, "image/gif");
        let (_, b_input) = svc.fileshare().read_granted_object("auto-input", &g_input.grant_id, now + 42).unwrap();
        let (_, b_chat) = svc.fileshare().read_granted_object("017-chat", &g_chat.grant_id, now + 42).unwrap();
        assert_eq!(b_input, gif_bytes);
        assert_eq!(b_chat, gif_bytes);

        // Insert into 017-chat draft -> undo cleans staging
        let d_undo = svc
            .insert_into_chat_draft("auto-input", &gif.asset_id, "room-a", "晚安先撤回", None, now + 50)
            .unwrap();
        assert!(!d_undo.auto_sent);
        let cancelled = svc.undo_chat_draft("017-chat", &d_undo.draft.draft_id, now + 55).unwrap();
        assert_eq!(cancelled.state, DraftState::Cancelled);

        // Second draft: auto-input cannot self-confirm; revoke source ACS-06 grant BEFORE 017-chat confirms -> recipient STILL plays animated GIF!
        let d_send = svc
            .insert_into_chat_draft("auto-input", &gif.asset_id, "room-a", "晚安好梦", None, now + 60)
            .unwrap();
        assert_eq!(
            svc.confirm_chat_send_and_verify_recipient("auto-input", &d_send.draft.draft_id, true, MediaFormat::Gif, now + 65)
                .unwrap_err()
                .error_code(),
            "fileshare_error"
        );
        // Revoke source ACS-06 grant before confirmation to prove staged/committed copy survives grant revocation
        svc.fileshare()
            .revoke_grant("auto-input", &d_send.grant.grant_id, now + 68)
            .unwrap();
        let playback = svc
            .confirm_chat_send_and_verify_recipient("017-chat", &d_send.draft.draft_id, true, MediaFormat::Gif, now + 70)
            .unwrap();
        assert!(playback.playable_animation);
        assert_eq!(playback.frame_count, 2);
        assert_eq!(playback.sha256, gif.sha256);

        // Hardening assertions: reject '.'/'..' IDs, draft_id traversal, and ancestor-symlink / '..' input media
        assert_eq!(validate_id(".", "id").unwrap_err().error_code(), "invalid_identifier");
        assert_eq!(validate_id("..", "id").unwrap_err().error_code(), "invalid_identifier");
        assert_eq!(
            svc.undo_chat_draft("017-chat", "../escape", now + 72)
                .unwrap_err()
                .error_code(),
            "invalid_identifier"
        );
        assert_eq!(
            validate_input_file_no_symlinks(Path::new("/tmp/a/../b.gif"), "--media-file")
                .unwrap_err()
                .error_code(),
            "path_violation"
        );

        // Explicit raw export cancel vs confirm
        let exp_cancel = svc
            .export_raw_sticker("auto-input", &gif.asset_id, SaveDialogOutcome::Cancelled, now + 80)
            .unwrap();
        assert!(matches!(exp_cancel, StickerExportOutcome::Cancelled { .. }));

        let exp_path = root.join("raw-export.gif");
        let exp_ok = svc
            .export_raw_sticker("auto-input", &gif.asset_id, SaveDialogOutcome::Confirmed(exp_path.clone()), now + 85)
            .unwrap();
        assert!(matches!(exp_ok, StickerExportOutcome::Exported { is_animated: true, .. }));
        assert_eq!(std::fs::read(&exp_path).unwrap(), gif_bytes);

        // Content-free audit: zero paths or phrases leaked
        let audit_json = serde_json::to_string(&svc.inspect_audit("desktop-host").unwrap()).unwrap();
        assert!(!audit_json.contains("晚安"));
        assert!(!audit_json.contains(&root.to_string_lossy().to_string()));

        let _ = std::fs::remove_dir_all(&root);
    }
}
