//! The plugin's own drawing of the skins (`src/vector.rs`) against the reference: the blob that carries the
//! pixels `tools/vec_program.py` rendered (`assets/skins/sgpo-skins.bin`) and the blob without them plus the
//! program, which is what the plugin embeds.

use sgpo_layout_merge::{merge_drawn, merge_with, Scratch, SkinBlob, VectorProgram, VectorScratch, MAX_GROWTH};

const FULL: &[u8] = include_bytes!("../../../assets/skins/sgpo-skins.bin");
const LITE: &[u8] = include_bytes!("../../../assets/skins/sgpo-skins-vec.bin");
const PROGRAM: &[u8] = include_bytes!("../../../assets/skins/sgpo-skins.vec");

/// The drawing's work space, zeroed and never on the stack.
fn space() -> Box<VectorScratch> {
    // SAFETY: all zero is a valid `VectorScratch`, and the layout is its own.
    unsafe { Box::from_raw(std::alloc::alloc_zeroed(std::alloc::Layout::new::<VectorScratch>()).cast()) }
}

#[test]
fn the_embedded_blob_has_no_pixels_and_the_program_one_set_per_texture() {
    let (full, lite) = (SkinBlob::parse(FULL).expect("full blob"), SkinBlob::parse(LITE).expect("lite blob"));
    let program = VectorProgram::parse(PROGRAM).expect("program");
    assert!(full.has_pixels() && !lite.has_pixels());
    assert_eq!((lite.pics, lite.mats, lite.textures, lite.data_len), (full.pics, full.mats, full.textures, full.data_len));
    assert_eq!(program.sets, lite.textures);
    assert!(LITE.len() + PROGRAM.len() < FULL.len(), "{} + {} against {}", LITE.len(), PROGRAM.len(), FULL.len());
}

#[test]
fn the_plugin_draws_the_same_pixels_as_the_reference() {
    let (full, lite) = (SkinBlob::parse(FULL).expect("full blob"), SkinBlob::parse(LITE).expect("lite blob"));
    let program = VectorProgram::parse(PROGRAM).expect("program");
    let mut work = Box::<sgpo_layout_merge::SkinScratch>::default();
    let mut want = vec![0u8; full.data_len];
    full.pixels_into(&mut want, &mut work, None).expect("the full blob inflates");
    let mut got = vec![0xAAu8; lite.data_len];
    let mut space = space();
    lite.pixels_into(&mut got, &mut work, Some((&program, &mut *space))).expect("the program draws");
    let differing = want.iter().zip(&got).filter(|(a, b)| a != b).count();
    let first = want.iter().zip(&got).position(|(a, b)| a != b);
    assert_eq!(differing, 0, "{differing} of {} bytes differ, the first at {first:?}", want.len());
}

#[test]
fn a_blob_without_pixels_needs_the_program() {
    let lite = SkinBlob::parse(LITE).expect("lite blob");
    let mut work = Box::<sgpo_layout_merge::SkinScratch>::default();
    let mut out = vec![0u8; lite.data_len];
    assert!(lite.pixels_into(&mut out, &mut work, None).is_err());
}

#[test]
fn merging_with_the_program_gives_the_same_archive_as_merging_the_pixels() {
    let Ok(path) = std::env::var("SGPO_STOCK_INFO_MELEE") else {
        eprintln!("skipped: SGPO_STOCK_INFO_MELEE is not set");
        return;
    };
    let base = std::fs::read(path).expect("SGPO_STOCK_INFO_MELEE");
    let (full, lite) = (SkinBlob::parse(FULL).expect("full blob"), SkinBlob::parse(LITE).expect("lite blob"));
    let program = VectorProgram::parse(PROGRAM).expect("program");
    let mut scratch = Box::<Scratch>::default();
    let mut with_pixels = base.clone();
    with_pixels.resize(base.len() + MAX_GROWTH + full.max_growth(), 0);
    let merged = merge_with(&mut with_pixels, base.len(), &full, &mut scratch).expect("merge with pixels");
    with_pixels.truncate(merged.len);
    let mut drawn = base.clone();
    drawn.resize(base.len() + MAX_GROWTH + lite.max_growth(), 0);
    let mut space = space();
    let merged = merge_drawn(&mut drawn, base.len(), &lite, &mut scratch, &program, &mut space).expect("merge drawn");
    drawn.truncate(merged.len);
    assert_eq!(merged.textures, 8);
    assert!(with_pixels == drawn, "the two archives differ ({} and {} bytes)", with_pixels.len(), drawn.len());
}
