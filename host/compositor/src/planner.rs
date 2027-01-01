//! Pure cross-platform scene graph, multi-window layout, hit-testing,
//! and DRM/KMS Direct Scanout vs Composite Fallback planner (Design 06 §3.1).

pub const DEFAULT_WIDTH: i32 = 1024;
pub const DEFAULT_HEIGHT: i32 = 600;
pub const TITLEBAR_H: i32 = 26;
pub const CLOSE_BTN_W: i32 = 26;
pub const MAX_WINDOWS: usize = 8;

pub const BG_COLOR: u32 = 0xff18_2538;
pub const BAR_ACTIVE: u32 = 0xff2a_5caa;
pub const BAR_INACTIVE: u32 = 0xff3d_495c;
pub const CLOSE_COLOR: u32 = 0xffbd_4840;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ScanoutMode {
    Direct,
    Composite,
}

impl ScanoutMode {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Direct => "direct",
            Self::Composite => "composite",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PixelKind {
    Xrgb8888,
    Argb8888,
}

impl PixelKind {
    pub fn is_opaque_scanout(self) -> bool {
        matches!(self, Self::Xrgb8888)
    }
}

#[derive(Debug, Clone)]
pub struct WindowState {
    pub win_id: u32,
    pub slot: usize,
    pub pid: i32,
    pub uid: u32,
    pub fullscreen: bool,
    pub opaque: bool,
    pub pixel_kind: PixelKind,
    pub x: i32,
    pub y: i32,
    pub width: i32,
    pub height: i32,
    pub frames: u32,
    pub pixels: Vec<u32>,
}

impl WindowState {
    pub fn close_center(&self) -> (i32, i32) {
        if self.fullscreen {
            (self.x + self.width - CLOSE_BTN_W / 2, self.y + TITLEBAR_H / 2)
        } else {
            (self.x + self.width - CLOSE_BTN_W / 2, self.y - TITLEBAR_H / 2)
        }
    }

    pub fn hit_content(&self, px: i32, py: i32) -> bool {
        px >= self.x && px < self.x + self.width && py >= self.y && py < self.y + self.height
    }

    pub fn hit_titlebar(&self, px: i32, py: i32) -> bool {
        if self.fullscreen {
            return false;
        }
        px >= self.x && px < self.x + self.width && py >= self.y - TITLEBAR_H && py < self.y
    }

    pub fn hit_close(&self, px: i32, py: i32) -> bool {
        if self.fullscreen {
            return false;
        }
        px >= self.x + self.width - CLOSE_BTN_W
            && px < self.x + self.width
            && py >= self.y - TITLEBAR_H
            && py < self.y
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum HitTarget {
    None,
    Close(u32),
    Titlebar(u32),
    Content { win_id: u32, local_x: i32, local_y: i32 },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PlanDecision {
    DirectScanout { win_id: u32 },
    Composite,
}

#[derive(Debug, Default, Clone)]
pub struct FrameMetrics {
    pub direct_commits: u64,
    pub composite_commits: u64,
    pub atomic_tests: u64,
    pub atomic_fallbacks: u64,
    pub page_flips: u64,
    pub idle_wakes: u64,
    pub idle_commits: u64,
    pub client_disconnects: u64,
}

pub struct ScenePlanner {
    pub screen_w: i32,
    pub screen_h: i32,
    pub force_composite: bool,
    pub windows: Vec<WindowState>,
    pub focused: Option<u32>,
    pub pointer_x: i32,
    pub pointer_y: i32,
    pub pointer_visible: bool,
    pub dirty: bool,
    pub last_mode: Option<ScanoutMode>,
    pub metrics: FrameMetrics,
}

impl ScenePlanner {
    pub fn new(screen_w: i32, screen_h: i32, force_composite: bool) -> Self {
        Self {
            screen_w,
            screen_h,
            force_composite,
            windows: Vec::new(),
            focused: None,
            pointer_x: screen_w - 20,
            pointer_y: screen_h - 20,
            pointer_visible: false,
            dirty: true,
            last_mode: None,
            metrics: FrameMetrics::default(),
        }
    }

    pub fn alloc_slot(&self, preferred: Option<usize>) -> usize {
        if let Some(s) = preferred {
            if s < MAX_WINDOWS && !self.windows.iter().any(|w| w.slot == s) {
                return s;
            }
        }
        for slot in 0..MAX_WINDOWS {
            if !self.windows.iter().any(|w| w.slot == slot) {
                return slot;
            }
        }
        0
    }

    pub fn compute_origin(&self, slot: usize, fullscreen: bool, w: i32, h: i32) -> (i32, i32) {
        if fullscreen {
            return (0, 0);
        }
        match slot {
            0 => (16, (TITLEBAR_H + 10).min((self.screen_h - h).max(TITLEBAR_H))),
            1 => (528, (TITLEBAR_H + 10).min((self.screen_h - h).max(TITLEBAR_H))),
            2 => (
                ((self.screen_w - w) / 2).max(0),
                (self.screen_h - h - 16).max(TITLEBAR_H + 10),
            ),
            s => (
                ((self.screen_w - w) / 2 + ((s as i32) - 2) * 24).clamp(0, (self.screen_w - w).max(0)),
                (TITLEBAR_H + 24 + ((s as i32) - 2) * 20).min((self.screen_h - h).max(TITLEBAR_H)),
            ),
        }
    }

    pub fn upsert_window(&mut self, mut win: WindowState) {
        let (x, y) = self.compute_origin(win.slot, win.fullscreen, win.width, win.height);
        win.x = x;
        win.y = y;
        let id = win.win_id;
        if let Some(existing) = self.windows.iter_mut().find(|w| w.win_id == id) {
            *existing = win;
        } else {
            self.windows.push(win);
            self.focused = Some(id);
        }
        self.dirty = true;
    }

    pub fn remove_window(&mut self, win_id: u32, is_disconnect: bool) -> Option<WindowState> {
        let idx = self.windows.iter().position(|w| w.win_id == win_id)?;
        let removed = self.windows.remove(idx);
        if self.focused == Some(win_id) {
            self.focused = self.windows.last().map(|w| w.win_id);
        }
        if is_disconnect {
            self.metrics.client_disconnects += 1;
        }
        self.dirty = true;
        Some(removed)
    }

    pub fn focus_and_raise(&mut self, win_id: u32) -> bool {
        let Some(idx) = self.windows.iter().position(|w| w.win_id == win_id) else {
            return false;
        };
        let changed = self.focused != Some(win_id) || idx + 1 != self.windows.len();
        let w = self.windows.remove(idx);
        self.windows.push(w);
        self.focused = Some(win_id);
        if changed {
            self.dirty = true;
        }
        changed
    }

    pub fn set_pointer(&mut self, x: i32, y: i32) -> bool {
        let nx = x.clamp(0, self.screen_w - 1);
        let ny = y.clamp(0, self.screen_h - 1);
        if nx != self.pointer_x || ny != self.pointer_y || !self.pointer_visible {
            self.pointer_x = nx;
            self.pointer_y = ny;
            self.pointer_visible = true;
            self.dirty = true;
            true
        } else {
            false
        }
    }

    pub fn hit_test(&self, px: i32, py: i32) -> HitTarget {
        for w in self.windows.iter().rev() {
            if w.hit_close(px, py) {
                return HitTarget::Close(w.win_id);
            }
            if w.hit_titlebar(px, py) {
                return HitTarget::Titlebar(w.win_id);
            }
            if w.hit_content(px, py) {
                return HitTarget::Content {
                    win_id: w.win_id,
                    local_x: px - w.x,
                    local_y: py - w.y,
                };
            }
        }
        HitTarget::None
    }

    /// Design 06 §3.1 direct-scanout eligibility:
    /// - `--force-composite` must be false
    /// - Exactly 1 mapped window, marked fullscreen, opaque (XRGB8888 or explicit opaque),
    ///   covering the full CRTC mode (0, 0, screen_w, screen_h) with complete backing pixels.
    pub fn plan_output(&self) -> PlanDecision {
        if self.force_composite {
            return PlanDecision::Composite;
        }
        if self.windows.len() == 1 {
            let w = &self.windows[0];
            let full_pixels = (self.screen_w as usize) * (self.screen_h as usize);
            if w.fullscreen
                && (w.opaque || w.pixel_kind.is_opaque_scanout())
                && w.x == 0
                && w.y == 0
                && w.width == self.screen_w
                && w.height == self.screen_h
                && w.pixels.len() >= full_pixels
            {
                return PlanDecision::DirectScanout { win_id: w.win_id };
            }
        }
        PlanDecision::Composite
    }

    /// Composes all mapped windows (and titlebars for non-fullscreen windows) into `out` (XRGB8888).
    /// Software cursor is drawn only when at least one non-fullscreen window exists or screen is empty,
    /// keeping `--force-composite` 100% pixel-identical to Direct Scanout for fullscreen surfaces.
    pub fn compose_into(&self, out: &mut [u32]) {
        let sw = self.screen_w as usize;
        let sh = self.screen_h as usize;
        debug_assert!(out.len() >= sw * sh);

        let full_cover = self.windows.len() == 1
            && self.windows[0].fullscreen
            && self.windows[0].x == 0
            && self.windows[0].y == 0
            && self.windows[0].width == self.screen_w
            && self.windows[0].height == self.screen_h;

        if !full_cover {
            out[..sw * sh].fill(BG_COLOR);
        }

        for w in &self.windows {
            if !w.fullscreen {
                let is_foc = self.focused == Some(w.win_id);
                let bar_col = if is_foc { BAR_ACTIVE } else { BAR_INACTIVE };
                for y in 0..TITLEBAR_H {
                    let dy = w.y - TITLEBAR_H + y;
                    if dy < 0 || dy >= self.screen_h {
                        continue;
                    }
                    let row = (dy as usize) * sw;
                    for x in 0..w.width {
                        let sx = w.x + x;
                        if sx < 0 || sx >= self.screen_w {
                            continue;
                        }
                        let dx = w.width - 1 - x;
                        let mut col = if dx < CLOSE_BTN_W { CLOSE_COLOR } else { bar_col };
                        if y >= 7 && y < TITLEBAR_H - 7 && (dx == y || dx == TITLEBAR_H - 1 - y) {
                            col = 0xffff_ffff;
                        }
                        out[row + sx as usize] = col;
                    }
                }
            }

            let copy_w = w.width.min(self.screen_w - w.x).max(0) as usize;
            if copy_w == 0 {
                continue;
            }
            for y in 0..w.height {
                let dy = w.y + y;
                if dy < 0 || dy >= self.screen_h {
                    continue;
                }
                let src_off = (y as usize) * (w.width as usize);
                let dst_off = (dy as usize) * sw + (w.x as usize);
                if src_off + copy_w <= w.pixels.len() && dst_off + copy_w <= out.len() {
                    out[dst_off..dst_off + copy_w].copy_from_slice(&w.pixels[src_off..src_off + copy_w]);
                }
            }
        }

        // Draw crisp 14px software pointer when not in full-bleed fullscreen mode
        if self.pointer_visible && !full_cover {
            for y in 0..14 {
                let dy = self.pointer_y + y;
                if dy < 0 || dy >= self.screen_h {
                    break;
                }
                let row = (dy as usize) * sw;
                let max_x = ((y / 2) + 2).min(7);
                for x in 0..max_x {
                    let dx = self.pointer_x + x;
                    if dx < 0 || dx >= self.screen_w {
                        break;
                    }
                    let col = if x == 0 || y == 0 || x == max_x - 1 {
                        0xff00_0000
                    } else {
                        0xffff_ffff
                    };
                    out[row + dx as usize] = col;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn mk_win(id: u32, slot: usize, fullscreen: bool, w: i32, h: i32, color: u32) -> WindowState {
        WindowState {
            win_id: id,
            slot,
            pid: 100 + id as i32,
            uid: 1000,
            fullscreen,
            opaque: true,
            pixel_kind: PixelKind::Xrgb8888,
            x: 0,
            y: 0,
            width: w,
            height: h,
            frames: 1,
            pixels: vec![color; (w * h) as usize],
        }
    }

    #[test]
    fn direct_scanout_eligible_only_for_single_opaque_fullscreen() {
        let mut p = ScenePlanner::new(1024, 600, false);
        assert_eq!(p.plan_output(), PlanDecision::Composite);

        p.upsert_window(mk_win(1, 0, true, 1024, 600, 0xff11_2233));
        assert_eq!(p.plan_output(), PlanDecision::DirectScanout { win_id: 1 });

        // Second popup window forces fallback to Composite
        p.upsert_window(mk_win(2, 1, false, 420, 320, 0xff44_5566));
        assert_eq!(p.plan_output(), PlanDecision::Composite);

        // Removing popup returns to Direct Scanout
        p.remove_window(2, false);
        assert_eq!(p.plan_output(), PlanDecision::DirectScanout { win_id: 1 });
    }

    #[test]
    fn force_composite_overrides_direct_scanout_with_identical_pixels() {
        let mut p_dir = ScenePlanner::new(1024, 600, false);
        let mut p_cmp = ScenePlanner::new(1024, 600, true);
        let w = mk_win(1, 0, true, 1024, 600, 0xffaa_bbcc);
        p_dir.upsert_window(w.clone());
        p_cmp.upsert_window(w.clone());

        assert_eq!(p_dir.plan_output(), PlanDecision::DirectScanout { win_id: 1 });
        assert_eq!(p_cmp.plan_output(), PlanDecision::Composite);

        let mut buf = vec![0u32; 1024 * 600];
        p_cmp.compose_into(&mut buf);
        assert_eq!(buf, w.pixels);
    }

    #[test]
    fn wrong_size_or_transparent_window_cannot_direct_scanout() {
        let mut p = ScenePlanner::new(1024, 600, false);
        p.upsert_window(mk_win(1, 0, true, 800, 600, 0xff11_2233));
        assert_eq!(p.plan_output(), PlanDecision::Composite);

        let mut transp = mk_win(1, 0, true, 1024, 600, 0x8011_2233);
        transp.opaque = false;
        transp.pixel_kind = PixelKind::Argb8888;
        p.upsert_window(transp);
        assert_eq!(p.plan_output(), PlanDecision::Composite);
    }

    #[test]
    fn multi_window_layout_focus_hit_test_and_crash_cleanup() {
        let mut p = ScenePlanner::new(1024, 600, false);
        p.upsert_window(mk_win(1, 0, false, 480, 320, 0xff22_3344));
        p.upsert_window(mk_win(2, 1, false, 420, 320, 0xff55_6677));

        let w0 = &p.windows[0];
        let w1 = &p.windows[1];
        assert_eq!((w0.x, w0.y), (16, 36));
        assert_eq!((w1.x, w1.y), (528, 36));
        assert_eq!(p.focused, Some(2));

        // Click Slot 0 content -> hit_test finds win 1
        assert_eq!(
            p.hit_test(16 + 100, 36 + 50),
            HitTarget::Content { win_id: 1, local_x: 100, local_y: 50 }
        );
        assert!(p.focus_and_raise(1));
        assert_eq!(p.focused, Some(1));
        assert_eq!(p.windows.last().unwrap().win_id, 1);

        // Close button hit on win 2
        let (cx, cy) = p.windows[0].close_center();
        assert_eq!(p.hit_test(cx, cy), HitTarget::Close(2));

        // Simulate abrupt crash (SIGKILL disconnect) of win 1
        let removed = p.remove_window(1, true);
        assert!(removed.is_some());
        assert_eq!(p.metrics.client_disconnects, 1);
        assert_eq!(p.focused, Some(2));
        assert_eq!(p.windows.len(), 1);
    }

    #[test]
    fn pointer_clamp_and_idle_dirty_suppression() {
        let mut p = ScenePlanner::new(1024, 600, false);
        p.dirty = false;
        assert!(p.set_pointer(2000, -50));
        assert_eq!((p.pointer_x, p.pointer_y), (1023, 0));
        assert!(p.dirty);
        p.dirty = false;
        // Same coordinates do not dirty scene
        assert!(!p.set_pointer(1023, 0));
        assert!(!p.dirty);
    }

    #[test]
    fn notes_slot_allocation_and_titlebar_rendering() {
        let mut p = ScenePlanner::new(1024, 600, false);
        assert_eq!(p.alloc_slot(Some(1)), 1);
        assert_eq!(p.alloc_slot(Some(2)), 2);
        assert_eq!(p.alloc_slot(None), 0);
        p.upsert_window(mk_win(1, 0, false, 480, 320, 0xff11_2233));
        p.upsert_window(mk_win(2, 1, false, 420, 320, 0xff44_5566));
        assert_eq!(p.alloc_slot(None), 2);
        let (x2, y2) = p.compute_origin(2, false, 260, 180);
        assert_eq!((x2, y2), (382, 404));
        assert!(y2 - TITLEBAR_H >= 36 + 320);

        let mut buf = vec![0u32; 1024 * 600];
        p.compose_into(&mut buf);
        // Background outside windows
        assert_eq!(buf[0], BG_COLOR);
        // Slot 0 window body
        assert_eq!(buf[36 * 1024 + 20], 0xff11_2233);
        // Slot 1 active titlebar above y=36
        assert_eq!(buf[12 * 1024 + 540], BAR_ACTIVE);
        // Slot 0 inactive titlebar above y=36
        assert_eq!(buf[12 * 1024 + 24], BAR_INACTIVE);
        // Slot 1 close button top-right corner
        assert_eq!(buf[12 * 1024 + (528 + 420 - 4)], CLOSE_COLOR);
    }

    #[test]
    fn fullscreen_window_has_no_titlebar_hit() {
        let mut p = ScenePlanner::new(1024, 600, false);
        p.upsert_window(mk_win(1, 0, true, 1024, 600, 0xff33_4455));
        assert_eq!(
            p.hit_test(1020, 5),
            HitTarget::Content { win_id: 1, local_x: 1020, local_y: 5 }
        );
    }
}
