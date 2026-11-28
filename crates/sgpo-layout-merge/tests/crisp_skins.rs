//! The blob format (panes sharing materials and textures) on small blobs built here, and the committed skins
//! (`assets/skins/sgpo-skins.bin`) on the real 13.0.5 layout, which stays outside the repository: those tests are
//! skipped unless `SGPO_STOCK_INFO_MELEE` names an extracted `layout.arc`.

use sgpo_layout_merge::{
    dic_matches, merge_in_place, merge_with, Merged, Scratch, SkinBlob, SkinScratch, MAX_GROWTH, PANE_SPECS,
    PLAYER_PARTS_BFLYTS, ROOT_BFLYT,
};

const BLOB: &[u8] = include_bytes!("../../../assets/skins/sgpo-skins.bin");
const PIC_LEN: usize = 136;
const MAT_LEN: usize = 84;
const TEXMAP: usize = 44;

/// A zlib stream that stores `data` uncompressed (one stored block; `data` under 64 KiB).
fn zlib_stored(data: &[u8]) -> Vec<u8> {
    let len = data.len() as u16;
    let mut out = vec![0x78, 0x01, 0x01];
    out.extend(len.to_le_bytes());
    out.extend((!len).to_le_bytes());
    out.extend(data);
    let (mut a, mut b) = (1u32, 0u32);
    for byte in data {
        a = (a + u32::from(*byte)) % 65521;
        b = (b + a) % 65521;
    }
    out.extend(((b << 16) | a).to_be_bytes());
    out
}

/// A blob of `pics` panes over `mats` materials and one 512-byte texture each; `pic_mat` gives each pane's material.
fn blob(magic: &[u8; 8], pic_mat: &[u16], mats: u16) -> Vec<u8> {
    let textures = mats;
    let data = vec![0x55u8; 512 * textures as usize];
    let z = zlib_stored(&data);
    let mut out = magic.to_vec();
    for v in [pic_mat.len() as u16, PIC_LEN as u16, MAT_LEN as u16, TEXMAP as u16] {
        out.extend(v.to_le_bytes());
    }
    for v in [data.len() as u32, z.len() as u32, 512] {
        out.extend(v.to_le_bytes());
    }
    out.extend(mats.to_le_bytes());
    out.extend(textures.to_le_bytes());
    for k in 0..textures {
        let mut name = [0u8; 32];
        let text = format!("tex_sgpo_test{k}");
        name[..text.len()].copy_from_slice(text.as_bytes());
        out.extend(name);
    }
    for (k, material) in pic_mat.iter().enumerate() {
        let mut pic = [0u8; PIC_LEN];
        pic[0..4].copy_from_slice(b"pic1");
        pic[4..8].copy_from_slice(&(PIC_LEN as u32).to_le_bytes());
        let text = format!("sgpo_t_{k}");
        pic[0x0C..0x0C + text.len()].copy_from_slice(text.as_bytes());
        pic[0x64..0x66].copy_from_slice(&material.to_le_bytes());
        out.extend(pic);
    }
    for k in 0..mats {
        let mut mat = [0u8; MAT_LEN];
        mat[TEXMAP..TEXMAP + 2].copy_from_slice(&k.to_le_bytes());
        out.extend(mat);
    }
    for _ in 0..textures {
        let mut brti = [0u8; 0xA0];
        brti[0..4].copy_from_slice(b"BRTI");
        brti[0x50..0x54].copy_from_slice(&512u32.to_le_bytes());
        out.extend(brti);
    }
    out.extend(z);
    out
}

#[test]
fn a_v2_blob_with_shared_materials_parses() {
    let bytes = blob(b"SGPOSKN2", &[0, 0, 1, 0, 1], 2);
    let parsed = SkinBlob::parse(&bytes).expect("parses");
    assert_eq!((parsed.pics, parsed.mats, parsed.textures), (5, 2, 2));
    assert_eq!(parsed.pane_name(4), b"sgpo_t_4");
    assert_eq!(parsed.name(1), b"tex_sgpo_test1");
    assert_eq!(parsed.data_len, 1024);
}

#[test]
fn a_pic_naming_a_missing_material_is_refused() {
    assert!(SkinBlob::parse(&blob(b"SGPOSKN2", &[0, 2], 2)).is_none());
    let mut bytes = blob(b"SGPOSKN2", &[0, 1], 2);
    let first_mat = 0x20 + 2 * 32 + 2 * PIC_LEN;
    bytes[first_mat + TEXMAP] = 2;
    assert!(SkinBlob::parse(&bytes).is_none(), "a material naming a missing texture");
}

#[test]
fn a_v1_blob_is_refused() {
    assert!(SkinBlob::parse(&blob(b"SGPOSKN1", &[0, 1], 2)).is_none());
}

#[test]
fn the_committed_blob_parses() {
    let parsed = SkinBlob::parse(BLOB).expect("assets/skins/sgpo-skins.bin");
    assert_eq!((parsed.mats, parsed.textures), (8, 8));
    assert_eq!(parsed.pics, 220);
    for (k, want) in [b"tex_sgpo_p10", b"tex_sgpo_p72", b"tex_sgpo_g10", b"tex_sgpo_g72", b"tex_sgpo_c10", b"tex_sgpo_c72", b"tex_sgpo_s10", b"tex_sgpo_s72"].iter().enumerate() {
        assert_eq!(parsed.name(k), &want[..]);
    }
}

fn stock() -> Option<Vec<u8>> {
    match std::env::var("SGPO_STOCK_INFO_MELEE") {
        Ok(path) => Some(std::fs::read(path).expect("SGPO_STOCK_INFO_MELEE")),
        Err(_) => {
            eprintln!("skipped: SGPO_STOCK_INFO_MELEE is not set");
            None
        }
    }
}

fn members(d: &[u8]) -> Vec<(String, std::ops::Range<usize>)> {
    let count = u16::from_le_bytes([d[0x1A], d[0x1B]]) as usize;
    let data = u32::from_le_bytes(d[0x0C..0x10].try_into().unwrap()) as usize;
    let names = 0x20 + 16 * count + 8;
    let word = |at: usize| u32::from_le_bytes(d[at..at + 4].try_into().unwrap()) as usize;
    (0..count)
        .map(|i| {
            let node = 0x20 + 16 * i;
            let at = names + (word(node + 4) & 0xFF_FFFF) * 4;
            let end = at + d[at..].iter().position(|b| *b == 0).unwrap();
            (String::from_utf8(d[at..end].to_vec()).unwrap(), data + word(node + 8)..data + word(node + 12))
        })
        .collect()
}

fn member<'a>(d: &'a [u8], name: &str) -> &'a [u8] {
    let (_, range) = members(d).into_iter().find(|(n, _)| n == name).unwrap();
    &d[range]
}

fn with_skins(base: &[u8]) -> (Vec<u8>, Merged) {
    let skins = SkinBlob::parse(BLOB).expect("blob");
    let mut buf = base.to_vec();
    buf.resize(base.len() + MAX_GROWTH + skins.max_growth(), 0);
    let mut scratch = Box::<Scratch>::default();
    let merged = merge_with(&mut buf, base.len(), &skins, &mut scratch).expect("merge");
    buf.truncate(merged.len);
    (buf, merged)
}

fn outcome(m: &Merged) -> (u8, u8, u8, u16, u8) {
    (m.patched, m.already, m.skins, m.textures, m.skin_error)
}

/// The names of `sgpo_root`'s direct children, in order, and each `pic1`'s material index.
fn sgpo_children(flyt: &[u8]) -> Vec<(String, u16)> {
    let count = u16::from_le_bytes([flyt[0x10], flyt[0x11]]);
    let mut at = u16::from_le_bytes([flyt[6], flyt[7]]) as usize;
    let (mut depth, mut inside, mut after_root, mut out) = (0i32, None, false, Vec::new());
    for _ in 0..count {
        let magic = &flyt[at..at + 4];
        let size = u32::from_le_bytes(flyt[at + 4..at + 8].try_into().unwrap()) as usize;
        if magic == b"pae1" {
            depth -= 1;
            if inside == Some(depth) {
                inside = None;
            }
        }
        let mut is_root = false;
        if magic == b"pan1" || magic == b"pic1" {
            let raw = &flyt[at + 0x0C..at + 0x24];
            let name = String::from_utf8(raw[..raw.iter().position(|b| *b == 0).unwrap_or(24)].to_vec()).unwrap();
            if inside == Some(depth - 1) && magic == b"pic1" {
                out.push((name.clone(), u16::from_le_bytes([flyt[at + 0x64], flyt[at + 0x65]])));
            }
            is_root = name == "sgpo_root";
        }
        if magic == b"pas1" {
            if after_root {
                inside = Some(depth);
            }
            depth += 1;
        }
        after_root = is_root;
        at += size;
    }
    assert_eq!(at, flyt.len(), "sections cover the layout");
    out
}

/// A `mat1` or `txl1` entry's leading NUL-terminated name.
fn table_name(flyt: &[u8], magic: &[u8; 4], index: usize) -> String {
    let count = u16::from_le_bytes([flyt[0x10], flyt[0x11]]);
    let mut at = u16::from_le_bytes([flyt[6], flyt[7]]) as usize;
    for _ in 0..count {
        let size = u32::from_le_bytes(flyt[at + 4..at + 8].try_into().unwrap()) as usize;
        if &flyt[at..at + 4] == magic {
            let offset = u32::from_le_bytes(flyt[at + 12 + 4 * index..at + 16 + 4 * index].try_into().unwrap()) as usize;
            let start = at + offset + if magic == b"txl1" { 12 } else { 0 };
            let end = start + flyt[start..].iter().position(|b| *b == 0).unwrap();
            return String::from_utf8(flyt[start..end].to_vec()).unwrap();
        }
        at += size;
    }
    panic!("no {magic:?} section");
}

fn material_texture(flyt: &[u8], material: usize) -> usize {
    let count = u16::from_le_bytes([flyt[0x10], flyt[0x11]]);
    let mut at = u16::from_le_bytes([flyt[6], flyt[7]]) as usize;
    for _ in 0..count {
        let size = u32::from_le_bytes(flyt[at + 4..at + 8].try_into().unwrap()) as usize;
        if &flyt[at..at + 4] == b"mat1" {
            let offset =
                u32::from_le_bytes(flyt[at + 12 + 4 * material..at + 16 + 4 * material].try_into().unwrap()) as usize;
            return u16::from_le_bytes([flyt[at + offset + TEXMAP], flyt[at + offset + TEXMAP + 1]]) as usize;
        }
        at += size;
    }
    panic!("no mat1 section");
}

#[test]
fn stock_plus_the_crisp_blob_adds_every_pane_and_texture() {
    let Some(stock) = stock() else { return };
    let skins = SkinBlob::parse(BLOB).unwrap();
    let (merged, result) = with_skins(&stock);
    assert_eq!(outcome(&result), (3, 0, 3, 8, 0));
    for layout in [ROOT_BFLYT, PLAYER_PARTS_BFLYTS[0], PLAYER_PARTS_BFLYTS[1]] {
        let flyt = member(&merged, layout);
        let children = sgpo_children(flyt);
        assert_eq!(children.len(), PANE_SPECS.len() + skins.pics, "{layout}");
        for (k, (name, material)) in children[PANE_SPECS.len()..].iter().enumerate() {
            assert_eq!(name.as_bytes(), skins.pane_name(k), "{layout}: skin pane {k}");
            let texture = material_texture(flyt, *material as usize);
            // Blob order: 21 Switch panes per output height, then 15 GameCube panes per height.
            let set = match k {
                0..26 => "p10",
                26..52 => "p72",
                52..81 => "g10",
                81..110 => "g72",
                110..136 => "c10",
                136..162 => "c72",
                162..191 => "s10",
                _ => "s72",
            };
            assert_eq!(table_name(flyt, b"mat1", *material as usize), format!("mat_sgpo_{set}"), "{layout}: {name}");
            assert_eq!(table_name(flyt, b"txl1", texture), format!("tex_sgpo_{set}"), "{layout}: {name}");
            assert!(name.starts_with(&format!("sgpo_{set}_")), "{layout}: {name}");
        }
    }
    let bntx = member(&merged, "timg/__Combined.bntx");
    assert_eq!(u32::from_le_bytes(bntx[0x24..0x28].try_into().unwrap()), 206 + 8);
    let mut copy = vec![0; bntx.len()];
    assert!(dic_matches(bntx, &mut copy, &mut Box::<SkinScratch>::default()), "the appended dictionary is canonical");
}

#[test]
fn skins_are_added_to_a_layout_that_already_has_the_default_panes() {
    let Some(stock) = stock() else { return };
    let mut defaults = stock.clone();
    defaults.resize(stock.len() + MAX_GROWTH, 0);
    let first = merge_in_place(&mut defaults, stock.len()).expect("default panes");
    defaults.truncate(first.len);
    assert_eq!((first.patched, first.already), (3, 0));

    let (two_steps, result) = with_skins(&defaults);
    assert_eq!(outcome(&result), (0, 3, 3, 8, 0));
    let (one_step, _) = with_skins(&stock);
    let (want, got) = (members(&one_step), members(&two_steps));
    assert_eq!(want.len(), got.len());
    for (w, g) in want.iter().zip(&got) {
        assert_eq!(w.0, g.0);
        assert!(one_step[w.1.clone()] == two_steps[g.1.clone()], "{} differs ({} vs {} B)", w.0, w.1.len(), g.1.len());
    }
}

#[test]
fn a_layout_with_the_skins_is_left_alone() {
    let Some(stock) = stock() else { return };
    let (once, _) = with_skins(&stock);
    let (twice, result) = with_skins(&once);
    assert_eq!(outcome(&result), (0, 3, 0, 0, 0));
    assert!(twice == once);
}
