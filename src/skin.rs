use crate::input::{ControlId, ControllerFamily, ControllerSnapshot};
use crate::logger::trace;
use crate::skin_crisp::{
    GAMECUBE_1080, GAMECUBE_720, GAMECUBE_COMPACT_1080, GAMECUBE_COMPACT_720, SWITCH_PRO_1080,
    SWITCH_PRO_720, SWITCH_PRO_COMPACT_1080, SWITCH_PRO_COMPACT_720,
};
use sgpo_ui_cache_metadata::crisp::Output;
use std::fs;
use std::io;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};

use crate::config::SKIN_CONFIG_PATH;

const DEFAULT_SIMPLE_SKIN_INDEX: usize = 0;
const DEFAULT_SIMPLE_GAMECUBE_SKIN_INDEX: usize = 1;
const FALLBACK_SKIN_INDEX: usize = DEFAULT_SIMPLE_SKIN_INDEX;
const AUTO_ACTIVE_SKIN_NAME: &str = "auto";
static ACTIVE_SKIN_INDEX: AtomicUsize = AtomicUsize::new(FALLBACK_SKIN_INDEX);
static AUTO_SKIN_ENABLED: AtomicBool = AtomicBool::new(false);
static AUTO_SWITCH_SKIN_INDEX: AtomicUsize = AtomicUsize::new(DEFAULT_SIMPLE_SKIN_INDEX);
static AUTO_GAMECUBE_SKIN_INDEX: AtomicUsize = AtomicUsize::new(DEFAULT_SIMPLE_GAMECUBE_SKIN_INDEX);

#[derive(Debug, Copy, Clone)]
pub(crate) struct StickMovementRange {
    pub x: f32,
    pub y: f32,
}

#[derive(Debug, Copy, Clone)]
pub(crate) struct SkinElement {
    pub control_id: ControlId,
    /// True when the builder was given a source image name. Rendering does not load that file.
    pub has_asset_metadata: bool,
    pub pane_name: &'static [u8],
    pub base_x: f32,
    pub base_y: f32,
    pub size_x: f32,
    pub size_y: f32,
    pub released_alpha: u8,
    pub pressed_alpha: u8,
    pub released_scale: f32,
    pub pressed_scale: f32,
    pub released_visible: bool,
    pub pressed_visible: bool,
    pub stick_movement: Option<StickMovementRange>,
    /// While pressed, the element shows only with the control's travel in this range (from, below). Every
    /// travel is inside the default; an analog trigger's sprites share its travel between them.
    pub travel: (f32, f32),
}

#[derive(Debug, Copy, Clone)]
pub(crate) struct BuiltInSkin {
    pub name: &'static str,
    pub root_pane_name: &'static [u8],
    pub expected_layout_flavor: &'static str,
    pub root_scale: f32,
    pub elements: &'static [SkinElement],
    /// A textured skin whose atlas is scaled offline to the size it is drawn: its root is placed pixel-exactly at
    /// scale 1 (`sgpo_ui_cache_metadata::crisp`) and `root_scale` and the placement's scale are not applied.
    pub crisp: bool,
    /// The same skin's panes for 720p output (handheld), as an index into `BUILT_IN_SKINS`.
    pub handheld: Option<usize>,
    pub compact: Option<&'static BuiltInSkin>,
}

/// The skins a config may name. The 720p variants after them are chosen by output height, never by name.
const NAMED_SKINS: usize = 4;

static BUILT_IN_SKINS: [BuiltInSkin; 6] = [
    DEFAULT_SIMPLE_SKIN,
    DEFAULT_SIMPLE_GAMECUBE_SKIN,
    SWITCH_PRO_ALT_BUILTIN_SKIN,
    GAMECUBE_TRON_BUILTIN_SKIN,
    SWITCH_PRO_ALT_HANDHELD_SKIN,
    GAMECUBE_TRON_HANDHELD_SKIN,
];

pub(crate) fn active_skin() -> &'static BuiltInSkin {
    let index = ACTIVE_SKIN_INDEX.load(Ordering::Relaxed);
    let skin = BUILT_IN_SKINS
        .get(index)
        .unwrap_or(&BUILT_IN_SKINS[FALLBACK_SKIN_INDEX]);
    match (crate::output::current(), skin.handheld) {
        (Output::Handheld, Some(variant)) => &BUILT_IN_SKINS[variant],
        _ => skin,
    }
}

pub(crate) fn select_active_skin_for_snapshot(
    snapshot: Option<ControllerSnapshot>,
    reason: &str,
) -> &'static BuiltInSkin {
    if !AUTO_SKIN_ENABLED.load(Ordering::Relaxed) {
        return active_skin();
    }

    let Some(snapshot) = snapshot else {
        return active_skin();
    };

    let selected_index = match snapshot.controller_family() {
        ControllerFamily::Switch => AUTO_SWITCH_SKIN_INDEX.load(Ordering::Relaxed),
        ControllerFamily::GameCube => AUTO_GAMECUBE_SKIN_INDEX.load(Ordering::Relaxed),
    };

    store_active_skin_index(selected_index, "auto", reason);
    active_skin()
}

pub(crate) fn reload_active_skin_config(reason: &str) {
    match selected_skin_config() {
        SkinConfigSelection::Fixed {
            selected_index,
            source,
        } => {
            AUTO_SKIN_ENABLED.store(false, Ordering::Relaxed);
            store_active_skin_index(selected_index, source, reason);
        }
        SkinConfigSelection::Auto {
            switch_index,
            gamecube_index,
            source,
        } => {
            AUTO_SWITCH_SKIN_INDEX.store(switch_index, Ordering::Relaxed);
            AUTO_GAMECUBE_SKIN_INDEX.store(gamecube_index, Ordering::Relaxed);
            AUTO_SKIN_ENABLED.store(true, Ordering::Relaxed);
            store_active_skin_index(switch_index, source, reason);
            trace(&format!(
                "auto skin selection enabled from {source}: switch='{}' gamecube='{}' ({reason})",
                BUILT_IN_SKINS[switch_index].name, BUILT_IN_SKINS[gamecube_index].name
            ));
        }
    }
}

pub(crate) fn built_in_skin_count() -> usize {
    NAMED_SKINS
}

pub(crate) fn built_in_asset_metadata_count() -> usize {
    BUILT_IN_SKINS[..NAMED_SKINS]
        .iter()
        .flat_map(|skin| skin.elements.iter())
        .filter(|element| element.has_asset_metadata)
        .count()
}

enum SkinConfigSelection {
    Fixed {
        selected_index: usize,
        source: &'static str,
    },
    Auto {
        switch_index: usize,
        gamecube_index: usize,
        source: &'static str,
    },
}

fn selected_skin_config() -> SkinConfigSelection {
    let contents = match fs::read_to_string(SKIN_CONFIG_PATH) {
        Ok(contents) => contents,
        Err(error) if error.kind() == io::ErrorKind::NotFound => {
            return fixed_selection(FALLBACK_SKIN_INDEX, "missing config fallback");
        }
        Err(error) => {
            trace(&format!(
                "could not read skin config {SKIN_CONFIG_PATH}: {error}; using '{}'",
                BUILT_IN_SKINS[FALLBACK_SKIN_INDEX].name
            ));
            return fixed_selection(FALLBACK_SKIN_INDEX, "read-error fallback");
        }
    };

    let Some(active_skin_name) = json_string_field(&contents, "active_skin") else {
        trace(&format!(
            "skin config {SKIN_CONFIG_PATH} does not contain string field 'active_skin'; using '{}'",
            BUILT_IN_SKINS[FALLBACK_SKIN_INDEX].name
        ));
        return fixed_selection(FALLBACK_SKIN_INDEX, "invalid config fallback");
    };

    if active_skin_name
        .trim()
        .eq_ignore_ascii_case(AUTO_ACTIVE_SKIN_NAME)
    {
        return SkinConfigSelection::Auto {
            switch_index: configured_default_skin_index(
                &contents,
                "switch",
                DEFAULT_SIMPLE_SKIN_INDEX,
            ),
            gamecube_index: configured_default_skin_index(
                &contents,
                "gamecube",
                DEFAULT_SIMPLE_GAMECUBE_SKIN_INDEX,
            ),
            source: SKIN_CONFIG_PATH,
        };
    }

    match built_in_skin_index(&active_skin_name) {
        Some(index) => fixed_selection(index, SKIN_CONFIG_PATH),
        None => {
            trace(&format!(
                "skin config requested unknown skin '{active_skin_name}'; using '{}'",
                BUILT_IN_SKINS[FALLBACK_SKIN_INDEX].name
            ));
            fixed_selection(FALLBACK_SKIN_INDEX, "unknown-skin fallback")
        }
    }
}

fn fixed_selection(selected_index: usize, source: &'static str) -> SkinConfigSelection {
    SkinConfigSelection::Fixed {
        selected_index,
        source,
    }
}

fn configured_default_skin_index(contents: &str, field: &str, fallback_index: usize) -> usize {
    let Some(name) = json_string_field(contents, field) else {
        return fallback_index;
    };

    match built_in_skin_index(&name) {
        Some(index) => index,
        None => {
            trace(&format!(
                "skin config auto default '{field}' requested unknown skin '{name}'; using '{}'",
                BUILT_IN_SKINS[fallback_index].name
            ));
            fallback_index
        }
    }
}

fn store_active_skin_index(selected_index: usize, source: &'static str, reason: &str) {
    let previous_index = ACTIVE_SKIN_INDEX.swap(selected_index, Ordering::Relaxed);
    if previous_index != selected_index {
        trace(&format!(
            "active skin '{}' selected from {source} ({reason})",
            BUILT_IN_SKINS[selected_index].name
        ));
    }
}

fn built_in_skin_index(name: &str) -> Option<usize> {
    if name.trim().eq_ignore_ascii_case("minimal_debug") {
        return Some(DEFAULT_SIMPLE_SKIN_INDEX);
    }

    BUILT_IN_SKINS[..NAMED_SKINS]
        .iter()
        .position(|skin| skin.name.eq_ignore_ascii_case(name.trim()))
}

fn json_string_field(contents: &str, field: &str) -> Option<String> {
    let key = format!("\"{field}\"");
    let key_index = contents.find(&key)?;
    let after_key = &contents[key_index + key.len()..];
    let colon_index = after_key.find(':')?;
    let value = after_key[colon_index + 1..].trim_start();
    if !value.starts_with('"') {
        return None;
    }

    parse_json_string(value)
}

fn parse_json_string(value: &str) -> Option<String> {
    let mut output = String::new();
    let mut chars = value[1..].chars();

    while let Some(ch) = chars.next() {
        match ch {
            '"' => return Some(output),
            '\\' => {
                let escaped = chars.next()?;
                match escaped {
                    '"' | '\\' | '/' => output.push(escaped),
                    'n' => output.push('\n'),
                    'r' => output.push('\r'),
                    't' => output.push('\t'),
                    _ => return None,
                }
            }
            _ => output.push(ch),
        }
    }

    None
}

pub(crate) const DEFAULT_SIMPLE_SKIN: BuiltInSkin = BuiltInSkin {
    name: "default_simple",
    root_pane_name: b"sgpo_root\0",
    expected_layout_flavor:
        "default_simple sgpo_pro_* panes injected by tools/sgpo_installer",
    root_scale: 1.0,
    elements: &DEFAULT_SIMPLE_ELEMENTS,
    crisp: false,
    handheld: None,
    compact: None,
};

pub(crate) const DEFAULT_SIMPLE_GAMECUBE_SKIN: BuiltInSkin = BuiltInSkin {
    name: "default_simple_gamecube",
    root_pane_name: b"sgpo_root\0",
    expected_layout_flavor:
        "default_simple_gamecube sgpo_pro_* panes injected by tools/sgpo_installer",
    root_scale: 1.0,
    elements: &DEFAULT_SIMPLE_GAMECUBE_ELEMENTS,
    crisp: false,
    handheld: None,
    compact: None,
};

// The textured skins. Their tables are generated (`src/skin_crisp.rs`, `tools/crisp_skin.py`): the art v0.4.0
// drew, scaled offline to the pixels it is drawn at, one atlas per HUD size and output height.
pub(crate) const SWITCH_PRO_ALT_BUILTIN_SKIN: BuiltInSkin = BuiltInSkin {
    name: "switch_pro_alt_builtin",
    root_pane_name: b"sgpo_root\0",
    expected_layout_flavor: "switch_pro_alt_builtin sgpo_p10_* panes merged at load",
    root_scale: 1.0,
    elements: &SWITCH_PRO_1080,
    crisp: true,
    handheld: Some(4),
    compact: Some(&SWITCH_PRO_COMPACT_DOCKED_SKIN),
};

pub(crate) const GAMECUBE_TRON_BUILTIN_SKIN: BuiltInSkin = BuiltInSkin {
    name: "gamecube_tron_builtin",
    root_pane_name: b"sgpo_root\0",
    expected_layout_flavor: "gamecube_tron_builtin sgpo_g10_* panes merged at load",
    root_scale: 1.0,
    elements: &GAMECUBE_1080,
    crisp: true,
    handheld: Some(5),
    compact: Some(&GAMECUBE_COMPACT_DOCKED_SKIN),
};

pub(crate) const SWITCH_PRO_ALT_HANDHELD_SKIN: BuiltInSkin = BuiltInSkin {
    name: "switch_pro_alt_builtin@720",
    root_pane_name: b"sgpo_root\0",
    expected_layout_flavor: "switch_pro_alt_builtin sgpo_p72_* panes merged at load",
    root_scale: 1.0,
    elements: &SWITCH_PRO_720,
    crisp: true,
    handheld: None,
    compact: Some(&SWITCH_PRO_COMPACT_HANDHELD_SKIN),
};

pub(crate) const GAMECUBE_TRON_HANDHELD_SKIN: BuiltInSkin = BuiltInSkin {
    name: "gamecube_tron_builtin@720",
    root_pane_name: b"sgpo_root\0",
    expected_layout_flavor: "gamecube_tron_builtin sgpo_g72_* panes merged at load",
    root_scale: 1.0,
    elements: &GAMECUBE_720,
    crisp: true,
    handheld: None,
    compact: Some(&GAMECUBE_COMPACT_HANDHELD_SKIN),
};

const SWITCH_PRO_COMPACT_DOCKED_SKIN: BuiltInSkin = BuiltInSkin {
    name: "switch_pro_alt_builtin@compact",
    elements: &SWITCH_PRO_COMPACT_1080,
    expected_layout_flavor: "compact Switch 1080p sgpo_c10_* panes merged at load",
    root_pane_name: b"sgpo_root\0",
    root_scale: 1.0,
    crisp: true,
    handheld: None,
    compact: None,
};

const SWITCH_PRO_COMPACT_HANDHELD_SKIN: BuiltInSkin = BuiltInSkin {
    name: "switch_pro_alt_builtin@compact@720",
    elements: &SWITCH_PRO_COMPACT_720,
    expected_layout_flavor: "compact Switch 720p sgpo_c72_* panes merged at load",
    root_pane_name: b"sgpo_root\0",
    root_scale: 1.0,
    crisp: true,
    handheld: None,
    compact: None,
};

const GAMECUBE_COMPACT_DOCKED_SKIN: BuiltInSkin = BuiltInSkin {
    name: "gamecube_tron_builtin@compact",
    elements: &GAMECUBE_COMPACT_1080,
    expected_layout_flavor: "compact GameCube 1080p sgpo_s10_* panes merged at load",
    root_pane_name: b"sgpo_root\0",
    root_scale: 1.0,
    crisp: true,
    handheld: None,
    compact: None,
};

const GAMECUBE_COMPACT_HANDHELD_SKIN: BuiltInSkin = BuiltInSkin {
    name: "gamecube_tron_builtin@compact@720",
    elements: &GAMECUBE_COMPACT_720,
    expected_layout_flavor: "compact GameCube 720p sgpo_s72_* panes merged at load",
    root_pane_name: b"sgpo_root\0",
    root_scale: 1.0,
    crisp: true,
    handheld: None,
    compact: None,
};

// The 720p variants sit after the named skins, at the indices the docked skins point to, and no set has more
// panes than the HUD cache holds.
const _: () = assert!(
    matches!(SWITCH_PRO_ALT_BUILTIN_SKIN.handheld, Some(4))
        && matches!(GAMECUBE_TRON_BUILTIN_SKIN.handheld, Some(5))
        && SWITCH_PRO_1080.len() == SWITCH_PRO_720.len()
        && GAMECUBE_1080.len() == GAMECUBE_720.len()
        && SWITCH_PRO_COMPACT_1080.len() == SWITCH_PRO_1080.len()
        && SWITCH_PRO_COMPACT_720.len() == SWITCH_PRO_1080.len()
        && GAMECUBE_COMPACT_1080.len() == GAMECUBE_1080.len()
        && GAMECUBE_COMPACT_720.len() == GAMECUBE_1080.len()
        && SWITCH_PRO_1080.len() <= crate::visual::MAX_RESOLVED_SKIN_ELEMENTS
        && GAMECUBE_1080.len() <= crate::visual::MAX_RESOLVED_SKIN_ELEMENTS
);

const DEFAULT_SIMPLE_ELEMENTS: [SkinElement; 24] = [
    minimal_button(ControlId::ZL, b"sgpo_pro_lt\0", -145.0, 122.0, 54.0, 20.0),
    minimal_button(ControlId::L, b"sgpo_pro_lb\0", -145.0, 95.0, 54.0, 20.0),
    minimal_button(ControlId::ZR, b"sgpo_pro_rt\0", 65.0, 122.0, 54.0, 20.0),
    minimal_button(ControlId::R, b"sgpo_pro_rb\0", 65.0, 95.0, 54.0, 20.0),
    minimal_button(
        ControlId::Minus,
        b"sgpo_pro_minus\0",
        -38.0,
        45.0,
        20.0,
        20.0,
    ),
    minimal_button(ControlId::Plus, b"sgpo_pro_plus\0", 20.0, 45.0, 20.0, 20.0),
    minimal_button(ControlId::L3, b"sgpo_pro_l3\0", -68.0, -30.0, 18.0, 18.0),
    minimal_button(ControlId::R3, b"sgpo_pro_r3\0", 62.0, -100.0, 18.0, 18.0),
    minimal_static_marker(
        ControlId::LeftStickGate,
        b"sgpo_pro_ls_gate\0",
        -105.0,
        -30.0,
        58.0,
        58.0,
        60,
    ),
    minimal_stick_dot(
        ControlId::LeftStickDot,
        b"sgpo_pro_ls_dot\0",
        (-105.0, -30.0),
        (14.0, 14.0),
        (22.0, 22.0),
    ),
    minimal_static_marker(
        ControlId::RightStickGate,
        b"sgpo_pro_rs_gate\0",
        30.0,
        -100.0,
        58.0,
        58.0,
        60,
    ),
    minimal_stick_dot(
        ControlId::RightStickDot,
        b"sgpo_pro_rs_dot\0",
        (30.0, -100.0),
        (14.0, 14.0),
        (22.0, 22.0),
    ),
    minimal_button(
        ControlId::DpadUp,
        b"sgpo_pro_du\0",
        -105.0,
        -78.0,
        16.0,
        16.0,
    ),
    minimal_button(
        ControlId::DpadDown,
        b"sgpo_pro_dd\0",
        -105.0,
        -128.0,
        16.0,
        16.0,
    ),
    minimal_button(
        ControlId::DpadLeft,
        b"sgpo_pro_dl\0",
        -130.0,
        -103.0,
        16.0,
        16.0,
    ),
    minimal_button(
        ControlId::DpadRight,
        b"sgpo_pro_dr\0",
        -80.0,
        -103.0,
        16.0,
        16.0,
    ),
    minimal_button(
        ControlId::DpadUpLeft,
        b"sgpo_pro_dul\0",
        -130.0,
        -78.0,
        13.0,
        13.0,
    ),
    minimal_button(
        ControlId::DpadUpRight,
        b"sgpo_pro_dur\0",
        -80.0,
        -78.0,
        13.0,
        13.0,
    ),
    minimal_button(
        ControlId::DpadDownLeft,
        b"sgpo_pro_ddl\0",
        -130.0,
        -128.0,
        13.0,
        13.0,
    ),
    minimal_button(
        ControlId::DpadDownRight,
        b"sgpo_pro_ddr\0",
        -80.0,
        -128.0,
        13.0,
        13.0,
    ),
    minimal_button(ControlId::Y, b"sgpo_pro_btn_y\0", 15.0, -20.0, 24.0, 24.0),
    minimal_button(ControlId::X, b"sgpo_pro_btn_x\0", 45.0, 10.0, 24.0, 24.0),
    minimal_button(ControlId::B, b"sgpo_pro_btn_b\0", 45.0, -50.0, 24.0, 24.0),
    minimal_button(
        ControlId::A,
        b"sgpo_pro_a_marker\0",
        75.0,
        -20.0,
        28.0,
        28.0,
    ),
];

const DEFAULT_SIMPLE_GAMECUBE_ELEMENTS: [SkinElement; 16] = [
    minimal_button(
        ControlId::GcLTrigger,
        b"sgpo_pro_lt\0",
        -145.0,
        122.0,
        54.0,
        20.0,
    ),
    minimal_button(
        ControlId::GcRTrigger,
        b"sgpo_pro_rt\0",
        65.0,
        122.0,
        54.0,
        20.0,
    ),
    minimal_button(ControlId::ZR, b"sgpo_pro_rb\0", 65.0, 95.0, 54.0, 20.0),
    minimal_button(ControlId::Plus, b"sgpo_pro_plus\0", 20.0, 45.0, 20.0, 20.0),
    minimal_static_marker(
        ControlId::LeftStickGate,
        b"sgpo_pro_ls_gate\0",
        -105.0,
        -30.0,
        58.0,
        58.0,
        60,
    ),
    minimal_stick_dot(
        ControlId::LeftStickDot,
        b"sgpo_pro_ls_dot\0",
        (-105.0, -30.0),
        (14.0, 14.0),
        (22.0, 22.0),
    ),
    minimal_static_marker(
        ControlId::RightStickGate,
        b"sgpo_pro_rs_gate\0",
        30.0,
        -100.0,
        58.0,
        58.0,
        60,
    ),
    minimal_stick_dot(
        ControlId::RightStickDot,
        b"sgpo_pro_rs_dot\0",
        (30.0, -100.0),
        (14.0, 14.0),
        (22.0, 22.0),
    ),
    minimal_button(
        ControlId::DpadUp,
        b"sgpo_pro_du\0",
        -105.0,
        -78.0,
        16.0,
        16.0,
    ),
    minimal_button(
        ControlId::DpadDown,
        b"sgpo_pro_dd\0",
        -105.0,
        -128.0,
        16.0,
        16.0,
    ),
    minimal_button(
        ControlId::DpadLeft,
        b"sgpo_pro_dl\0",
        -130.0,
        -103.0,
        16.0,
        16.0,
    ),
    minimal_button(
        ControlId::DpadRight,
        b"sgpo_pro_dr\0",
        -80.0,
        -103.0,
        16.0,
        16.0,
    ),
    minimal_button(ControlId::Y, b"sgpo_pro_btn_y\0", 15.0, -20.0, 24.0, 24.0),
    minimal_button(ControlId::X, b"sgpo_pro_btn_x\0", 45.0, 10.0, 24.0, 24.0),
    minimal_button(ControlId::B, b"sgpo_pro_btn_b\0", 45.0, -50.0, 24.0, 24.0),
    minimal_button(
        ControlId::A,
        b"sgpo_pro_a_marker\0",
        75.0,
        -20.0,
        28.0,
        28.0,
    ),
];

// Defaults used by all SkinElement builders. Each builder applies struct-update
// syntax on top of this base so only the fields that differ from a neutral,
// fully visible, non-stick element need to be spelled out at the call site.
const BLANK_ELEMENT: SkinElement = SkinElement {
    control_id: ControlId::A,
    has_asset_metadata: false,
    pane_name: b"\0",
    base_x: 0.0,
    base_y: 0.0,
    size_x: 0.0,
    size_y: 0.0,
    released_alpha: 255,
    pressed_alpha: 255,
    released_scale: 1.0,
    pressed_scale: 1.0,
    released_visible: true,
    pressed_visible: true,
    stick_movement: None,
    travel: (0.0, 2.0),
};

const fn minimal_button(
    control_id: ControlId,
    pane_name: &'static [u8],
    base_x: f32,
    base_y: f32,
    size_x: f32,
    size_y: f32,
) -> SkinElement {
    SkinElement {
        control_id,
        pane_name,
        base_x,
        base_y,
        size_x,
        size_y,
        released_alpha: 70,
        pressed_scale: 1.22,
        ..BLANK_ELEMENT
    }
}

const fn minimal_static_marker(
    control_id: ControlId,
    pane_name: &'static [u8],
    base_x: f32,
    base_y: f32,
    size_x: f32,
    size_y: f32,
    alpha: u8,
) -> SkinElement {
    SkinElement {
        control_id,
        pane_name,
        base_x,
        base_y,
        size_x,
        size_y,
        released_alpha: alpha,
        pressed_alpha: alpha,
        ..BLANK_ELEMENT
    }
}

const fn minimal_stick_dot(
    control_id: ControlId,
    pane_name: &'static [u8],
    base: (f32, f32),
    size: (f32, f32),
    movement: (f32, f32),
) -> SkinElement {
    let (base_x, base_y) = base;
    let (size_x, size_y) = size;
    let (movement_x, movement_y) = movement;
    SkinElement {
        control_id,
        pane_name,
        base_x,
        base_y,
        size_x,
        size_y,
        released_alpha: 190,
        stick_movement: Some(StickMovementRange {
            x: movement_x,
            y: movement_y,
        }),
        ..BLANK_ELEMENT
    }
}

/// A textured skin's fixed picture (the pad itself), always shown.
pub(crate) const fn crisp_static(
    control_id: ControlId,
    pane_name: &'static [u8],
    base_x: f32,
    base_y: f32,
    size_x: f32,
    size_y: f32,
) -> SkinElement {
    SkinElement {
        control_id,
        has_asset_metadata: true,
        pane_name,
        base_x,
        base_y,
        size_x,
        size_y,
        ..BLANK_ELEMENT
    }
}

/// A textured skin's control in its pressed look, drawn over the pad only while pressed. Its scale stays 1 so
/// the texture is never resampled; an analog trigger fades in with its travel.
pub(crate) const fn crisp_button(
    control_id: ControlId,
    pane_name: &'static [u8],
    base_x: f32,
    base_y: f32,
    size_x: f32,
    size_y: f32,
) -> SkinElement {
    SkinElement {
        control_id,
        has_asset_metadata: true,
        pane_name,
        base_x,
        base_y,
        size_x,
        size_y,
        released_alpha: 0,
        released_visible: false,
        ..BLANK_ELEMENT
    }
}

/// A button's released look as a pane of its own, at the opacity v0.4.0 gave a released button; hidden while
/// the button is pressed. Used where that look cannot be part of the pad's picture.
pub(crate) const fn crisp_released(
    control_id: ControlId,
    pane_name: &'static [u8],
    base_x: f32,
    base_y: f32,
    size_x: f32,
    size_y: f32,
    alpha: u8,
) -> SkinElement {
    SkinElement {
        control_id,
        has_asset_metadata: true,
        pane_name,
        base_x,
        base_y,
        size_x,
        size_y,
        released_alpha: alpha,
        pressed_alpha: alpha,
        pressed_visible: false,
        ..BLANK_ELEMENT
    }
}

/// The pressed look of a button that has a `crisp_released` pane: shown only while pressed; an analog
/// trigger's opacity rises from the released one with its travel, as in v0.4.0.
pub(crate) const fn crisp_pressed(
    control_id: ControlId,
    pane_name: &'static [u8],
    base_x: f32,
    base_y: f32,
    size_x: f32,
    size_y: f32,
    alpha: u8,
) -> SkinElement {
    SkinElement {
        control_id,
        has_asset_metadata: true,
        pane_name,
        base_x,
        base_y,
        size_x,
        size_y,
        released_alpha: alpha,
        released_visible: false,
        ..BLANK_ELEMENT
    }
}

/// One of an analog trigger's pressed sprites: shown while the trigger is pressed with its travel inside
/// `travel` (from, below). Its opacity rises from the released one with the travel, as in v0.4.0.
pub(crate) const fn crisp_travel(
    control_id: ControlId,
    pane_name: &'static [u8],
    centre: (f32, f32),
    size: (f32, f32),
    alpha: u8,
    travel: (f32, f32),
) -> SkinElement {
    SkinElement {
        travel,
        ..crisp_pressed(control_id, pane_name, centre.0, centre.1, size.0, size.1, alpha)
    }
}

/// An analog trigger's released sprite: shown while released at the released opacity, and while pressed up
/// to travel `below`, its opacity rising with the travel.
pub(crate) const fn crisp_travel_released(
    control_id: ControlId,
    pane_name: &'static [u8],
    centre: (f32, f32),
    size: (f32, f32),
    alpha: u8,
    below: f32,
) -> SkinElement {
    SkinElement {
        released_alpha: alpha,
        travel: (0.0, below),
        ..crisp_static(control_id, pane_name, centre.0, centre.1, size.0, size.1)
    }
}

/// A textured skin's stick cap; `movement` is its travel at full tilt, in layout units.
pub(crate) const fn crisp_stick(
    control_id: ControlId,
    pane_name: &'static [u8],
    base: (f32, f32),
    size: (f32, f32),
    movement: (f32, f32),
) -> SkinElement {
    let (base_x, base_y) = base;
    let (size_x, size_y) = size;
    let (movement_x, movement_y) = movement;
    SkinElement {
        control_id,
        has_asset_metadata: true,
        pane_name,
        base_x,
        base_y,
        size_x,
        size_y,
        stick_movement: Some(StickMovementRange {
            x: movement_x,
            y: movement_y,
        }),
        ..BLANK_ELEMENT
    }
}
