//! Whether the CPU pilot is driving Player 1, asked on every poll.
//!
//! `libssbu_cpu_pilot.nro` exports `ssbu_cpu_pilot_state_v1` (ssbu-cpu-pilot `src/runtime.rs`,
//! "Exports"). Its `armed_level` is 0 while Player 1 is the player and the CPU level while the
//! pilot drives Player 1; the pilot stores it with atomics when it arms, on every frame it plays
//! and when it releases, so the call takes no lock. Nothing of the answer is kept here: only the
//! export's address, once `nn::ro::LookupSymbol` has found it.

use std::sync::atomic::{AtomicU32, AtomicUsize, Ordering};

use sgpo_final_input::PilotAnswer;
use skyline::nn::ro::LookupSymbol;

use crate::logger::trace;

/// C ABI of `ssbu_cpu_pilot_state_v1`. `last_input` is 8-byte aligned.
#[repr(C)]
struct PilotStateV1 {
    abi_version: u32,
    #[allow(dead_code)]
    settings: u32,
    armed_level: u8,
    _reserved: [u8; 7],
    #[allow(dead_code)]
    last_input: u64,
}

const _: () = assert!(core::mem::size_of::<PilotStateV1>() == 24);

type PilotStateFn = unsafe extern "C" fn(*mut PilotStateV1) -> bool;

/// How many polls pass between two lookups while the export is not found (about four seconds).
const LOOKUP_EVERY_POLLS: u32 = 512;

static PILOT_STATE_FN: AtomicUsize = AtomicUsize::new(0);
static PILOT_LOOKUP_WAIT: AtomicU32 = AtomicU32::new(0);

/// The pilot's answer for this poll. Without the pilot's plugin: `PilotAnswer::NONE`.
pub(crate) unsafe fn answer() -> PilotAnswer {
    let Some(state_fn) = pilot_state_fn() else {
        return PilotAnswer::NONE;
    };
    let mut state = PilotStateV1 {
        abi_version: 0,
        settings: 0,
        armed_level: 0,
        _reserved: [0; 7],
        last_input: 0,
    };
    let answered = state_fn(&mut state);
    PilotAnswer {
        answered,
        abi_version: state.abi_version,
        armed_level: state.armed_level,
    }
}

/// Found once. A miss is looked up again every `LOOKUP_EVERY_POLLS` polls.
unsafe fn pilot_state_fn() -> Option<PilotStateFn> {
    let cached = PILOT_STATE_FN.load(Ordering::Acquire);
    if cached != 0 {
        return Some(core::mem::transmute::<usize, PilotStateFn>(cached));
    }
    let waiting = PILOT_LOOKUP_WAIT
        .fetch_update(Ordering::Relaxed, Ordering::Relaxed, |left| left.checked_sub(1))
        .is_ok();
    if waiting {
        return None;
    }
    PILOT_LOOKUP_WAIT.store(LOOKUP_EVERY_POLLS, Ordering::Relaxed);
    let mut address = 0usize;
    LookupSymbol(&mut address, c"ssbu_cpu_pilot_state_v1".as_ptr().cast());
    if address == 0 {
        return None;
    }
    PILOT_STATE_FN.store(address, Ordering::Release);
    trace("cpu pilot found: the game's final input is drawn only while it drives Player 1");
    Some(core::mem::transmute::<usize, PilotStateFn>(address))
}
