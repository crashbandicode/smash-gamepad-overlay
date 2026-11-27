use sgpo_ui_cache_metadata::handoff::{Owner, BOARD_SLOTS};
use sgpo_ui_cache_metadata::{apply_skin_swap, publish_after_epoch, EpochPublish, SlotKind};
use skyline::nn::ui2d::Pane;
use std::cell::UnsafeCell;
use std::ptr;
use std::sync::atomic::{AtomicBool, Ordering};

use crate::input::ControllerViewState;
use crate::logger::trace;
use crate::pane_lifetime::{self, RoutineKind};
use crate::pane_utils::{cstr_bytes_to_str, pane_is_user_allocated, pane_name_matches};
use crate::skin::{active_skin, BuiltInSkin};
use crate::ui::find_pane_by_name;
use crate::visual::{
    hide_visual_skin_pane, hide_visual_skin_root, update_visual_skin_pane,
    update_visual_skin_root_with_config, validate_skin_size, VisualRenderError,
    MAX_RESOLVED_SKIN_ELEMENTS,
};

use super::capture::{find_pane_in_layout_data, CapturedHudLayout, HudLayoutKind};

const HUD_CACHE_SLOTS: usize = BOARD_SLOTS;

const _: () = assert!(
    sgpo_ui_cache_metadata::MAX_WATCHED_CHILDREN == crate::visual::MAX_RESOLVED_SKIN_ELEMENTS
);

#[derive(Debug, Copy, Clone)]
struct ResolvedHudSkin {
    layout_data: u64,
    layout_kind: HudLayoutKind,
    skin_name: &'static str,
    skin_root: *mut Pane,
    panes: [*mut Pane; MAX_RESOLVED_SKIN_ELEMENTS],
    pane_count: usize,
}

#[derive(Debug, Copy, Clone)]
#[expect(
    clippy::large_enum_variant,
    reason = "bounded static inline pointer storage intentionally avoids allocation in hooks"
)]
enum HudCache {
    Empty,
    Resolved(ResolvedHudSkin),
    Missing {
        layout_data: u64,
        layout_kind: HudLayoutKind,
        skin_name: &'static str,
    },
}

impl HudCache {
    fn cache_key(&self) -> Option<(u64, HudLayoutKind, &'static str)> {
        match *self {
            HudCache::Empty => None,
            HudCache::Resolved(resolved) => Some((
                resolved.layout_data,
                resolved.layout_kind,
                resolved.skin_name,
            )),
            HudCache::Missing {
                layout_data,
                layout_kind,
                skin_name,
            } => Some((layout_data, layout_kind, skin_name)),
        }
    }

    fn layout_kind(&self) -> Option<HudLayoutKind> {
        match *self {
            HudCache::Empty => None,
            HudCache::Resolved(resolved) => Some(resolved.layout_kind),
            HudCache::Missing { layout_kind, .. } => Some(layout_kind),
        }
    }
}

struct HudVisualRuntime {
    caches: [HudCache; HUD_CACHE_SLOTS],
}

struct HudVisualRuntimeCell(UnsafeCell<HudVisualRuntime>);

unsafe impl Sync for HudVisualRuntimeCell {}

/// The cache, for the one routine that owns the board. Nobody waits for it: a routine that finds the board
/// owned skips this call. What finalizers and resets left since the last owner is applied first.
fn own_runtime() -> Option<(Owner<'static>, &'static mut HudVisualRuntime)> {
    let owner = pane_lifetime::BOARD.try_own()?;
    // SAFETY: the owner flag gives this routine sole use of the cache until `owner` is dropped.
    let runtime = unsafe { &mut *HUD_VISUAL_RUNTIME.0.get() };
    runtime.apply_pending(&owner);
    Some((owner, runtime))
}

impl HudVisualRuntime {
    const fn new() -> Self {
        Self {
            caches: [HudCache::Empty; HUD_CACHE_SLOTS],
        }
    }

    /// Drop every cached entry. No pane is touched.
    fn clear(&mut self, owner: &Owner<'_>) {
        for slot in 0..HUD_CACHE_SLOTS {
            owner.clear(slot);
        }
        self.caches = [HudCache::Empty; HUD_CACHE_SLOTS];
    }

    /// Apply what happened while no routine owned the cache: a reset that found it owned, and the entries a
    /// finalizer marked. A marked entry is dropped whole and none of its panes is touched.
    fn apply_pending(&mut self, owner: &Owner<'_>) {
        if owner.take_reset() {
            self.clear(owner);
            return;
        }
        for slot in 0..HUD_CACHE_SLOTS {
            self.drop_if_retired(owner, slot);
        }
    }

    fn drop_if_retired(&mut self, owner: &Owner<'_>, slot: usize) -> bool {
        if !owner.slot_retired(slot) {
            return false;
        }
        self.set_slot(owner, slot, HudCache::Empty);
        true
    }

    /// Store a slot that holds no panes, and withdraw its addresses from the board.
    fn set_slot(&mut self, owner: &Owner<'_>, slot: usize, cache: HudCache) {
        debug_assert!(!matches!(cache, HudCache::Resolved(_)));
        owner.clear(slot);
        self.caches[slot] = cache;
    }

    /// Cache `resolved` in `slot` and publish its addresses. `epoch` was read before the panes were looked
    /// up; false, with the slot left empty, when a finalize began since then.
    fn set_resolved(
        &mut self,
        owner: &Owner<'_>,
        slot: usize,
        resolved: ResolvedHudSkin,
        epoch: u64,
    ) -> bool {
        let mut children = [0u64; MAX_RESOLVED_SKIN_ELEMENTS];
        for (child, pane) in children
            .iter_mut()
            .zip(resolved.panes[..resolved.pane_count].iter())
        {
            *child = *pane as u64;
        }
        if owner.publish(
            slot,
            resolved.skin_root as u64,
            &children[..resolved.pane_count],
            epoch,
        ) {
            remember_resolved(&resolved);
            self.caches[slot] = HudCache::Resolved(resolved);
            true
        } else {
            self.caches[slot] = HudCache::Empty;
            false
        }
    }

    fn publish_capture(
        &mut self,
        owner: &Owner<'_>,
        captured: CapturedHudLayout,
        skin: &'static BuiltInSkin,
        resolved: Result<ResolvedHudSkin, VisualRenderError>,
        epoch: u64,
        notes: &mut HudNotes,
    ) {
        if publish_after_epoch(epoch, pane_lifetime::retire_epoch()) == EpochPublish::Rejected {
            notes.push(HudNote::EpochRejected {
                layout_data: captured.layout_data,
            });
            return;
        }
        if captured.layout_data == 0 || self.has_cache_for(captured, skin) {
            return;
        }

        let Some(slot_index) = self.available_slot_index(captured.kind) else {
            notes.push(HudNote::CacheFull {
                layout_name: captured.kind.name(),
                layout_data: captured.layout_data,
            });
            return;
        };

        // A replaced slot's old panes are not the live owner of this callback.
        // Drop the addresses only. The previous instance may stay visible until
        // the game finalizes those panes.
        if matches!(self.caches[slot_index], HudCache::Resolved(_)) {
            self.set_slot(owner, slot_index, HudCache::Empty);
            notes.push(HudNote::ReplacedSlot);
        }

        match resolved {
            Ok(resolved) => {
                if self.set_resolved(owner, slot_index, resolved, epoch) {
                    notes.push(HudNote::Captured {
                        skin: skin.name,
                        layout_name: captured.kind.name(),
                        layout_data: captured.layout_data,
                    });
                } else {
                    notes.push(HudNote::EpochRejected {
                        layout_data: captured.layout_data,
                    });
                }
            }
            Err(error) => {
                self.set_slot(
                    owner,
                    slot_index,
                    HudCache::Missing {
                        layout_data: captured.layout_data,
                        layout_kind: captured.kind,
                        skin_name: skin.name,
                    },
                );
                notes.push(HudNote::CaptureMiss(error));
            }
        }
    }

    unsafe fn update(
        &mut self,
        owner: &Owner<'_>,
        state: &ControllerViewState,
        training_mode: bool,
        skin: &'static BuiltInSkin,
        notes: &mut HudNotes,
    ) -> bool {
        self.resolve_skin_swaps(owner, skin, notes);

        let mut updated_any = false;
        let prefer_match_root = self.has_valid_match_root(skin);

        for slot in 0..HUD_CACHE_SLOTS {
            let HudCache::Resolved(resolved) = self.caches[slot] else {
                continue;
            };

            if resolved.skin_name != skin.name {
                continue;
            }

            if !resolved.is_valid(skin) {
                notes.push(HudNote::InvalidDiscard);
                self.set_slot(owner, slot, HudCache::Empty);
                continue;
            }

            // A finalizer on another thread may have marked this entry since this routine took the cache.
            let mut epoch = pane_lifetime::retire_epoch();
            if self.drop_if_retired(owner, slot) {
                continue;
            }

            if prefer_match_root && !resolved.layout_kind.is_match_root() {
                hide_visual_skin_root(resolved.skin_root);
                continue;
            }

            update_visual_skin_root_with_config(
                resolved.skin_root,
                &resolved.layout_kind.overlay_config(training_mode),
                skin,
            );
            let mut retired = false;
            for (pane, element) in resolved.panes[..resolved.pane_count]
                .iter()
                .zip(skin.elements.iter())
            {
                let now = pane_lifetime::retire_epoch();
                if now != epoch {
                    epoch = now;
                    if self.drop_if_retired(owner, slot) {
                        retired = true;
                        break;
                    }
                }
                update_visual_skin_pane(*pane, element, state);
            }

            updated_any |= !retired;
        }

        updated_any
    }

    unsafe fn resolve_skin_swaps(
        &mut self,
        owner: &Owner<'_>,
        skin: &'static BuiltInSkin,
        notes: &mut HudNotes,
    ) {
        for slot in 0..HUD_CACHE_SLOTS {
            match self.caches[slot] {
                HudCache::Resolved(resolved) if resolved.skin_name != skin.name => {
                    let epoch = pane_lifetime::retire_epoch();
                    if self.drop_if_retired(owner, slot) {
                        continue;
                    }
                    let swap = apply_skin_swap(SlotKind::Resolved, || unsafe {
                        resolve_hud_skin_from_root(
                            CapturedHudLayout {
                                layout_data: resolved.layout_data,
                                kind: resolved.layout_kind,
                            },
                            skin,
                            resolved.skin_root,
                        )
                    });
                    match swap {
                        Ok(Ok(new_resolved)) => {
                            if self.drop_if_retired(owner, slot) {
                                continue;
                            }
                            // A finalize began during the lookup: keep the entry as it is and swap at the
                            // next call, rather than hide the old panes and then have the new ones refused.
                            if pane_lifetime::retire_epoch() != epoch {
                                continue;
                            }
                            hide_resolved_hud_panes(resolved);
                            if self.set_resolved(owner, slot, new_resolved, epoch) {
                                notes.push(HudNote::SkinSwap {
                                    layout_name: resolved.layout_kind.name(),
                                    previous: resolved.skin_name,
                                    next: skin.name,
                                });
                            } else {
                                notes.push(HudNote::EpochRejected {
                                    layout_data: resolved.layout_data,
                                });
                            }
                        }
                        Ok(Err(error)) => {
                            if matches!(error, VisualRenderError::UserAllocatedPane { .. }) {
                                self.set_slot(owner, slot, HudCache::Empty);
                            }
                            notes.push(HudNote::SwapMiss {
                                error,
                                previous: resolved.skin_name,
                                next: skin.name,
                            });
                        }
                        Err(_) => {
                            self.set_slot(owner, slot, HudCache::Empty);
                        }
                    }
                }
                HudCache::Missing {
                    layout_kind,
                    skin_name,
                    ..
                } if skin_name != skin.name => {
                    // The remembered layout handle is not a live owner on scene update.
                    let invalidated = apply_skin_swap(SlotKind::Missing, || ());
                    if invalidated.is_err() {
                        self.set_slot(owner, slot, HudCache::Empty);
                        notes.push(HudNote::MissingSwap {
                            layout_name: layout_kind.name(),
                            previous: skin_name,
                            next: skin.name,
                        });
                    }
                }
                _ => {}
            }
        }
    }

    fn has_cache_for(&self, captured: CapturedHudLayout, skin: &BuiltInSkin) -> bool {
        let request = (captured.layout_data, captured.kind, skin.name);
        self.caches.iter().any(|cache| {
            matches!(cache, HudCache::Resolved(_)) && cache.cache_key() == Some(request)
        })
    }

    fn has_valid_match_root(&self, skin: &BuiltInSkin) -> bool {
        self.caches.iter().any(|cache| match *cache {
            HudCache::Resolved(resolved) => {
                resolved.layout_kind.is_match_root() && resolved.is_valid(skin)
            }
            _ => false,
        })
    }

    fn available_slot_index(&self, layout_kind: HudLayoutKind) -> Option<usize> {
        if let Some(slot_index) = self
            .caches
            .iter()
            .position(|cache| cache.layout_kind() == Some(layout_kind))
        {
            return Some(slot_index);
        }

        if let Some(slot_index) = self
            .caches
            .iter()
            .position(|cache| matches!(cache, HudCache::Empty | HudCache::Missing { .. }))
        {
            return Some(slot_index);
        }

        layout_kind.is_match_root().then(|| {
            self.caches
                .iter()
                .position(|cache| match *cache {
                    HudCache::Resolved(resolved) => !resolved.layout_kind.is_match_root(),
                    _ => false,
                })
                .unwrap_or(0)
        })
    }
}

impl ResolvedHudSkin {
    fn new(
        layout_data: u64,
        layout_kind: HudLayoutKind,
        skin: &BuiltInSkin,
        skin_root: *mut Pane,
    ) -> Self {
        Self {
            layout_data,
            layout_kind,
            skin_name: skin.name,
            skin_root,
            panes: [ptr::null_mut(); MAX_RESOLVED_SKIN_ELEMENTS],
            pane_count: 0,
        }
    }

    fn push(&mut self, pane: *mut Pane) {
        self.panes[self.pane_count] = pane;
        self.pane_count += 1;
    }

    fn is_valid(&self, skin: &BuiltInSkin) -> bool {
        self.layout_data != 0
            && !self.skin_root.is_null()
            && self.skin_name == skin.name
            && matches!(
                self.layout_kind,
                HudLayoutKind::MatchRoot | HudLayoutKind::P1Parts | HudLayoutKind::P1AltParts
            )
            && self.pane_count == skin.elements.len()
            && self.panes[..self.pane_count]
                .iter()
                .all(|pane| !pane.is_null())
    }
}

static HUD_EPOCH_REJECT_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_REPLACED_SLOT_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_CAPTURE_MISS_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_INVALID_DISCARD_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_MISSING_SWAP_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_LAYOUT_PATCH_PROBE_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_CACHE_FULL_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_SKIN_SWAP_RESOLVED_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_SKIN_SWAP_MISS_LOGGED: AtomicBool = AtomicBool::new(false);
static HUD_VISUAL_RUNTIME: HudVisualRuntimeCell =
    HudVisualRuntimeCell(UnsafeCell::new(HudVisualRuntime::new()));

#[derive(Clone, Copy)]
enum HudNote {
    ReplacedSlot,
    Captured {
        skin: &'static str,
        layout_name: &'static str,
        layout_data: u64,
    },
    InvalidDiscard,
    SkinSwap {
        layout_name: &'static str,
        previous: &'static str,
        next: &'static str,
    },
    SwapMiss {
        error: VisualRenderError,
        previous: &'static str,
        next: &'static str,
    },
    MissingSwap {
        layout_name: &'static str,
        previous: &'static str,
        next: &'static str,
    },
    CacheFull {
        layout_name: &'static str,
        layout_data: u64,
    },
    EpochRejected {
        layout_data: u64,
    },
    CaptureMiss(VisualRenderError),
}

struct HudNotes {
    items: [Option<HudNote>; 8],
    len: usize,
}

impl HudNotes {
    fn new() -> Self {
        Self {
            items: [None; 8],
            len: 0,
        }
    }

    fn push(&mut self, note: HudNote) {
        if self.len < self.items.len() {
            self.items[self.len] = Some(note);
            self.len += 1;
        }
    }

    fn emit(self) {
        for note in self.items.into_iter().flatten() {
            match note {
                HudNote::ReplacedSlot => {
                    if !HUD_REPLACED_SLOT_LOGGED.swap(true, Ordering::Relaxed) {
                        trace(
                            "non-draw HUD path replaced a cached slot without hiding the previous panes; that instance may stay visible until pane finalize",
                        );
                    }
                }
                HudNote::Captured {
                    skin,
                    layout_name,
                    layout_data,
                } => {
                    trace!(
                        "non-draw HUD path captured skin '{skin}' from {layout_name} layout data 0x{layout_data:x}"
                    );
                }
                HudNote::InvalidDiscard => {
                    if !HUD_INVALID_DISCARD_LOGGED.swap(true, Ordering::Relaxed) {
                        trace(
                            "non-draw HUD path discarded a cached skin without hiding panes; that instance may stay visible until pane finalize",
                        );
                    }
                }
                HudNote::SkinSwap {
                    layout_name,
                    previous,
                    next,
                } => {
                    if !HUD_SKIN_SWAP_RESOLVED_LOGGED.swap(true, Ordering::Relaxed) {
                        trace!(
                            "non-draw HUD path swapped cached {layout_name} layout from skin '{previous}' to '{next}'"
                        );
                    }
                }
                HudNote::SwapMiss {
                    error,
                    previous,
                    next,
                } => log_skin_swap_miss(error, previous, next),
                HudNote::MissingSwap {
                    layout_name,
                    previous,
                    next,
                } => {
                    if !HUD_MISSING_SWAP_LOGGED.swap(true, Ordering::Relaxed) {
                        trace!(
                            "non-draw HUD path dropped missing {layout_name} cache for skin '{previous}'; waiting for a fresh set-info-alpha capture before resolving '{next}'"
                        );
                    }
                }
                HudNote::CacheFull {
                    layout_name,
                    layout_data,
                } => log_cache_full(layout_name, layout_data),
                HudNote::EpochRejected { layout_data } => {
                    if !HUD_EPOCH_REJECT_LOGGED.swap(true, Ordering::Relaxed) {
                        trace!(
                            "non-draw HUD path discarded an unpublished capture for layout data 0x{layout_data:x} because pane finalize started during resolve"
                        );
                    }
                }
                HudNote::CaptureMiss(error) => log_capture_miss(error),
            }
        }
    }
}

/// Drop the cache now, or leave the request for the routine that owns it.
fn drop_cache() {
    match own_runtime() {
        Some((owner, runtime)) => runtime.clear(&owner),
        None => pane_lifetime::BOARD.request_reset(),
    }
}

pub(super) fn discard_runtime() {
    drop_cache();
}

pub(super) fn reset_runtime(reason: &'static str) {
    drop_cache();
    pane_lifetime::note_match_reset(reason);
}

pub(super) unsafe fn capture_runtime(captured: CapturedHudLayout, skin: &'static BuiltInSkin) {
    if !pane_lifetime::begin_routine(RoutineKind::Capture) {
        pane_lifetime::flush_diagnostics(None);
        return;
    }
    // Another routine in the cache: this layout is captured at its next set-info-alpha call.
    let already_cached = match own_runtime() {
        Some((_owner, runtime)) => {
            !pane_lifetime::cache_access_enabled() || runtime.has_cache_for(captured, skin)
        }
        None => true,
    };
    if already_cached {
        pane_lifetime::flush_diagnostics(None);
        return;
    }

    let epoch = pane_lifetime::retire_epoch();
    let resolved = resolve_hud_skin(captured, skin);
    if resolved.is_err() {
        log_layout_patch_probe(captured.layout_data, captured.kind.name(), skin);
    }

    let mut notes = HudNotes::new();
    if let Some((owner, runtime)) = own_runtime() {
        if pane_lifetime::cache_access_enabled() {
            runtime.publish_capture(&owner, captured, skin, resolved, epoch, &mut notes);
        }
    }
    notes.emit();
    pane_lifetime::flush_diagnostics(None);
}

pub(super) unsafe fn update_runtime(
    state: &ControllerViewState,
    training_mode: bool,
    skin: &'static BuiltInSkin,
) -> bool {
    if !pane_lifetime::begin_routine(RoutineKind::Update) {
        pane_lifetime::flush_diagnostics(None);
        return false;
    }
    let mut notes = HudNotes::new();
    // Another routine in the cache: the panes keep this frame's state and are updated at the next call.
    let updated = match own_runtime() {
        Some((owner, runtime)) if pane_lifetime::cache_access_enabled() => {
            runtime.update(&owner, state, training_mode, skin, &mut notes)
        }
        _ => false,
    };
    notes.emit();
    pane_lifetime::flush_diagnostics(None);
    updated
}

fn remember_resolved(resolved: &ResolvedHudSkin) {
    let mut children = [0u64; MAX_RESOLVED_SKIN_ELEMENTS];
    for (slot, pane) in children
        .iter_mut()
        .zip(resolved.panes[..resolved.pane_count].iter())
    {
        *slot = *pane as u64;
    }
    pane_lifetime::remember_captured(
        resolved.skin_root as u64,
        0,
        &children[..resolved.pane_count],
        resolved.layout_data,
    );
}

unsafe fn reject_user_allocated(
    pane: *mut Pane,
    skin: &BuiltInSkin,
    pane_name: &'static [u8],
) -> Result<(), VisualRenderError> {
    if pane_is_user_allocated(pane) {
        Err(VisualRenderError::UserAllocatedPane {
            skin_name: skin.name,
            pane_name,
        })
    } else {
        Ok(())
    }
}

unsafe fn hide_resolved_hud_panes(resolved: ResolvedHudSkin) {
    for pane in &resolved.panes[..resolved.pane_count] {
        hide_visual_skin_pane(*pane);
    }
}

unsafe fn resolve_hud_skin(
    captured: CapturedHudLayout,
    skin: &'static BuiltInSkin,
) -> Result<ResolvedHudSkin, VisualRenderError> {
    validate_skin_size(skin)?;

    let skin_root = find_pane_in_layout_data(captured.layout_data, skin.root_pane_name).ok_or(
        VisualRenderError::MissingSkinPane {
            skin_name: skin.name,
            pane_name: skin.root_pane_name,
        },
    )?;
    reject_user_allocated(skin_root, skin, skin.root_pane_name)?;
    let mut resolved = ResolvedHudSkin::new(captured.layout_data, captured.kind, skin, skin_root);

    for element in skin.elements.iter().take(MAX_RESOLVED_SKIN_ELEMENTS) {
        let pane = find_pane_in_layout_data(captured.layout_data, element.pane_name).ok_or(
            VisualRenderError::MissingSkinPane {
                skin_name: skin.name,
                pane_name: element.pane_name,
            },
        )?;
        reject_user_allocated(pane, skin, element.pane_name)?;
        resolved.push(pane);
    }

    Ok(resolved)
}

unsafe fn resolve_hud_skin_from_root(
    captured: CapturedHudLayout,
    skin: &'static BuiltInSkin,
    skin_root: *mut Pane,
) -> Result<ResolvedHudSkin, VisualRenderError> {
    validate_skin_size(skin)?;

    if !pane_name_matches(skin_root, skin.root_pane_name) {
        return Err(VisualRenderError::MissingSkinPane {
            skin_name: skin.name,
            pane_name: skin.root_pane_name,
        });
    }
    reject_user_allocated(skin_root, skin, skin.root_pane_name)?;

    let mut resolved = ResolvedHudSkin::new(captured.layout_data, captured.kind, skin, skin_root);
    for element in skin.elements.iter().take(MAX_RESOLVED_SKIN_ELEMENTS) {
        let pane = find_pane_by_name(skin_root, element.pane_name);
        if pane.is_null() {
            return Err(VisualRenderError::MissingSkinPane {
                skin_name: skin.name,
                pane_name: element.pane_name,
            });
        }
        reject_user_allocated(pane, skin, element.pane_name)?;

        resolved.push(pane);
    }

    Ok(resolved)
}

fn log_capture_miss(error: VisualRenderError) {
    if HUD_CAPTURE_MISS_LOGGED.swap(true, Ordering::Relaxed) {
        return;
    }

    match error {
        VisualRenderError::MissingSkinPane {
            skin_name,
            pane_name,
        } => {
            let pane = cstr_bytes_to_str(pane_name);
            trace!(
                "non-draw HUD path could not find skin '{skin_name}' pane '{pane}'"
            );
            trace!(
                "skin/layout mismatch: active skin '{}' missing first pane '{pane}'; expected layout flavor: {}",
                active_skin().name, active_skin().expected_layout_flavor
            );
            trace(
                "regenerate and reinstall the layout with tools/sgpo_installer (README, Install)",
            );
        }
        VisualRenderError::UserAllocatedPane {
            skin_name,
            pane_name,
        } => {
            trace!(
                "non-draw HUD path refused user-allocated skin '{skin_name}' pane '{}'; engine finalize skips that flag",
                cstr_bytes_to_str(pane_name)
            );
        }
        VisualRenderError::SkinTooLarge {
            skin_name,
            element_count,
            max_elements,
        } => {
            trace!(
                "non-draw HUD path cannot use skin '{skin_name}' because it has {element_count} elements; max supported is {max_elements}"
            );
            trace("split the skin or raise MAX_RESOLVED_SKIN_ELEMENTS before activating it");
        }
    }
}

fn log_skin_swap_miss(
    error: VisualRenderError,
    previous_skin_name: &'static str,
    requested_skin_name: &'static str,
) {
    if HUD_SKIN_SWAP_MISS_LOGGED.swap(true, Ordering::Relaxed) {
        return;
    }

    match error {
        VisualRenderError::MissingSkinPane { pane_name, .. } => {
            trace!(
                "non-draw HUD path could not swap cached skin '{previous_skin_name}' to '{requested_skin_name}' because pane '{}' was missing; keeping previous skin cache",
                cstr_bytes_to_str(pane_name)
            );
        }
        VisualRenderError::UserAllocatedPane { pane_name, .. } => {
            trace!(
                "non-draw HUD path dropped cached skin '{previous_skin_name}' without hiding because pane '{}' is user-allocated",
                cstr_bytes_to_str(pane_name)
            );
        }
        VisualRenderError::SkinTooLarge {
            element_count,
            max_elements,
            ..
        } => {
            trace!(
                "non-draw HUD path could not swap cached skin '{previous_skin_name}' to '{requested_skin_name}' because it has {element_count} elements; max supported is {max_elements}"
            );
        }
    }
}

fn log_layout_patch_probe(layout_data: u64, layout_name: &str, skin: &BuiltInSkin) {
    if HUD_LAYOUT_PATCH_PROBE_LOGGED.swap(true, Ordering::Relaxed) {
        return;
    }

    let has_skin_root =
        unsafe { find_pane_in_layout_data(layout_data, skin.root_pane_name).is_some() };
    let has_a_marker =
        unsafe { find_pane_in_layout_data(layout_data, b"sgpo_pro_a_marker\0").is_some() };
    let has_original_marker =
        unsafe { find_pane_in_layout_data(layout_data, b"set_rep_01\0").is_some() };

    trace!(
        "non-draw HUD layout probe for {layout_name}: sgpo_root={has_skin_root} sgpo_pro_a_marker={has_a_marker} original_set_rep_01={has_original_marker}"
    );

    if has_original_marker && !has_skin_root {
        trace(
            "loaded P1 HUD parts layout has no SGPO panes; see the 'layout merge' line (ARCropolis is required), or install the installer's layout.arc for the RetroSpy skins",
        );
    }
}

fn log_cache_full(layout_name: &str, layout_data: u64) {
    if HUD_CACHE_FULL_LOGGED.swap(true, Ordering::Relaxed) {
        return;
    }

    trace!(
        "non-draw HUD path has no free cache slot for {layout_name} layout data 0x{layout_data:x}"
    );
}
