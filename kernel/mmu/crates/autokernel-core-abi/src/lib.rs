//! AutoKernel Core Shared ABI (`#![no_std]`, zero external dependencies).
//!
//! Bit-exact Rust mirror of `kernel/core/include/autokernel/{ak_types,ak_time,ak_ring,ak_abi,ak_hook}.h`.
//! Used by `kernel/mmu` (Framekernel) and host tools to share one verified contract with
//! `kernel/rtos` (MCU real-time kernel) across cross-core RPC, completion rings, and hooks.

#![cfg_attr(not(test), no_std)]

use core::mem::size_of;

pub const AK_MSG_MAGIC: u16 = 0x414b; // "AK"
pub const AK_ABI_VERSION: u8 = 1;
pub const AK_DEADLINE_NONE: u64 = u64::MAX;
pub const AK_CLOCK54_MASK: u64 = (1u64 << 54) - 1;
pub const AK_CLOCK54_HALF: u64 = 1u64 << 53;

/// Unified status codes (0 .. -4 match `kernel_v2.at` directly).
#[repr(i32)]
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub enum AkStatus {
    Ok = 0,
    Again = -1,
    Wait = -2,
    TimedOut = -3,
    Invalid = -4,
    Perm = -5,
    NoMem = -6,
    Full = -7,
    Busy = -8,
    Fault = -9,
    Revoked = -10,
}

#[repr(u8)]
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub enum AkObjKind {
    None = 0,
    Task = 1,
    Queue = 2,
    Ring = 3,
    Sem = 4,
    Mutex = 5,
    Timer = 6,
    Vmo = 7,
    Domain = 8,
    Irq = 9,
    Hook = 10,
}

pub mod rights {
    pub const NONE: u16 = 0;
    pub const READ: u16 = 1 << 0;
    pub const WRITE: u16 = 1 << 1;
    pub const WAIT: u16 = 1 << 2;
    pub const SIGNAL: u16 = 1 << 3;
    pub const MAP: u16 = 1 << 4;
    pub const GRANT: u16 = 1 << 5;
    pub const CONTROL: u16 = 1 << 6;
    pub const IRQ: u16 = 1 << 7;
    pub const ALL: u16 = 0x00ff;
}

/// 8-byte compact Capability Handle (`ak_cap_t`).
#[repr(C)]
#[derive(Copy, Clone, Debug, Eq, PartialEq, Default)]
pub struct AkCap {
    pub slot: u16,
    pub gen: u16,
    pub kind: u8,
    pub domain: u8,
    pub rights: u16,
}

impl AkCap {
    pub const NULL: Self = Self {
        slot: 0,
        gen: 0,
        kind: AkObjKind::None as u8,
        domain: 0,
        rights: 0,
    };

    #[inline]
    pub const fn new(slot: u16, gen: u16, kind: AkObjKind, domain: u8, cap_rights: u16) -> Self {
        Self {
            slot,
            gen,
            kind: kind as u8,
            domain,
            rights: cap_rights,
        }
    }

    #[inline]
    pub const fn is_valid(self) -> bool {
        self.gen != 0 && self.kind != (AkObjKind::None as u8)
    }

    #[inline]
    pub const fn has_rights(self, required: u16) -> bool {
        self.is_valid() && (self.rights & required) == required
    }

    #[inline]
    pub const fn derive(self, mask: u16) -> Self {
        if !self.has_rights(rights::GRANT) {
            return Self::NULL;
        }
        Self {
            rights: self.rights & mask,
            ..self
        }
    }
}

/// 32-byte Submission Queue Entry (`ak_sqe_t`).
#[repr(C)]
#[derive(Copy, Clone, Debug, Eq, PartialEq, Default)]
pub struct AkSqe {
    pub opcode: u16,
    pub flags: u16,
    pub user_tag: u32,
    pub target: AkCap,
    pub arg0: u64,
    pub arg1: u64,
}

/// 32-byte Completion Queue Entry (`ak_cqe_t`).
#[repr(C)]
#[derive(Copy, Clone, Debug, Eq, PartialEq, Default)]
pub struct AkCqe {
    pub user_tag: u32,
    pub status: i32,
    pub source_kind: u16,
    pub flags: u16,
    pub source_id: u32,
    pub value0: u64,
    pub value1: u64,
}

/// 16-byte Cross-Core / Cross-Privilege Wire Header (`ak_msg_hdr_t`).
#[repr(C)]
#[derive(Copy, Clone, Debug, Eq, PartialEq, Default)]
pub struct AkMsgHdr {
    pub magic: u16,
    pub version: u8,
    pub kind: u8,
    pub src_domain: u8,
    pub dst_domain: u8,
    pub opcode: u16,
    pub seq: u32,
    pub payload_len: u16,
    pub crc16: u16,
}

impl AkMsgHdr {
    #[inline]
    pub const fn is_valid(&self) -> bool {
        self.magic == AK_MSG_MAGIC && self.version == AK_ABI_VERSION
    }
}

/// 32-byte Unified Kernel Trace Event (`ak_trace_event_t`).
#[repr(C)]
#[derive(Copy, Clone, Debug, Eq, PartialEq, Default)]
pub struct AkTraceEvent {
    pub timestamp_ns: u64,
    pub kind: u16,
    pub cpu_id: u16,
    pub from_id: u32,
    pub to_id: u32,
    pub status: i32,
    pub detail: u64,
}

/// 48-byte Kernel-Auto Programmable Hook Context (`ak_hook_ctx_t`).
#[repr(C)]
#[derive(Copy, Clone, Debug, Eq, PartialEq, Default)]
pub struct AkHookCtx {
    pub point: u32,
    pub fuel_budget: u32,
    pub fuel_used: u32,
    pub decision: i32,
    pub override_val: i64,
    pub arg0: u64,
    pub arg1: u64,
    pub arg2: u64,
}

// Compile-time ABI size locks matching kernel/core/include/autokernel/*.h
const _: () = assert!(size_of::<AkCap>() == 8);
const _: () = assert!(size_of::<AkSqe>() == 32);
const _: () = assert!(size_of::<AkCqe>() == 32);
const _: () = assert!(size_of::<AkMsgHdr>() == 16);
const _: () = assert!(size_of::<AkTraceEvent>() == 32);
const _: () = assert!(size_of::<AkHookCtx>() == 48);

/// 54-bit hardware counter wrap comparison (exact mirror of `ak_clock54_reached`).
#[inline]
pub const fn clock54_reached(now: u64, target: u64) -> bool {
    (now.wrapping_sub(target) & AK_CLOCK54_MASK) < AK_CLOCK54_HALF
}

#[inline]
pub const fn clock54_elapsed(now: u64, start: u64) -> u64 {
    now.wrapping_sub(start) & AK_CLOCK54_MASK
}

/// Base-4096 exact division for 54-bit elapsed counts without 64-bit div runtime.
pub const fn clock54_periods(elapsed: u64, quantum: u32) -> (u64, u32) {
    let mut q: u64 = 0;
    let mut r: u32 = 0;
    let mut shift: i32 = 48;
    while shift >= 0 {
        let chunk = (r << 12) | (((elapsed >> (shift as u32)) & 0xfff) as u32);
        let digit = chunk / quantum;
        r = chunk - digit * quantum;
        q = (q << 12) | (digit as u64);
        shift -= 12;
    }
    (q, r)
}

#[inline]
pub const fn tick16_reached(now: u16, deadline: u16) -> bool {
    now.wrapping_sub(deadline) < 32768
}

#[inline]
pub const fn ns_reached(now: u64, deadline: u64) -> bool {
    if deadline == AK_DEADLINE_NONE {
        return false;
    }
    now.wrapping_sub(deadline) < (1u64 << 63)
}

pub fn crc16_ccitt(data: &[u8]) -> u16 {
    let mut crc: u16 = 0xffff;
    for &byte in data {
        crc ^= (byte as u16) << 8;
        for _ in 0..8 {
            if (crc & 0x8000) != 0 {
                crc = (crc << 1) ^ 0x1021;
            } else {
                crc <<= 1;
            }
        }
    }
    crc
}

/// Zero-heap power-of-two Completion Ring mirroring `ak_cring_t`.
pub struct CompletionRing<const N: usize> {
    entries: [AkCqe; N],
    head: u32,
    tail: u32,
    dropped: u32,
}

impl<const N: usize> CompletionRing<N> {
    pub const fn new() -> Self {
        assert!(N >= 2 && (N & (N - 1)) == 0, "N must be a power of two >= 2");
        Self {
            entries: [AkCqe {
                user_tag: 0,
                status: 0,
                source_kind: 0,
                flags: 0,
                source_id: 0,
                value0: 0,
                value1: 0,
            }; N],
            head: 0,
            tail: 0,
            dropped: 0,
        }
    }

    #[inline]
    pub const fn len(&self) -> u32 {
        self.tail.wrapping_sub(self.head)
    }

    #[inline]
    pub const fn dropped(&self) -> u32 {
        self.dropped
    }

    pub fn push(&mut self, cqe: AkCqe) -> Result<(), AkStatus> {
        if (self.len() as usize) >= N {
            self.dropped = self.dropped.wrapping_add(1);
            return Err(AkStatus::Full);
        }
        let idx = (self.tail as usize) & (N - 1);
        self.entries[idx] = cqe;
        self.tail = self.tail.wrapping_add(1);
        Ok(())
    }

    pub fn pop(&mut self) -> Result<AkCqe, AkStatus> {
        if self.len() == 0 {
            return Err(AkStatus::Again);
        }
        let idx = (self.head as usize) & (N - 1);
        let item = self.entries[idx];
        self.head = self.head.wrapping_add(1);
        Ok(item)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn abi_struct_sizes_match_c_headers() {
        assert_eq!(size_of::<AkCap>(), 8);
        assert_eq!(size_of::<AkSqe>(), 32);
        assert_eq!(size_of::<AkCqe>(), 32);
        assert_eq!(size_of::<AkMsgHdr>(), 16);
        assert_eq!(size_of::<AkTraceEvent>(), 32);
        assert_eq!(size_of::<AkHookCtx>(), 48);
    }

    #[test]
    fn capability_attenuation_and_grant_rule() {
        let parent = AkCap::new(2, 5, AkObjKind::Ring, 1, rights::READ | rights::WRITE | rights::GRANT);
        assert!(parent.is_valid());
        let ro = parent.derive(rights::READ);
        assert!(ro.has_rights(rights::READ));
        assert!(!ro.has_rights(rights::WRITE));
        assert!(!ro.derive(rights::READ).is_valid());
    }

    #[test]
    fn wrap_safe_clock54_and_tick16_and_ns() {
        let origin = (1u64 << 54) - 5000;
        let after = (origin + 12345) & AK_CLOCK54_MASK;
        assert!(clock54_reached(after, origin));
        assert!(!clock54_reached(origin, after));
        assert_eq!(clock54_periods(clock54_elapsed(after, origin), 1000), (12, 345));

        assert!(tick16_reached(2, 65534));
        assert!(!tick16_reached(65534, 2));

        assert!(!ns_reached(1000, 2500));
        assert!(ns_reached(2500, 2500));
        assert!(!ns_reached(999_999, AK_DEADLINE_NONE));
    }

    #[test]
    fn completion_ring_wrap_and_overflow() {
        let mut ring: CompletionRing<4> = CompletionRing::new();
        for i in 0..4u32 {
            ring.push(AkCqe { user_tag: 100 + i, value0: (i as u64) * 10, ..Default::default() })
                .unwrap();
        }
        assert_eq!(ring.push(AkCqe::default()), Err(AkStatus::Full));
        assert_eq!(ring.dropped(), 1);
        assert_eq!(ring.pop().unwrap().user_tag, 100);
        assert_eq!(ring.pop().unwrap().user_tag, 101);
        ring.push(AkCqe { user_tag: 200, ..Default::default() }).unwrap();
        assert_eq!(ring.pop().unwrap().user_tag, 102);
        assert_eq!(ring.pop().unwrap().user_tag, 103);
        assert_eq!(ring.pop().unwrap().user_tag, 200);
        assert_eq!(ring.pop(), Err(AkStatus::Again));
    }

    #[test]
    fn crc16_and_msg_header_validity() {
        let hdr = AkMsgHdr {
            magic: AK_MSG_MAGIC,
            version: AK_ABI_VERSION,
            kind: 2,
            src_domain: 1,
            dst_domain: 2,
            opcode: 0x0101,
            seq: 7,
            payload_len: 0,
            crc16: 0,
        };
        assert!(hdr.is_valid());
        assert_eq!(crc16_ccitt(b"123456789"), 0x29b1);
    }
}
