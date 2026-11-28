use skyline::hooks::InlineCtx;
use skyline::nn::ui2d::Pane;
use std::ptr;
use std::sync::atomic::{AtomicUsize, Ordering};

use sgpo_ui_cache_metadata::placement::{hud_placement, HudPart, Placement};

use crate::config::{MATCH_HUD_LAYOUT, P1_PARTS_PANE_NAME};
use crate::logger::trace;
use crate::skin::active_skin;
use crate::ui::find_pane_by_name;

const HUD_LAYOUT_PROBE_LIMIT: usize = 16;
const MIN_REASONABLE_POINTER: u64 = 0x10000;
const PANE_NAME_OFFSET: u64 = 0xb0;
const PANE_NAME_CAPACITY: usize = 25;
const ORIGINAL_PLAYER_MARKER_PANE_NAME: &[u8] = b"set_rep_01\0";

#[derive(Debug, Copy, Clone, Eq, PartialEq)]
pub(super) enum HudLayoutKind {
    MatchRoot,
    P1Parts,
    P1AltParts,
}

impl HudLayoutKind {
    pub(super) fn name(self) -> &'static str {
        match self {
            Self::MatchRoot => MATCH_HUD_LAYOUT,
            Self::P1Parts => "p1",
            Self::P1AltParts => "p1_2",
        }
    }

    pub(super) fn part(self) -> HudPart {
        match self {
            Self::MatchRoot => HudPart::MatchRoot,
            Self::P1Parts => HudPart::P1Parts,
            Self::P1AltParts => HudPart::P1AltParts,
        }
    }

    pub(super) fn overlay_config(self, training_mode: bool) -> Placement {
        hud_placement(self.part(), training_mode)
    }

    pub(super) fn is_match_root(self) -> bool {
        self == Self::MatchRoot
    }
}

#[derive(Debug, Copy, Clone)]
pub(super) struct CapturedHudLayout {
    pub(super) layout_data: u64,
    pub(super) kind: HudLayoutKind,
}

static HUD_KNOWN_LAYOUT_PROBE_COUNT: AtomicUsize = AtomicUsize::new(0);
static HUD_OTHER_LAYOUT_PROBE_COUNT: AtomicUsize = AtomicUsize::new(0);

pub(super) unsafe fn captured_layout(ctx: &InlineCtx) -> Option<CapturedHudLayout> {
    let layout_data = ctx.registers[0].x();
    let root = layout_root(layout_data)?;
    if !layout_data_has_relevant_panes(root) {
        return None;
    }

    let name_buffer = read_pane_name(root as u64)?;
    let name = pane_name_bytes(&name_buffer);
    log_captured_layout_probe(layout_data, name);

    match name {
        b"p1" => Some(CapturedHudLayout {
            layout_data,
            kind: HudLayoutKind::P1Parts,
        }),
        b"p1_2" => Some(CapturedHudLayout {
            layout_data,
            kind: HudLayoutKind::P1AltParts,
        }),
        b"info_melee" => Some(CapturedHudLayout {
            layout_data,
            kind: HudLayoutKind::MatchRoot,
        }),
        b"RootPane" if layout_data_looks_like_match_root(root) => Some(CapturedHudLayout {
            layout_data,
            kind: HudLayoutKind::MatchRoot,
        }),
        _ => None,
    }
}

// Borrow the pane from this layout's live tree. Layout::GetPaneByName would
// construct an owning game-heap wrapper that Rust's heap counter cannot see.
pub(super) unsafe fn find_pane_in_layout_data(
    layout_data: u64,
    pane_name: &'static [u8],
) -> Option<*mut Pane> {
    let pane = find_pane_by_name(layout_root(layout_data)?, pane_name);
    is_plausible_pointer(pane as u64).then_some(pane)
}

unsafe fn layout_root(layout_data: u64) -> Option<*mut Pane> {
    let layout_view = read_pointer_field(layout_data, 1)?;
    let layout_pane = read_pointer_field(layout_view, 3)?;
    Some(read_pointer_field(layout_pane, 0)? as *mut Pane)
}

unsafe fn contains(root: *mut Pane, name: &'static [u8]) -> bool {
    is_plausible_pointer(find_pane_by_name(root, name) as u64)
}

unsafe fn layout_data_looks_like_match_root(root: *mut Pane) -> bool {
    contains(root, P1_PARTS_PANE_NAME) && contains(root, active_skin().root_pane_name)
}

unsafe fn layout_data_has_relevant_panes(root: *mut Pane) -> bool {
    contains(root, active_skin().root_pane_name)
        || contains(root, P1_PARTS_PANE_NAME)
        || contains(root, ORIGINAL_PLAYER_MARKER_PANE_NAME)
}

unsafe fn read_pointer_field(base: u64, index: usize) -> Option<u64> {
    if !is_plausible_pointer(base) {
        return None;
    }

    let value = *((base as *const u64).add(index));
    is_plausible_pointer(value).then_some(value)
}

unsafe fn read_pane_name(ui2d_pane: u64) -> Option<[u8; PANE_NAME_CAPACITY]> {
    if !is_plausible_pointer(ui2d_pane) {
        return None;
    }

    let name_ptr = ui2d_pane.checked_add(PANE_NAME_OFFSET)? as *const u8;
    let mut name = [0; PANE_NAME_CAPACITY];
    ptr::copy_nonoverlapping(name_ptr, name.as_mut_ptr(), name.len());
    Some(name)
}

fn pane_name_bytes(name: &[u8; PANE_NAME_CAPACITY]) -> &[u8] {
    let len = name
        .iter()
        .position(|byte| *byte == 0)
        .unwrap_or(name.len());
    &name[..len]
}

fn is_plausible_pointer(value: u64) -> bool {
    value >= MIN_REASONABLE_POINTER && value & 0x7 == 0
}

fn log_captured_layout_probe(layout_data: u64, name: &[u8]) {
    let is_known_parts_layout = matches!(name, b"p1" | b"p1_2");
    let probe_index = if is_known_parts_layout {
        HUD_KNOWN_LAYOUT_PROBE_COUNT.fetch_add(1, Ordering::Relaxed)
    } else {
        HUD_OTHER_LAYOUT_PROBE_COUNT.fetch_add(1, Ordering::Relaxed)
    };

    if probe_index >= HUD_LAYOUT_PROBE_LIMIT {
        return;
    }

    trace!(
        "non-draw HUD observed layout probe {}: name='{}' layout data 0x{layout_data:x}",
        probe_index + 1,
        std::str::from_utf8(name).unwrap_or("<non-utf8>")
    );
}
