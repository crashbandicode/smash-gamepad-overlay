//! Pixel-exact placement for the textured skins (pure maths, host-tested).
//!
//! The skins' atlases are scaled offline to the size they are drawn (`tools/crisp_skin.py`): one texel per screen
//! pixel, at 1080p docked and at 720p handheld. That only holds if the skin root's global scale is exactly 1 and
//! every pane edge lands on a pixel boundary. The layout space is 1920 x 1080 with its origin at the screen
//! centre, so a whole layout unit is a pixel boundary at 1080p and a multiple of 1.5 units is one at 720p. Each
//! set's pane edges are whole output pixels from the root (whole units docked, multiples of 1.5 handheld), so a
//! root whose global position is a multiple of 3 units is pixel-exact at both heights.
//!
//! Up to v0.4.0 the skins were 1280 x 968 and 884 x 308 textures drawn at 0.231 and 0.341 of their size through a
//! bilinear sampler with one mip level: 4.33 and 2.94 texels per pixel at 1080p. That was the blur.

/// Layout units between grid lines the skin root's global position snaps to: 3 pixels at 1080p, 2 at 720p.
pub const GRID: f32 = 3.0;

/// Whether an element is shown: by its released or its pressed visibility, and while pressed only with the
/// control's travel inside `window` (from, below). An analog trigger has one sprite per part of its travel;
/// every other element's window holds every travel.
pub fn travel_visible(
    window: (f32, f32),
    pressed: bool,
    travel: f32,
    released_visible: bool,
    pressed_visible: bool,
) -> bool {
    if pressed {
        pressed_visible && travel >= window.0 && travel < window.1
    } else {
        released_visible
    }
}

/// The height the game renders its HUD at.
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum Output {
    /// 1920 x 1080.
    Docked,
    /// 1280 x 720.
    Handheld,
}

impl Output {
    /// From `nn::oe::GetOperationMode()`: 1 is the console (docked) mode, 0 handheld.
    pub const fn from_operation_mode(mode: i32) -> Self {
        if mode == 1 {
            Output::Docked
        } else {
            Output::Handheld
        }
    }

    pub const fn height(self) -> u32 {
        match self {
            Output::Docked => 1080,
            Output::Handheld => 720,
        }
    }

    /// Layout units per output pixel.
    pub const fn pixel(self) -> f32 {
        match self {
            Output::Docked => 1.0,
            Output::Handheld => 1.5,
        }
    }
}

/// A pane's global frame: where its origin is and how much it scales its children, in layout units.
#[derive(Copy, Clone, Debug, PartialEq)]
pub struct Frame {
    pub tx: f32,
    pub ty: f32,
    pub sx: f32,
    pub sy: f32,
}

/// A pane's global matrix as the SDK declares it (`nn::util::MatrixT4x3fType` is `MatrixColumnMajor4x3fType`,
/// `f32 m[3][4]`): three rows of four, the translation in the last column.
pub type Matrix34 = [[f32; 4]; 3];

/// The same twelve floats as nnsdk-rs declares `Pane::global_matrix` (`[[f32; 3]; 4]`), in the SDK's shape.
pub fn matrix34_from_nnsdk(m: &[[f32; 3]; 4]) -> Matrix34 {
    let mut out = [[0.0; 4]; 3];
    for (k, value) in m.iter().flatten().enumerate() {
        out[k / 4][k % 4] = *value;
    }
    out
}

impl Frame {
    /// From a pane's global matrix. `None` for a rotated, sheared, mirrored or collapsed pane, and for a matrix
    /// the game has not computed yet: no root transform is pixel-exact under one.
    pub fn from_matrix(m: &Matrix34) -> Option<Frame> {
        let frame = Frame { tx: m[0][3], ty: m[1][3], sx: m[0][0], sy: m[1][1] };
        let finite = [frame.tx, frame.ty, frame.sx, frame.sy, m[0][1], m[1][0]].iter().all(|v| v.is_finite());
        let axis_aligned = m[0][1].abs() <= 1e-4 && m[1][0].abs() <= 1e-4;
        (finite && axis_aligned && frame.sx >= 0.05 && frame.sy >= 0.05).then_some(frame)
    }
}

/// The skin root's local position and scale.
#[derive(Copy, Clone, Debug, PartialEq)]
pub struct RootTransform {
    pub x: f32,
    pub y: f32,
    pub scale_x: f32,
    pub scale_y: f32,
}

fn snap(value: f32, step: f32) -> f32 {
    (value / step).round() * step
}

/// Where to put the skin root so its global scale is exactly 1 and its global position is on the grid, as near
/// as possible to the placement `(x, y)` in the parent's coordinates.
pub fn crisp_root(parent: Frame, x: f32, y: f32) -> RootTransform {
    let global_x = snap(parent.tx + parent.sx * x, GRID);
    let global_y = snap(parent.ty + parent.sy * y, GRID);
    RootTransform {
        x: (global_x - parent.tx) / parent.sx,
        y: (global_y - parent.ty) / parent.sy,
        scale_x: 1.0 / parent.sx,
        scale_y: 1.0 / parent.sy,
    }
}

/// A stick cap's offset from its rest position, moved to the nearest whole output pixel.
pub fn snap_offset(offset: f32, output: Output) -> f32 {
    snap(offset, output.pixel())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The three sprites of an analog trigger, as `tools/crisp_skin.py` writes them: (window, released
    /// visibility, pressed visibility) of the released, the middle and the pressed sprite.
    const TRIGGER: [((f32, f32), bool, bool); 3] = [
        ((0.0, 0.25), true, true),
        ((0.25, 0.75), false, true),
        ((0.75, 2.0), false, true),
    ];

    #[test]
    fn a_trigger_shows_exactly_one_of_its_sprites_at_every_travel() {
        let shown = |pressed: bool, travel: f32| TRIGGER.map(|(w, r, p)| travel_visible(w, pressed, travel, r, p));
        assert_eq!(shown(false, 0.0), [true, false, false]);
        assert_eq!(shown(false, 0.09), [true, false, false]);
        for count in 3201..=32767u32 {
            let travel = count as f32 / 32767.0;
            let want = if travel < 0.25 {
                [true, false, false]
            } else if travel < 0.75 {
                [false, true, false]
            } else {
                [false, false, true]
            };
            assert_eq!(shown(true, travel), want, "count {count}");
        }
    }

    #[test]
    fn an_element_without_a_window_follows_its_visibilities_only() {
        for travel in [0.0, 0.5, 1.0] {
            assert!(travel_visible((0.0, 2.0), true, travel, false, true));
            assert!(!travel_visible((0.0, 2.0), true, travel, true, false));
            assert!(travel_visible((0.0, 2.0), false, travel, true, false));
        }
    }

    fn on_grid(value: f32) -> bool {
        (value - snap(value, GRID)).abs() < 1e-3
    }

    #[test]
    fn root_lands_on_the_pixel_grid_at_scale_one() {
        let parents = [
            Frame { tx: -825.0, ty: -420.0, sx: 1.0, sy: 1.0 },
            Frame { tx: -251.37, ty: -419.5, sx: 1.0, sy: 1.0 },
            Frame { tx: -251.37, ty: -419.5, sx: 1.25, sy: 1.25 },
            Frame { tx: 13.2, ty: 77.7, sx: 0.8, sy: 0.9 },
            Frame { tx: 0.0, ty: 0.0, sx: 1.0, sy: 1.0 },
        ];
        let placements = [(315.0, -30.0), (760.0, 30.0), (160.0, -80.0), (605.0, -20.0), (760.0, -330.0)];
        for parent in parents {
            for (x, y) in placements {
                let root = crisp_root(parent, x, y);
                let (gx, gy) = (parent.tx + parent.sx * root.x, parent.ty + parent.sy * root.y);
                assert!(on_grid(gx) && on_grid(gy), "{parent:?} ({x}, {y}): global ({gx}, {gy})");
                assert!((parent.sx * root.scale_x - 1.0).abs() < 1e-6, "{parent:?}");
                assert!((parent.sy * root.scale_y - 1.0).abs() < 1e-6, "{parent:?}");
                // The snap moves the root by at most half a grid step on screen.
                assert!((gx - (parent.tx + parent.sx * x)).abs() <= GRID / 2.0 + 1e-3);
                assert!((gy - (parent.ty + parent.sy * y)).abs() <= GRID / 2.0 + 1e-3);
            }
        }
    }

    #[test]
    fn a_grid_position_is_a_whole_pixel_at_both_heights() {
        for step in -400..400 {
            let units = step as f32 * GRID;
            for output in [Output::Docked, Output::Handheld] {
                let pixels = units / output.pixel();
                assert_eq!(pixels, pixels.round(), "{units} units at {}p", output.height());
            }
        }
        // Layout heights map onto the output: 1080 units are 1080 pixels docked and 720 handheld.
        assert_eq!(1080.0 / Output::Docked.pixel(), Output::Docked.height() as f32);
        assert_eq!(1080.0 / Output::Handheld.pixel(), Output::Handheld.height() as f32);
    }

    #[test]
    fn stick_offsets_snap_to_output_pixels() {
        assert_eq!(snap_offset(4.4, Output::Docked), 4.0);
        assert_eq!(snap_offset(-8.6, Output::Docked), -9.0);
        assert_eq!(snap_offset(4.4, Output::Handheld), 4.5);
        assert_eq!(snap_offset(-8.6, Output::Handheld), -9.0);
        assert_eq!(snap_offset(0.7, Output::Handheld), 0.0);
        for output in [Output::Docked, Output::Handheld] {
            for tenth in -180..=180 {
                let pixels = snap_offset(tenth as f32 / 10.0, output) / output.pixel();
                assert_eq!(pixels, pixels.round());
            }
            // Full travel is a multiple of 3 units, so it is reached exactly.
            assert_eq!(snap_offset(9.0, output), 9.0);
            assert_eq!(snap_offset(-18.0, output), -18.0);
        }
    }

    #[test]
    fn a_rotated_or_degenerate_parent_has_no_frame() {
        let moved = [[1.0, 0.0, 0.0, -825.0], [0.0, 1.0, 0.0, -420.0], [0.0, 0.0, 1.0, 0.0]];
        assert_eq!(Frame::from_matrix(&moved), Some(Frame { tx: -825.0, ty: -420.0, sx: 1.0, sy: 1.0 }));
        let scaled = [[0.8, 0.0, 0.0, 12.5], [0.0, 0.9, 0.0, -7.25], [0.0, 0.0, 1.0, 0.0]];
        assert_eq!(Frame::from_matrix(&scaled), Some(Frame { tx: 12.5, ty: -7.25, sx: 0.8, sy: 0.9 }));
        let mut rotated = moved;
        rotated[0][1] = 0.02;
        rotated[1][0] = -0.02;
        assert_eq!(Frame::from_matrix(&rotated), None);
        let mut collapsed = moved;
        collapsed[0][0] = 0.0;
        assert_eq!(Frame::from_matrix(&collapsed), None);
        let mut mirrored = moved;
        mirrored[1][1] = -1.0;
        assert_eq!(Frame::from_matrix(&mirrored), None);
        let mut broken = moved;
        broken[0][3] = f32::NAN;
        assert_eq!(Frame::from_matrix(&broken), None);
        assert_eq!(Frame::from_matrix(&[[0.0; 4]; 3]), None, "a matrix the game has not computed yet");
    }

    #[test]
    fn the_nnsdk_field_is_regrouped_into_three_rows_of_four() {
        // The field's twelve floats in memory order: row 0 (sx, 0, 0, tx), row 1 (0, sy, 0, ty), row 2 (0, 0, 1, 0).
        let memory = [1.25, 0.0, 0.0, -251.5, 0.0, 1.5, 0.0, 300.0, 0.0, 0.0, 1.0, 0.0];
        let mut field = [[0.0f32; 3]; 4];
        for (k, value) in memory.iter().enumerate() {
            field[k / 3][k % 3] = *value;
        }
        let matrix = matrix34_from_nnsdk(&field);
        assert_eq!(matrix, [[1.25, 0.0, 0.0, -251.5], [0.0, 1.5, 0.0, 300.0], [0.0, 0.0, 1.0, 0.0]]);
        assert_eq!(Frame::from_matrix(&matrix), Some(Frame { tx: -251.5, ty: 300.0, sx: 1.25, sy: 1.5 }));
    }

    #[test]
    fn operation_mode_maps_to_output() {
        assert_eq!(Output::from_operation_mode(1), Output::Docked);
        assert_eq!(Output::from_operation_mode(0), Output::Handheld);
        assert_eq!((Output::Docked.height(), Output::Handheld.height()), (1080, 720));
    }

    #[test]
    fn crisp_module_has_no_alloc() {
        let source = include_str!("crisp.rs");
        let code = source.split("#[cfg(test)]").next().unwrap();
        for word in ["Vec", "Box", "String", "format!", "Mutex", "RwLock", "alloc::"] {
            assert!(!code.contains(word), "crisp.rs uses {word}");
        }
    }
}
