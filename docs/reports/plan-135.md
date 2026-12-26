# Delivery Report: PLAN-135 (`ACS-09` 贴图、离线动图联想与共享素材)

- **Plan**: [PLAN-135](../plans/archive/135-acs-stickers-and-shared-media.md)
- **Spec**: [Shell 规范：ACS-09 贴图、离线动图联想与共享素材](../specs/shell/acs-stickers.md)
- **Review**: [Independent Review (Round-2 `pass`)](../reviews/plan-135.md)
- **Implementation Commits**: `1ea348b` (initial delivery), `5bc808c` (Round-1 review hardening)

## 1. Delivered Capabilities

1. **Standalone Offline Text Emoji (`host/desktop/src/acs_stickers.rs`)**:
   - `search_text_emoji` and `commit_text_emoji` run 100% offline using local versioned data (`unicode-15.1-local`) with zero dependency on `StickerService` or `--state-dir`.
   - Commits composite Unicode sequences (ZWJ `👨‍👩‍👧‍👦`, skin-tone modifier `👍🏽`) atomically as a single commit unit, alongside localized keyword search and favorite-first ranking.
2. **Shared Local Sticker & Animated GIF Library (`acs.stickers/1`)**:
   - Validates real `GIF87a`/`GIF89a` block streams (calculating exact `frame_count` and `is_animated = frame_count >= 2`), `PNG` signatures/IHDR, and `WebP` headers; stores untouched original bytes deduplicated by SHA-256 so animated GIFs never degrade to static images.
   - Enforces caller allowlist (`auto-input`, `017-chat`, `desktop-host`) and offline-only v1 default (`online_search_enabled == false`, rejecting `allow_online=true`).
   - Private `0o700`/`0o600` persistence with Unix `(dev, ino)` TOCTOU verification, kernel `File::try_lock()`, full ancestor-to-leaf symlink/`..` rejection, `.corrupt.bak` forensic preservation, bounded state collections, and content-free audit log.
3. **Offline Phrase Association & Cancellation Fence (Design 09 §2)**:
   - Requires explicit chat opt-in (`association_enabled == true`), committed phrase input, and `>= 500ms` pause debounce (`pending_debounce` below 500ms).
   - Matches local tags/aliases (e.g. `"晚安"` → user's favorited animated GIF first) with CSPRNG `association_id` bound to `(session_id, draft_revision)`.
   - Draft edits (`draft_updated`), session switches (`session_switched`), and `Esc` (`esc_pressed`) immediately invalidate active associations (`association_stale`), and consumed associations reject replay.
4. **Genuine Reuse of `ACS-06` (`FileShareService`) for Shared Original Handoff & Explicit Raw Export**:
   - Added `gif` (`image/gif`) and `webp` (`image/webp`) MIME detection to `host/desktop/src/acs_fileshare.rs`.
   - Both `auto-input` and `017-chat` receive least-privilege `ACS-06` `ReadOnly` grants (`parent_dir_granted == false`) backed by the exact same original SHA-256 asset.
   - `insert_into_chat_draft` lands in `PendingUserConfirmation` (never auto-sends, body editable, undoable via `cancel_share_draft`, `auto-input` self-confirm blocked). User confirmation via `017-chat` persists a durable recipient copy that survives source ACS-06 grant revocation and verifies exact original SHA-256 + 2-frame animated `GIF89a` playback.
   - Unsupported targets use `export_raw_sticker` (`FileShareService::save_file` + `write_granted_target`) for explicit atomic raw `.gif` export (or cancel with 0 grants / 0 bytes written).

## 2. Verification Results (Spark Linux ARM64)

| Suite | Result | Overruns | Notes |
|---|---|---|---|
| `cargo test --offline -p os-desktop -- acs` | **31/31 PASS** | 0 | Includes `acs09_standalone_offline_emoji_works_without_sticker_service` & `acs09_shared_library_association_cancel_acs06_draft_playback_and_export` |
| `scripts/tests/verify_acs_stickers.py --case all` | **6/6 PASS** | 0 | V-01..V-06 (total `0.527s`): offline Emoji, shared GIF/PNG library, phrase association + 3 cancel fences + replay block, ACS-06 draft/undo/grant-revocation/recipient playback, explicit GIF export/cancel, corrupt recovery & symlink/`..`/CLI guards |
| Existing ACS Regressions (`ape_sample` 6/6, `fileshare` 7/7, `settings` 7/7, `discovery_multidep` 6/6, `discovery` 5/5, `clipboard` 3/3, `screenshot` 3/3, `syslog` 2/2, `release` 14/14) | **53/53 PASS** | 0 | Verified against compiled `ui-desktop` |

## 3. Platform Signoff Boundary

- **Spark Linux ARM64**: Fully verified end-to-end against compiled `ui-desktop` (`acs.stickers/1` + `acs.fileshare/1`), including standalone offline composite Emoji, shared original GIF/PNG library, offline `"晚安"` phrase association & stale cancellation, ACS-06 shared grants, Chat draft-first insertion/undo/confirmation surviving grant revocation, recipient 2-frame animated GIF verification, explicit raw `.gif` export/cancel, and storage/CLI security hardening.
- **Windows AMD64 / Aunix Native Desktop**: Real AutoInput popup window rendering, AutoChat live animated GIF canvas playback, and third-party Windows app direct-insert vs raw-export UX remain within target-host signoff scope.
