//! Pure-Rust XKB v1 US-QWERTY keymap generator and modifier state tracker.
//! Zero external libxkbcommon.so dependency in the compositor binary.

use std::io;
use std::os::unix::io::{FromRawFd, OwnedFd};

pub const KEY_LEFTSHIFT: u32 = 42;
pub const KEY_RIGHTSHIFT: u32 = 54;
pub const KEY_LEFTCTRL: u32 = 29;
pub const KEY_RIGHTCTRL: u32 = 97;
pub const KEY_LEFTALT: u32 = 56;
pub const KEY_RIGHTALT: u32 = 100;
pub const KEY_CAPSLOCK: u32 = 58;
pub const KEY_F11: u32 = 87;
pub const KEY_F12: u32 = 88;

pub const MOD_SHIFT: u32 = 1 << 0;
pub const MOD_LOCK: u32 = 1 << 1;
pub const MOD_CTRL: u32 = 1 << 2;
pub const MOD_ALT: u32 = 1 << 3;

/// Standards-compliant minimal XKB v1 US-QWERTY keymap (evdev keycodes = linux_code + 8).
/// Directly parseable by libxkbcommon (`xkb_keymap_new_from_string(..., XKB_KEYMAP_FORMAT_TEXT_V1, 0)`).
pub const US_QWERTY_XKB_V1: &str = r#"xkb_keymap {
xkb_keycodes "(unnamed)" {
    minimum = 8;
    maximum = 255;
    <ESC>  = 9;
    <AE01> = 10; <AE02> = 11; <AE03> = 12; <AE04> = 13; <AE05> = 14;
    <AE06> = 15; <AE07> = 16; <AE08> = 17; <AE09> = 18; <AE10> = 19;
    <AE11> = 20; <AE12> = 21; <BKSP> = 22; <TAB>  = 23;
    <AD01> = 24; <AD02> = 25; <AD03> = 26; <AD04> = 27; <AD05> = 28;
    <AD06> = 29; <AD07> = 30; <AD08> = 31; <AD09> = 32; <AD10> = 33;
    <AD11> = 34; <AD12> = 35; <RTRN> = 36; <LCTL> = 37;
    <AC01> = 38; <AC02> = 39; <AC03> = 40; <AC04> = 41; <AC05> = 42;
    <AC06> = 43; <AC07> = 44; <AC08> = 45; <AC09> = 46; <AC10> = 47;
    <AC11> = 48; <TLDE> = 49; <LFSH> = 50; <BKSL> = 51;
    <AB01> = 52; <AB02> = 53; <AB03> = 54; <AB04> = 55; <AB05> = 56;
    <AB06> = 57; <AB07> = 58; <AB08> = 59; <AB09> = 60; <AB10> = 61;
    <RTSH> = 62; <LALT> = 64; <SPCE> = 65; <CAPS> = 66;
    <FK01> = 67; <FK02> = 68; <FK03> = 69; <FK04> = 70; <FK05> = 71;
    <FK06> = 72; <FK07> = 73; <FK08> = 74; <FK09> = 75; <FK10> = 76;
    <FK11> = 95; <FK12> = 96; <RCTL> = 105; <RALT> = 108;
};

xkb_types "(unnamed)" {
    virtual_modifiers NumLock,Alt,LevelThree,Super;
    type "ONE_LEVEL" {
        modifiers = none;
        level_name[Level1] = "Any";
    };
    type "TWO_LEVEL" {
        modifiers = Shift;
        map[Shift] = Level2;
        level_name[Level1] = "Base";
        level_name[Level2] = "Shift";
    };
    type "ALPHABETIC" {
        modifiers = Shift+Lock;
        map[Shift] = Level2;
        map[Lock] = Level2;
        level_name[Level1] = "Base";
        level_name[Level2] = "Caps";
    };
};

xkb_compatibility "(unnamed)" {
    interpret Shift_L+AnyOf(all) { action = SetMods(modifiers=Shift,clearLocks); };
    interpret Shift_R+AnyOf(all) { action = SetMods(modifiers=Shift,clearLocks); };
    interpret Control_L+AnyOf(all) { action = SetMods(modifiers=Control,clearLocks); };
    interpret Control_R+AnyOf(all) { action = SetMods(modifiers=Control,clearLocks); };
    interpret Alt_L+AnyOf(all) { action = SetMods(modifiers=Mod1,clearLocks); };
    interpret Alt_R+AnyOf(all) { action = SetMods(modifiers=Mod1,clearLocks); };
    interpret Caps_Lock+AnyOf(all) { action = LockMods(modifiers=Lock); };
    interpret Any+AnyOf(all) { action = SetMods(modifiers=modMapMods,clearLocks); };
};

xkb_symbols "(unnamed)" {
    name[group1]="English (US)";
    key <ESC>  { [ Escape ] };
    key <AE01> { [ 1, exclam ] };
    key <AE02> { [ 2, at ] };
    key <AE03> { [ 3, numbersign ] };
    key <AE04> { [ 4, dollar ] };
    key <AE05> { [ 5, percent ] };
    key <AE06> { [ 6, asciicircum ] };
    key <AE07> { [ 7, ampersand ] };
    key <AE08> { [ 8, asterisk ] };
    key <AE09> { [ 9, parenleft ] };
    key <AE10> { [ 0, parenright ] };
    key <AE11> { [ minus, underscore ] };
    key <AE12> { [ equal, plus ] };
    key <BKSP> { [ BackSpace ] };
    key <TAB>  { [ Tab ] };
    key <AD01> { [ q, Q ] };
    key <AD02> { [ w, W ] };
    key <AD03> { [ e, E ] };
    key <AD04> { [ r, R ] };
    key <AD05> { [ t, T ] };
    key <AD06> { [ y, Y ] };
    key <AD07> { [ u, U ] };
    key <AD08> { [ i, I ] };
    key <AD09> { [ o, O ] };
    key <AD10> { [ p, P ] };
    key <AD11> { [ bracketleft, braceleft ] };
    key <AD12> { [ bracketright, braceright ] };
    key <RTRN> { [ Return ] };
    key <LCTL> { [ Control_L ] };
    key <AC01> { [ a, A ] };
    key <AC02> { [ s, S ] };
    key <AC03> { [ d, D ] };
    key <AC04> { [ f, F ] };
    key <AC05> { [ g, G ] };
    key <AC06> { [ h, H ] };
    key <AC07> { [ j, J ] };
    key <AC08> { [ k, K ] };
    key <AC09> { [ l, L ] };
    key <AC10> { [ semicolon, colon ] };
    key <AC11> { [ apostrophe, quotedbl ] };
    key <TLDE> { [ grave, asciitilde ] };
    key <LFSH> { [ Shift_L ] };
    key <BKSL> { [ backslash, bar ] };
    key <AB01> { [ z, Z ] };
    key <AB02> { [ x, X ] };
    key <AB03> { [ c, C ] };
    key <AB04> { [ v, V ] };
    key <AB05> { [ b, B ] };
    key <AB06> { [ n, N ] };
    key <AB07> { [ m, M ] };
    key <AB08> { [ comma, less ] };
    key <AB09> { [ period, greater ] };
    key <AB10> { [ slash, question ] };
    key <RTSH> { [ Shift_R ] };
    key <LALT> { [ Alt_L ] };
    key <SPCE> { [ space ] };
    key <CAPS> { [ Caps_Lock ] };
    key <FK01> { [ F1 ] };
    key <FK02> { [ F2 ] };
    key <FK03> { [ F3 ] };
    key <FK04> { [ F4 ] };
    key <FK05> { [ F5 ] };
    key <FK06> { [ F6 ] };
    key <FK07> { [ F7 ] };
    key <FK08> { [ F8 ] };
    key <FK09> { [ F9 ] };
    key <FK10> { [ F10 ] };
    key <FK11> { [ F11 ] };
    key <FK12> { [ F12 ] };
    key <RCTL> { [ Control_R ] };
    key <RALT> { [ Alt_R ] };
    modifier_map Shift   { <LFSH>, <RTSH> };
    modifier_map Lock    { <CAPS> };
    modifier_map Control { <LCTL>, <RCTL> };
    modifier_map Mod1    { <LALT>, <RALT> };
};
};
"#;

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct ModifierState {
    pub depressed: u32,
    pub latched: u32,
    pub locked: u32,
    pub group: u32,
    shift_l: bool,
    shift_r: bool,
    ctrl_l: bool,
    ctrl_r: bool,
    alt_l: bool,
    alt_r: bool,
}

impl ModifierState {
    /// Updates modifier bitmasks for an evdev key event. Returns `true` if any mask changed.
    pub fn update_key(&mut self, code: u32, down: bool) -> bool {
        let prev = (self.depressed, self.latched, self.locked, self.group);
        match code {
            KEY_LEFTSHIFT => self.shift_l = down,
            KEY_RIGHTSHIFT => self.shift_r = down,
            KEY_LEFTCTRL => self.ctrl_l = down,
            KEY_RIGHTCTRL => self.ctrl_r = down,
            KEY_LEFTALT => self.alt_l = down,
            KEY_RIGHTALT => self.alt_r = down,
            KEY_CAPSLOCK if down => self.locked ^= MOD_LOCK,
            _ => return false,
        }
        let mut dep = 0u32;
        if self.shift_l || self.shift_r {
            dep |= MOD_SHIFT;
        }
        if self.ctrl_l || self.ctrl_r {
            dep |= MOD_CTRL;
        }
        if self.alt_l || self.alt_r {
            dep |= MOD_ALT;
        }
        self.depressed = dep;
        (self.depressed, self.latched, self.locked, self.group) != prev
    }
}

/// Creates an unlinked file descriptor containing the NUL-terminated XKB v1 keymap.
pub fn create_keymap_fd() -> io::Result<(OwnedFd, u32)> {
    let dir = std::env::var("XDG_RUNTIME_DIR").unwrap_or_else(|_| "/tmp".to_string());
    let mut tmpl = format!("{dir}/os165-xkb-XXXXXX\0").into_bytes();
    let fd = unsafe { libc::mkstemp(tmpl.as_mut_ptr() as *mut libc::c_char) };
    if fd < 0 {
        return Err(io::Error::last_os_error());
    }
    unsafe {
        libc::unlink(tmpl.as_ptr() as *const libc::c_char);
    }
    let bytes = US_QWERTY_XKB_V1.as_bytes();
    let mut buf = Vec::with_capacity(bytes.len() + 1);
    buf.extend_from_slice(bytes);
    buf.push(0);
    let mut off = 0;
    while off < buf.len() {
        let w = unsafe { libc::write(fd, buf[off..].as_ptr() as *const libc::c_void, buf.len() - off) };
        if w < 0 {
            let err = io::Error::last_os_error();
            unsafe { libc::close(fd) };
            return Err(err);
        }
        off += w as usize;
    }
    unsafe {
        libc::lseek(fd, 0, libc::SEEK_SET);
    }
    let owned = unsafe { OwnedFd::from_raw_fd(fd) };
    Ok((owned, buf.len() as u32))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Read;

    #[test]
    fn modifier_state_tracks_shift_ctrl_alt_and_capslock() {
        let mut st = ModifierState::default();
        assert!(!st.update_key(30, true)); // 'a' is not a modifier
        assert!(st.update_key(KEY_LEFTSHIFT, true));
        assert_eq!(st.depressed, MOD_SHIFT);
        assert!(!st.update_key(KEY_RIGHTSHIFT, true)); // Shift already set
        assert!(!st.update_key(KEY_LEFTSHIFT, false)); // Right shift still held
        assert_eq!(st.depressed, MOD_SHIFT);
        assert!(st.update_key(KEY_RIGHTSHIFT, false));
        assert_eq!(st.depressed, 0);

        assert!(st.update_key(KEY_CAPSLOCK, true));
        assert_eq!(st.locked, MOD_LOCK);
        assert!(!st.update_key(KEY_CAPSLOCK, false));
        assert_eq!(st.locked, MOD_LOCK);
        assert!(st.update_key(KEY_CAPSLOCK, true));
        assert_eq!(st.locked, 0);

        assert!(st.update_key(KEY_LEFTCTRL, true));
        assert!(st.update_key(KEY_LEFTALT, true));
        assert_eq!(st.depressed, MOD_CTRL | MOD_ALT);
    }

    #[test]
    fn keymap_fd_contains_valid_nul_terminated_xkb_v1() {
        let (fd, sz) = create_keymap_fd().expect("create_keymap_fd");
        assert_eq!(sz as usize, US_QWERTY_XKB_V1.len() + 1);
        let mut f = std::fs::File::from(fd);
        let mut data = Vec::new();
        f.read_to_end(&mut data).expect("read keymap");
        assert_eq!(data.len(), sz as usize);
        assert_eq!(*data.last().unwrap(), 0);
        let text = std::str::from_utf8(&data[..data.len() - 1]).unwrap();
        assert!(text.contains("xkb_keymap"));
        assert!(text.contains("xkb_symbols"));
        assert!(text.contains("<LFSH> = 50;"));
        assert!(text.contains("<AE11> = 20;"));
    }
}
