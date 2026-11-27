//! Pane::Finalize observer for the HUD pane cache.
//!
//! The inline hook reads `x0` as the address being finalized and does not
//! change registers. Eviction compares integers and does not load the pane.
//! Later scene-update code may still write panes that have not been
//! finalized. Only the eviction path is free of pane reads and writes.
//!
//! The finalizer itself does not allocate, format text, write the log or
//! wait: it only reads and writes atomics (`sgpo_ui_cache_metadata::handoff`).
//! Counters and the first retirements are logged from capture, scene update
//! and match reset.

use core::fmt;
use sgpo_ui_cache_metadata::handoff::{AtomicCoverage, RetireBoard, RetireNote, RetireNotes};
use skyline::hooks::{getRegionAddress, InlineCtx, Region};
use skyline::nn::os::GetCurrentThread;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};

use crate::config::{
    LAYOUT_FINALIZE_OFFSET, LAYOUT_FINALIZE_PROLOGUE, PANE_FINALIZE_OFFSET, PANE_FINALIZE_PROLOGUE,
};
use crate::logger::{trace, HexBytes};

const SUPPORTED_DISPLAY_VERSION: &str = "13.0.5";
const PROLOGUE_LEN: usize = 64;
const RING_CAP: usize = 4;

static HOOK_INSTALLED: AtomicBool = AtomicBool::new(false);
static CACHE_ACCESS: AtomicBool = AtomicBool::new(false);
static PANE_GUARD_OK: AtomicBool = AtomicBool::new(false);
static LAYOUT_GUARD_OK: AtomicBool = AtomicBool::new(false);
static CAPTURE_THREAD: AtomicU64 = AtomicU64::new(0);
static UPDATE_THREAD: AtomicU64 = AtomicU64::new(0);
static LAST_FINALIZER_THREAD: AtomicU64 = AtomicU64::new(0);
static THREAD_SWITCHES: AtomicU64 = AtomicU64::new(0);
static THREAD_SWITCHES_INTERVAL: AtomicU64 = AtomicU64::new(0);
static LAST_LAYOUT_ADDRESS: AtomicU64 = AtomicU64::new(0);
static PANE_FINALIZE_ENTRIES: AtomicU64 = AtomicU64::new(0);
static PANE_FINALIZE_INTERVAL: AtomicU64 = AtomicU64::new(0);
static LAYOUT_FINALIZE_ENTRIES: AtomicU64 = AtomicU64::new(0);
static LAYOUT_FINALIZE_INTERVAL: AtomicU64 = AtomicU64::new(0);
static MATCHING_EVICTIONS: AtomicU64 = AtomicU64::new(0);
static MATCHING_EVICTIONS_INTERVAL: AtomicU64 = AtomicU64::new(0);
static INACTIVE_LOGGED: AtomicBool = AtomicBool::new(false);
static CAPTURE_LOGGED: AtomicBool = AtomicBool::new(false);
static UPDATE_LOGGED: AtomicBool = AtomicBool::new(false);
static CAPTURE_SWITCH_LOGGED: AtomicBool = AtomicBool::new(false);
static UPDATE_SWITCH_LOGGED: AtomicBool = AtomicBool::new(false);
static OVERFLOW_LOGGED: AtomicBool = AtomicBool::new(false);

/// Which cached panes the routines may still use, and what the finalizer retired. Nobody waits on it.
pub(crate) static BOARD: RetireBoard = RetireBoard::new();
static COVERAGE: AtomicCoverage = AtomicCoverage::new();
static NOTES: RetireNotes<RING_CAP> = RetireNotes::new();

#[derive(Clone, Copy)]
pub(crate) enum RoutineKind {
    Capture,
    Update,
}

pub(crate) fn cache_access_enabled() -> bool {
    HOOK_INSTALLED.load(Ordering::Acquire) && CACHE_ACCESS.load(Ordering::Acquire)
}

pub(crate) fn retire_epoch() -> u64 {
    BOARD.epoch()
}

pub(crate) fn install_pane_finalize_observer(display_version: &str) -> bool {
    if display_version != SUPPORTED_DISPLAY_VERSION {
        trace!(
            "pane finalize observer not installed at .text+0x{PANE_FINALIZE_OFFSET:x}: display version {display_version} is not {SUPPORTED_DISPLAY_VERSION}"
        );
        return false;
    }

    if !guard_prologue(
        PANE_FINALIZE_OFFSET,
        &PANE_FINALIZE_PROLOGUE,
        "pane finalize",
    ) {
        return false;
    }

    let layout_guard = guard_prologue(
        LAYOUT_FINALIZE_OFFSET,
        &LAYOUT_FINALIZE_PROLOGUE,
        "layout finalize",
    );
    LAYOUT_GUARD_OK.store(layout_guard, Ordering::Release);
    if layout_guard {
        trace!(
            "layout finalize diagnostic observer guard matched 16 instructions at .text+0x{LAYOUT_FINALIZE_OFFSET:x}; counts only, no cache invalidation"
        );
        skyline::install_hooks!(observe_pane_finalize, observe_layout_finalize);
    } else {
        trace(
            "layout finalize diagnostic observer not installed; pane cache still uses the pane finalize guard",
        );
        skyline::install_hooks!(observe_pane_finalize);
    }

    PANE_GUARD_OK.store(true, Ordering::Release);
    HOOK_INSTALLED.store(true, Ordering::Release);
    CACHE_ACCESS.store(true, Ordering::Release);
    true
}

/// Fail closed when the finalize guard is inactive. Thread identity is recorded
/// and is not an access gate.
pub(crate) fn begin_routine(kind: RoutineKind) -> bool {
    if !cache_access_enabled() {
        log_inactive_once();
        return false;
    }
    note_routine_thread(kind);
    true
}

/// Pane finalizer entry. No logging, no allocation and no waiting on this path.
///
/// The board counts the finalize before it scans, so a capture that is still
/// resolving sees the count move and withdraws what it publishes.
pub(crate) fn on_pane_finalizing(retiring: u64) {
    let hud_slots = BOARD.retire(retiring);
    let thread = current_thread_token();
    PANE_FINALIZE_ENTRIES.fetch_add(1, Ordering::Relaxed);
    PANE_FINALIZE_INTERVAL.fetch_add(1, Ordering::Relaxed);
    note_thread_change(&LAST_FINALIZER_THREAD, thread);
    COVERAGE.note_finalize(retiring);
    if hud_slots > 0 {
        let slots = hud_slots as u64;
        MATCHING_EVICTIONS.fetch_add(slots, Ordering::Relaxed);
        MATCHING_EVICTIONS_INTERVAL.fetch_add(slots, Ordering::Relaxed);
        NOTES.push(RetireNote {
            address: retiring,
            slots: u32::try_from(hud_slots).unwrap_or(u32::MAX),
            thread,
        });
    }
}

/// Match start/end drops live cache metadata elsewhere. This log does not
/// clear the address watchlist, so captured identities stay until Finalize.
pub(crate) fn note_match_reset(reason: &'static str) {
    flush_diagnostics(Some(reason));
}

pub(crate) fn flush_diagnostics(reset_reason: Option<&'static str>) {
    let force = reset_reason.is_some();
    let pane_interval = if force {
        PANE_FINALIZE_INTERVAL.swap(0, Ordering::Relaxed)
    } else {
        PANE_FINALIZE_INTERVAL.load(Ordering::Relaxed)
    };
    let layout_interval = if force {
        LAYOUT_FINALIZE_INTERVAL.swap(0, Ordering::Relaxed)
    } else {
        LAYOUT_FINALIZE_INTERVAL.load(Ordering::Relaxed)
    };
    let eviction_interval = if force {
        MATCHING_EVICTIONS_INTERVAL.swap(0, Ordering::Relaxed)
    } else {
        MATCHING_EVICTIONS_INTERVAL.load(Ordering::Relaxed)
    };
    let switch_interval = if force {
        THREAD_SWITCHES_INTERVAL.swap(0, Ordering::Relaxed)
    } else {
        THREAD_SWITCHES_INTERVAL.load(Ordering::Relaxed)
    };

    let log_overflow = COVERAGE.overflowed() && !OVERFLOW_LOGGED.swap(true, Ordering::Relaxed);
    if !force && !NOTES.pending() && !log_overflow {
        return;
    }
    if let Some(reason) = reset_reason {
        trace!(
            "ui cache reset reason={reason} pane_finalize_interval={pane_interval} layout_finalize_interval={layout_interval} matching_evictions_interval={eviction_interval} thread_switches_interval={switch_interval} {}",
            Snapshot
        );
    } else {
        trace!(
            "ui cache diagnostic pane_finalize_interval={pane_interval} layout_finalize_interval={layout_interval} matching_evictions_interval={eviction_interval} thread_switches_interval={switch_interval} {}",
            Snapshot
        );
    }

    if log_overflow {
        trace(
            "ui cache coverage watch overflowed; do not treat captured-pane finalization as complete",
        );
    }
    while let Some(note) = NOTES.take() {
        trace!(
            "pane finalize retired cached ui addr=0x{:x} hud_slots={} thread=0x{:x}",
            note.address,
            note.slots,
            note.thread
        );
    }
    if force || log_overflow {
        trace_watch(&COVERAGE.summary());
    }
}

/// Called by the routine that owns the board, for the panes it has just cached.
pub(crate) fn remember_captured(root: u64, layout_root: u64, children: &[u64], owner_token: u64) {
    let _ = COVERAGE.note_capture(root, owner_token);
    let _ = COVERAGE.note_capture(layout_root, owner_token);
    for child in children {
        let _ = COVERAGE.note_capture(*child, owner_token);
    }
}

#[skyline::hook(offset = PANE_FINALIZE_OFFSET, inline)]
unsafe fn observe_pane_finalize(ctx: &InlineCtx) {
    let _in_hook = crate::hook_heap::enter();
    on_pane_finalizing(ctx.registers[0].x());
}

#[skyline::hook(offset = LAYOUT_FINALIZE_OFFSET, inline)]
unsafe fn observe_layout_finalize(ctx: &InlineCtx) {
    let _in_hook = crate::hook_heap::enter();
    LAYOUT_FINALIZE_ENTRIES.fetch_add(1, Ordering::Relaxed);
    LAYOUT_FINALIZE_INTERVAL.fetch_add(1, Ordering::Relaxed);
    LAST_LAYOUT_ADDRESS.store(ctx.registers[0].x(), Ordering::Relaxed);
}

/// The totals every diagnostic line ends with.
struct Snapshot;

impl fmt::Display for Snapshot {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_fmt(format_args!(
            "pane_finalize_total={} layout_finalize_total={} matching_evictions_total={} thread_switches={} capture_thread=0x{:x} update_thread=0x{:x} last_finalizer=0x{:x} last_layout=0x{:x} pane_guard={} layout_guard={} retire_epoch={} retired_while_owned={} busy_routines={} hook_heap_allocations={}",
            PANE_FINALIZE_ENTRIES.load(Ordering::Relaxed),
            LAYOUT_FINALIZE_ENTRIES.load(Ordering::Relaxed),
            MATCHING_EVICTIONS.load(Ordering::Relaxed),
            THREAD_SWITCHES.load(Ordering::Relaxed),
            CAPTURE_THREAD.load(Ordering::Relaxed),
            UPDATE_THREAD.load(Ordering::Relaxed),
            LAST_FINALIZER_THREAD.load(Ordering::Relaxed),
            LAST_LAYOUT_ADDRESS.load(Ordering::Relaxed),
            PANE_GUARD_OK.load(Ordering::Relaxed),
            LAYOUT_GUARD_OK.load(Ordering::Relaxed),
            BOARD.epoch(),
            BOARD.retired_while_owned(),
            BOARD.busy_routines(),
            crate::hook_heap::allocations()
        ))
    }
}

/// The captured addresses that were not finalized yet.
struct LiveSample<'a>(&'a sgpo_ui_cache_metadata::WatchSummary);

impl fmt::Display for LiveSample<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        for address in self.0.live_sample.iter().take(self.0.live_sample_len) {
            f.write_fmt(format_args!("0x{address:x} "))?;
        }
        Ok(())
    }
}

fn trace_watch(summary: &sgpo_ui_cache_metadata::WatchSummary) {
    let balanced = !summary.overflow && summary.live == 0;
    trace!(
        "ui cache coverage stored={} retired={} live={} alias_observations={} overflow={} watch_balanced={}",
        summary.stored,
        summary.retired_matches,
        summary.live,
        summary.alias_observations,
        summary.overflow,
        balanced
    );
    if summary.live_sample_len > 0 {
        trace!(
            "ui cache coverage live addresses not yet finalized: {}",
            LiveSample(summary)
        );
    }
}

fn note_routine_thread(kind: RoutineKind) {
    let thread = current_thread_token();
    if thread == 0 {
        return;
    }
    let (slot, first_logged, switch_logged) = match kind {
        RoutineKind::Capture => (&CAPTURE_THREAD, &CAPTURE_LOGGED, &CAPTURE_SWITCH_LOGGED),
        RoutineKind::Update => (&UPDATE_THREAD, &UPDATE_LOGGED, &UPDATE_SWITCH_LOGGED),
    };
    let previous = slot.swap(thread, Ordering::Relaxed);
    if previous == 0 {
        if !first_logged.swap(true, Ordering::Relaxed) {
            trace!("ui cache {} thread=0x{thread:x}", kind_name(kind));
        }
        return;
    }
    if previous != thread {
        note_switch_count();
        if !switch_logged.swap(true, Ordering::Relaxed) {
            trace!(
                "ui cache {} thread changed 0x{previous:x} -> 0x{thread:x}; cache access continues",
                kind_name(kind)
            );
        }
    }
}

fn note_thread_change(slot: &AtomicU64, thread: u64) {
    let previous = slot.swap(thread, Ordering::Relaxed);
    if previous != 0 && previous != thread {
        note_switch_count();
    }
}

fn note_switch_count() {
    THREAD_SWITCHES.fetch_add(1, Ordering::Relaxed);
    THREAD_SWITCHES_INTERVAL.fetch_add(1, Ordering::Relaxed);
}

fn log_inactive_once() {
    if !INACTIVE_LOGGED.swap(true, Ordering::Relaxed) {
        trace("ui pane cache inactive; cached visual panes will not be used");
    }
}

fn kind_name(kind: RoutineKind) -> &'static str {
    match kind {
        RoutineKind::Capture => "capture",
        RoutineKind::Update => "update",
    }
}

fn current_thread_token() -> u64 {
    unsafe { GetCurrentThread() as u64 }
}

fn guard_prologue(offset: usize, expected: &[u8; PROLOGUE_LEN], label: &str) -> bool {
    match read_installed_prologue(offset) {
        Ok(actual) if actual == *expected => {
            trace!(
                "{label} observer guard matched 16 instructions at .text+0x{offset:x}"
            );
            true
        }
        Ok(actual) => {
            trace!(
                "{label} observer guard failed at .text+0x{offset:x}; expected {}",
                HexBytes(expected)
            );
            trace!(
                "{label} observer prologue actual {}",
                HexBytes(&actual)
            );
            false
        }
        Err(reason) => {
            trace!(
                "{label} observer guard failed at .text+0x{offset:x}: {reason}"
            );
            false
        }
    }
}

pub(crate) fn read_installed_prologue(offset: usize) -> Result<[u8; PROLOGUE_LEN], &'static str> {
    let text = unsafe { getRegionAddress(Region::Text) } as usize;
    let rodata = unsafe { getRegionAddress(Region::Rodata) } as usize;
    if text == 0 || rodata == 0 {
        return Err("module region address is null");
    }
    let text_len = rodata
        .checked_sub(text)
        .ok_or("text region end is below its start")?;
    let end = offset
        .checked_add(PROLOGUE_LEN)
        .ok_or("prologue range overflows")?;
    if end > text_len {
        return Err("text region does not contain the prologue");
    }
    let src = text
        .checked_add(offset)
        .ok_or("prologue address overflows")?;
    let mut actual = [0u8; PROLOGUE_LEN];
    unsafe {
        std::ptr::copy_nonoverlapping(src as *const u8, actual.as_mut_ptr(), PROLOGUE_LEN);
    }
    Ok(actual)
}
