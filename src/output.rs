//! The height the game renders its HUD at: 1080p docked, 720p handheld. The textured skins have one atlas per
//! height, each scaled offline to the size it is drawn, so the active one follows the console's operation mode.
//!
//! The mode is asked at boot, at each match start and every `REFRESH_EVERY` scene updates, never per frame: the
//! call goes to the system. No lock and no allocation.

use std::sync::atomic::{AtomicU32, AtomicU8, Ordering};

use sgpo_ui_cache_metadata::crisp::Output;

/// Scene updates between refreshes: about two seconds, so docking or undocking mid-match is followed.
const REFRESH_EVERY: u32 = 120;

static DOCKED: AtomicU8 = AtomicU8::new(1);
static TICKS: AtomicU32 = AtomicU32::new(0);

pub(crate) fn refresh() {
    // SAFETY: a plain query of the console's operation mode.
    let mode = unsafe { skyline::nn::oe::GetOperationMode() };
    let docked = Output::from_operation_mode(mode) == Output::Docked;
    DOCKED.store(u8::from(docked), Ordering::Relaxed);
}

/// Once per scene update.
pub(crate) fn tick() {
    if TICKS.fetch_add(1, Ordering::Relaxed) % REFRESH_EVERY == REFRESH_EVERY - 1 {
        refresh();
    }
}

pub(crate) fn current() -> Output {
    if DOCKED.load(Ordering::Relaxed) != 0 {
        Output::Docked
    } else {
        Output::Handheld
    }
}
