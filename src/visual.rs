//! Pane writes shared by the HUD cache: skin root placement, per-control updates and hiding.

use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};

use sgpo_ui_cache_metadata::crisp::{
    crisp_root, matrix34_from_nnsdk, snap_offset, Frame, Output, RootTransform,
};
use sgpo_ui_cache_metadata::placement::Placement;
use skyline::nn::ui2d::{Pane, PaneFlag};

use crate::input::ControllerViewState;
use crate::logger::trace;
use crate::skin::{BuiltInSkin, SkinElement};

pub(crate) const MAX_RESOLVED_SKIN_ELEMENTS: usize = 32;

#[derive(Debug, Copy, Clone)]
pub(crate) enum VisualRenderError {
    MissingSkinPane {
        skin_name: &'static str,
        pane_name: &'static [u8],
    },
    SkinTooLarge {
        skin_name: &'static str,
        element_count: usize,
        max_elements: usize,
    },
    UserAllocatedPane {
        skin_name: &'static str,
        pane_name: &'static [u8],
    },
}

pub(crate) fn validate_skin_size(skin: &BuiltInSkin) -> Result<(), VisualRenderError> {
    if skin.elements.len() > MAX_RESOLVED_SKIN_ELEMENTS {
        Err(VisualRenderError::SkinTooLarge {
            skin_name: skin.name,
            element_count: skin.elements.len(),
            max_elements: MAX_RESOLVED_SKIN_ELEMENTS,
        })
    } else {
        Ok(())
    }
}

/// Places the skin root. For a pixel-exact skin, returns a note when the placement is worth a log line.
pub(crate) unsafe fn update_visual_skin_root_with_config(
    pane: *mut Pane,
    config: &Placement,
    skin: &BuiltInSkin,
) -> Option<CrispRootNote> {
    let mut note = None;
    (*pane).set_visible(true);
    if skin.crisp {
        // One texel per screen pixel: scale exactly 1 on screen, on the pixel grid, wherever the HUD part sits.
        let parent = (*pane).parent;
        let frame = if parent.is_null() {
            None
        } else {
            Frame::from_matrix(&matrix34_from_nnsdk(&(*parent).global_matrix))
        };
        let root = match frame {
            Some(frame) => crisp_root(frame, config.x, config.y),
            None => RootTransform {
                x: config.x,
                y: config.y,
                scale_x: 1.0,
                scale_y: 1.0,
            },
        };
        (*pane).pos_x = root.x;
        (*pane).pos_y = root.y;
        (*pane).scale_x = root.scale_x;
        (*pane).scale_y = root.scale_y;
        note = note_crisp_root(skin, parent, frame, root);
    } else {
        (*pane).pos_x = config.x;
        (*pane).pos_y = config.y;
        (*pane).scale_x = config.scale * skin.root_scale;
        (*pane).scale_y = config.scale * skin.root_scale;
    }
    (*pane).pos_z = 0.0;
    (*pane).alpha = config.opacity;
    (*pane).global_alpha = config.opacity;
    (*pane).flags |= 1 << PaneFlag::IsGlobalMatrixDirty as u8;
    note
}

/// Lines `note_crisp_root` may write in one boot.
const CRISP_ROOT_LOG_LIMIT: u32 = 8;
/// Parents the chain walk follows at most.
const CRISP_CHAIN_LIMIT: usize = 16;

static CRISP_ROOT_LOGGED: AtomicU32 = AtomicU32::new(0);
/// What the last line reported: output height, then the parent frame's translation (f32 bits).
static CRISP_ROOT_LAST: [AtomicU32; 3] = [AtomicU32::new(0), AtomicU32::new(0), AtomicU32::new(0)];
static CRISP_ROOT_NO_PARENT: AtomicBool = AtomicBool::new(false);

/// The parent's frame worked out from the panes' own positions and scales up the parent chain, as a check on
/// the global matrix the root transform is computed from.
unsafe fn chain_frame(mut pane: *mut Pane) -> Frame {
    let mut frame = Frame {
        tx: 0.0,
        ty: 0.0,
        sx: 1.0,
        sy: 1.0,
    };
    for _ in 0..CRISP_CHAIN_LIMIT {
        if pane.is_null() {
            break;
        }
        frame.tx = (*pane).pos_x + (*pane).scale_x * frame.tx;
        frame.ty = (*pane).pos_y + (*pane).scale_y * frame.ty;
        frame.sx *= (*pane).scale_x;
        frame.sy *= (*pane).scale_y;
        pane = (*pane).parent;
    }
    frame
}

/// The numbers one pixel-exact placement was computed from, for the log.
#[derive(Debug, Copy, Clone)]
pub(crate) struct CrispRootNote {
    skin: &'static str,
    output: Output,
    parent: Option<Frame>,
    chain: Frame,
    root: RootTransform,
}

impl CrispRootNote {
    /// Written by the caller once it has left the HUD runtime's guard.
    pub(crate) fn log(&self) {
        let (chain, root) = (self.chain, self.root);
        let parent = match self.parent {
            Some(f) => format!("t=({},{}) s=({},{})", f.tx, f.ty, f.sx, f.sy),
            None => String::from("none"),
        };
        trace(&format!(
            "crisp root: skin={} output={} parent {parent} chain t=({},{}) s=({},{}) local=({},{}) scale=({},{})",
            self.skin,
            self.output.height(),
            chain.tx,
            chain.ty,
            chain.sx,
            chain.sy,
            root.x,
            root.y,
            root.scale_x,
            root.scale_y
        ));
    }
}

/// A note when a pixel-exact skin is first placed, and again when the output height or the HUD part's position
/// changes (at most `CRISP_ROOT_LOG_LIMIT` a boot). A parent whose matrix the game has not computed yet is
/// reported once.
unsafe fn note_crisp_root(
    skin: &BuiltInSkin,
    parent: *mut Pane,
    frame: Option<Frame>,
    root: RootTransform,
) -> Option<CrispRootNote> {
    if CRISP_ROOT_LOGGED.load(Ordering::Relaxed) >= CRISP_ROOT_LOG_LIMIT {
        return None;
    }
    let output = crate::output::current();
    let last = |index: usize| CRISP_ROOT_LAST[index].load(Ordering::Relaxed);
    let same = |index: usize, now: f32| (now - f32::from_bits(last(index))).abs() < 0.5;
    match frame {
        Some(f) if last(0) == output.height() && same(1, f.tx) && same(2, f.ty) => return None,
        Some(f) => {
            CRISP_ROOT_LAST[0].store(output.height(), Ordering::Relaxed);
            CRISP_ROOT_LAST[1].store(f.tx.to_bits(), Ordering::Relaxed);
            CRISP_ROOT_LAST[2].store(f.ty.to_bits(), Ordering::Relaxed);
        }
        None if CRISP_ROOT_NO_PARENT.swap(true, Ordering::Relaxed) => return None,
        None => {}
    }
    CRISP_ROOT_LOGGED.fetch_add(1, Ordering::Relaxed);
    Some(CrispRootNote {
        skin: skin.name,
        output,
        parent: frame,
        chain: chain_frame(parent),
        root,
    })
}

pub(crate) unsafe fn hide_visual_skin_root(pane: *mut Pane) {
    if pane.is_null() {
        return;
    }

    (*pane).alpha = 0;
    (*pane).global_alpha = 0;
    (*pane).set_visible(false);
    (*pane).flags |= 1 << PaneFlag::IsGlobalMatrixDirty as u8;
}

pub(crate) unsafe fn hide_visual_skin_pane(pane: *mut Pane) {
    if pane.is_null() {
        return;
    }

    (*pane).alpha = 0;
    (*pane).global_alpha = 0;
    (*pane).set_visible(false);
    (*pane).flags |= 1 << PaneFlag::IsGlobalMatrixDirty as u8;
}

/// `snap` is the output height of a pixel-exact skin: its stick caps then move in whole output pixels.
pub(crate) unsafe fn update_visual_skin_pane(
    pane: *mut Pane,
    element: &SkinElement,
    state: &ControllerViewState,
    snap: Option<Output>,
) {
    let value = state.control_value(element.control_id);
    let visible = if value.pressed {
        element.pressed_visible
    } else {
        element.released_visible
    };
    let alpha = if value.pressed {
        interpolate_alpha(element.released_alpha, element.pressed_alpha, value.analog)
    } else {
        element.released_alpha
    };
    let element_scale = if value.pressed {
        interpolate_scale(element.released_scale, element.pressed_scale, value.analog)
    } else {
        element.released_scale
    };
    let (stick_x, stick_y) = state
        .stick_position(element.control_id)
        .zip(element.stick_movement)
        .map(|((x, y), movement)| (x * movement.x, y * movement.y))
        .map(|(x, y)| match snap {
            Some(output) => (snap_offset(x, output), snap_offset(y, output)),
            None => (x, y),
        })
        .unwrap_or((0.0, 0.0));

    (*pane).set_visible(visible);
    (*pane).pos_x = element.base_x + stick_x;
    (*pane).pos_y = element.base_y + stick_y;
    (*pane).pos_z = 0.0;
    (*pane).scale_x = element_scale;
    (*pane).scale_y = element_scale;
    (*pane).size_x = element.size_x;
    (*pane).size_y = element.size_y;
    (*pane).alpha = alpha;
    (*pane).global_alpha = alpha;
    (*pane).flags |= 1 << PaneFlag::IsGlobalMatrixDirty as u8;
}

fn interpolate_alpha(released_alpha: u8, pressed_alpha: u8, analog: f32) -> u8 {
    let analog = analog.clamp(0.0, 1.0);
    (released_alpha as f32 + (pressed_alpha as f32 - released_alpha as f32) * analog)
        .clamp(0.0, 255.0) as u8
}

fn interpolate_scale(released_scale: f32, pressed_scale: f32, analog: f32) -> f32 {
    let analog = analog.clamp(0.0, 1.0);
    released_scale + (pressed_scale - released_scale) * analog
}
