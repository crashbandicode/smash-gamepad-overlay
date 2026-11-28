//! Draws the textured skins' pixels from their vector program (`assets/skins/sgpo-skins.vec`).
//!
//! `tools/vec_program.py` places every outline of every set on that set's pixel grid and writes the program; its
//! `render` is the reference this file follows operation for operation, so that both give the same bytes: every
//! stored float is an `f32`, rounding is `floor(x + 0.5)`, and the sRGB tables and the unit circle come from the
//! program (nothing here calls `pow`, `sin` or `cos`). The file's layout is described in that tool.
//!
//! Nothing allocates: the work space is a [`VectorScratch`], which its owner reserves once.

#![allow(clippy::needless_range_loop, clippy::too_many_arguments)]

use miniz_oxide::inflate::core::inflate_flags::{TINFL_FLAG_PARSE_ZLIB_HEADER, TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF};
use miniz_oxide::inflate::core::{decompress, DecompressorOxide};
use miniz_oxide::inflate::TINFLStatus;

const MAGIC: &[u8; 8] = b"SGPOVEC1";
const LINEAR: usize = 12;
const EDGES: usize = LINEAR + 4 * 256;
const CURVE: usize = EDGES + 4 * 256;
const UNIT: usize = CURVE + 4 * 1025;
const SETS: usize = UNIT + 8 * 64;
/// `f32` values of drawing space, bytes of one set's 8-bit layers, of one atlas and of one inflated set: the
/// limits `tools/vec_program.py` holds every set to.
const POOL: usize = 400_000;
const ARENA: usize = 1_000_000;
const ATLAS: usize = 520_000;
const SET: usize = 48_000;
const MAX_LAYERS: usize = 96;

/// The work space for drawing, about 3.2 MiB. All zero is a valid value, so it can be reserved zeroed.
pub struct VectorScratch {
    pool: [f32; POOL],
    arena: [u8; ARENA],
    atlas: [u8; ATLAS],
    set: [u8; SET],
}

/// A parsed program file.
#[derive(Copy, Clone)]
pub struct VectorProgram<'a> {
    data: &'a [u8],
    pub sets: usize,
}

fn u16_at(d: &[u8], at: usize) -> Option<usize> {
    Some(u16::from_le_bytes(d.get(at..at + 2)?.try_into().ok()?) as usize)
}

fn i16_at(d: &[u8], at: usize) -> Option<i32> {
    Some(i16::from_le_bytes(d.get(at..at + 2)?.try_into().ok()?) as i32)
}

fn u32_at(d: &[u8], at: usize) -> Option<usize> {
    Some(u32::from_le_bytes(d.get(at..at + 4)?.try_into().ok()?) as usize)
}

fn i32_at(d: &[u8], at: usize) -> Option<i32> {
    Some(i32::from_le_bytes(d.get(at..at + 4)?.try_into().ok()?))
}

fn f32_at(d: &[u8], at: usize) -> Option<f64> {
    Some(f32::from_le_bytes(d.get(at..at + 4)?.try_into().ok()?) as f64)
}

fn floor(x: f64) -> f64 {
    let t = x as i64 as f64;
    if t > x {
        t - 1.0
    } else {
        t
    }
}

fn ceil(x: f64) -> f64 {
    let t = x as i64 as f64;
    if t < x {
        t + 1.0
    } else {
        t
    }
}

fn abs(x: f64) -> f64 {
    if x < 0.0 {
        -x
    } else {
        x
    }
}

/// Python's `min(a, b)` and `max(a, b)`: the first argument unless the second is strictly smaller or larger.
fn least(a: f64, b: f64) -> f64 {
    if b < a {
        b
    } else {
        a
    }
}

fn most(a: f64, b: f64) -> f64 {
    if b > a {
        b
    } else {
        a
    }
}

fn half_up(x: f64) -> f64 {
    floor(x + 0.5)
}

impl<'a> VectorProgram<'a> {
    pub fn parse(data: &'a [u8]) -> Option<Self> {
        if data.get(..8)? != MAGIC {
            return None;
        }
        let sets = u16_at(data, 8)?;
        for k in 0..sets {
            let (offset, length, raw) = (u32_at(data, SETS + 12 * k)?, u32_at(data, SETS + 12 * k + 4)?, u32_at(data, SETS + 12 * k + 8)?);
            data.get(offset..offset.checked_add(length)?)?;
            if raw > SET {
                return None;
            }
        }
        Some(VectorProgram { data, sets })
    }

    fn linear(&self, byte: usize) -> f64 {
        f32_at(self.data, LINEAR + 4 * byte).unwrap_or(0.0)
    }

    /// The sRGB byte that shows the linear `value`.
    fn byte_of(&self, value: f64) -> u8 {
        let (mut low, mut high) = (0usize, 255usize);
        while low < high {
            let middle = (low + high).div_ceil(2);
            if value >= f32_at(self.data, EDGES + 4 * middle).unwrap_or(2.0) {
                low = middle;
            } else {
                high = middle - 1;
            }
        }
        low as u8
    }

    /// The sRGB curve at `value` (0 to 1), from the table.
    fn tone(&self, value: f64) -> f64 {
        let t = least(1.0, most(0.0, value)) * 1024.0;
        let i = (t as usize).min(1023);
        let (a, b) = (f32_at(self.data, CURVE + 4 * i).unwrap_or(0.0), f32_at(self.data, CURVE + 4 * i + 4).unwrap_or(0.0));
        a + (b - a) * (t - i as f64)
    }

    fn unit(&self, i: usize) -> (f64, f64) {
        (f32_at(self.data, UNIT + 8 * i).unwrap_or(0.0), f32_at(self.data, UNIT + 8 * i + 4).unwrap_or(0.0))
    }
}

fn add(acc: &mut [f32], at: usize, value: f64) {
    if let Some(cell) = acc.get_mut(at) {
        *cell = (*cell as f64 + value) as f32;
    }
}

/// Add the signed area under the edge a -> b to `acc` (`width + 2` cells per row).
fn edge(acc: &mut [f32], width: usize, height: usize, a: (f64, f64), b: (f64, f64)) {
    let ((mut ax, mut ay), (mut bx, mut by)) = (a, b);
    if ay == by {
        return;
    }
    let mut sign = 1.0;
    if ay > by {
        (ax, ay, bx, by) = (bx, by, ax, ay);
        sign = -1.0;
    }
    if by <= 0.0 || ay >= height as f64 {
        return;
    }
    let slope = (bx - ax) / (by - ay);
    let mut x = ax;
    if ay < 0.0 {
        x -= ay * slope;
        ay = 0.0;
    }
    let stride = width + 2;
    let wide = width as f64;
    for y in (ay as usize)..height.min(ceil(by) as usize) {
        let dy = least(y as f64 + 1.0, by) - most(y as f64, ay);
        if dy <= 0.0 {
            continue;
        }
        let x_next = x + slope * dy;
        let d = dy * sign;
        let (x0, x1) = if x < x_next { (x, x_next) } else { (x_next, x) };
        let x0 = least(most(x0, 0.0), wide);
        let x1 = least(most(x1, 0.0), wide);
        let row = y * stride;
        let x0i = x0 as usize;
        let x1i = ceil(x1) as usize;
        if x1i <= x0i + 1 {
            let middle = 0.5 * (x0 + x1) - x0i as f64;
            add(acc, row + x0i, d - d * middle);
            add(acc, row + x0i + 1, d * middle);
        } else {
            let s = 1.0 / (x1 - x0);
            let x0f = x0 - x0i as f64;
            let a0 = 0.5 * s * (1.0 - x0f) * (1.0 - x0f);
            let x1f = x1 - x1i as f64 + 1.0;
            let am = 0.5 * s * x1f * x1f;
            add(acc, row + x0i, d * a0);
            if x1i == x0i + 2 {
                add(acc, row + x0i + 1, d * (1.0 - a0 - am));
            } else {
                let a1 = s * (1.5 - x0f);
                add(acc, row + x0i + 1, d * (a1 - a0));
                for xi in x0i + 2..x1i - 1 {
                    add(acc, row + xi, d * s);
                }
                let a2 = a1 + (x1i - x0i - 3) as f64 * s;
                add(acc, row + x1i - 1, d * (1.0 - a2 - am));
            }
            add(acc, row + x1i, d * am);
        }
        x = x_next;
    }
}

/// Add `count` loops at `at`, moved by (dx, dy), to `acc`; the offset after them.
fn loops(p: &VectorProgram, block: &[u8], mut at: usize, count: usize, shift: (f64, f64), acc: &mut [f32], size: (usize, usize)) -> Option<usize> {
    let (width, height) = size;
    for _ in 0..count {
        let (points, flags) = (u16_at(block, at)?, u16_at(block, at + 2)?);
        at += 4;
        if points == 0 {
            let (cx, cy, r) = (i32_at(block, at)? as f64 / 64.0, i32_at(block, at + 4)? as f64 / 64.0, i32_at(block, at + 8)? as f64 / 64.0);
            at += 12;
            let point = |i: usize| {
                let (c, s) = p.unit(if flags & 1 != 0 { 63 - i } else { i });
                (cx + r * c + shift.0, cy + r * s + shift.1)
            };
            for i in 0..64 {
                edge(acc, width, height, point(i), point((i + 1) % 64));
            }
            continue;
        }
        let (mut x, mut y) = (i16_at(block, at)?, i16_at(block, at + 2)?);
        at += 4;
        let first = (x as f64 / 64.0 + shift.0, y as f64 / 64.0 + shift.1);
        let mut before = first;
        for _ in 1..points {
            let dx = *block.get(at)? as i8;
            if dx == -128 {
                (x, y) = (i16_at(block, at + 1)?, i16_at(block, at + 3)?);
                at += 5;
            } else {
                x += dx as i32;
                y += *block.get(at + 1)? as i8 as i32;
                at += 2;
            }
            let here = (x as f64 / 64.0 + shift.0, y as f64 / 64.0 + shift.1);
            edge(acc, width, height, before, here);
            before = here;
        }
        edge(acc, width, height, before, first);
    }
    Some(at)
}

/// Straight-alpha sRGB RGBA8 of one premultiplied linear pixel; a clear pixel is zero.
fn pixel(p: &VectorProgram, r: f64, g: f64, b: f64, a: f64) -> [u8; 4] {
    let alpha = least(255.0, half_up(a * 255.0));
    if alpha <= 0.0 {
        return [0; 4];
    }
    [p.byte_of(least(1.0, r / a)), p.byte_of(least(1.0, g / a)), p.byte_of(least(1.0, b / a)), alpha as u8]
}

type Rect = [i32; 4];

fn size_of(b: Rect) -> (usize, usize) {
    ((b[2] - b[0]).max(0) as usize, (b[3] - b[1]).max(0) as usize)
}

/// One layer's shapes to RGBA8 in `dest` (its box's pixels, row by row).
fn draw_layer(p: &VectorProgram, block: &[u8], rect: Rect, mut at: usize, shapes: usize, pool: &mut [f32], dest: &mut [u8]) -> Option<()> {
    let (width, height) = size_of(rect);
    let count = width * height;
    let cells = (width + 2) * height;
    if pool.len() < 4 * count + cells {
        return None;
    }
    let (planes, rest) = pool.split_at_mut(4 * count);
    let (acc, rest) = rest.split_at_mut(cells);
    planes.fill(0.0);
    for _ in 0..shapes {
        let head = block.get(at..at + 12)?;
        let base = [head[0] as usize, head[1] as usize, head[2] as usize];
        let (flags, opacity, bands, loop_count) = (head[3], f32_at(head, 4)?, head[8] as usize, u16_at(head, 10)?);
        let own_loops = at + 12;
        acc.fill(0.0);
        at = loops(p, block, own_loops, loop_count, (0.0, 0.0), acc, (width, height))?;
        let band_at = at;
        at += 12 * bands;
        let ramp_at = at;
        let ramped = flags & 1 != 0;
        if ramped {
            at += 40;
        }
        let (region_at, region_count) = if flags & 2 != 0 {
            let n = u16_at(block, at)?;
            let start = at + 4;
            // Walk the region's loops once to find where the next shape starts.
            (start, n)
        } else {
            (own_loops, loop_count)
        };
        let colour_at = |i: usize, colour: [usize; 3]| -> Option<[f64; 3]> {
            if !ramped {
                return Some([p.linear(colour[0]), p.linear(colour[1]), p.linear(colour[2])]);
            }
            let x = ((i % width) as f64 + 0.5) * f32_at(block, ramp_at)? + f32_at(block, ramp_at + 4)?;
            let y = ((i / width) as f64 + 0.5) * f32_at(block, ramp_at + 8)? + f32_at(block, ramp_at + 12)?;
            let mut out = [0.0; 3];
            for k in 0..3 {
                let level = colour[k] as f64 + f32_at(block, ramp_at + 16 + 8 * k)? * x + f32_at(block, ramp_at + 20 + 8 * k)? * y;
                out[k] = p.linear(least(255.0, most(0.0, half_up(level))) as usize);
            }
            Some(out)
        };
        let shaded = bands > 0 || ramped;
        if shaded {
            if rest.len() < 3 * count + 2 * cells {
                return None;
            }
            let (own, more) = rest.split_at_mut(3 * count);
            let (inside, more) = more.split_at_mut(cells);
            let moved = &mut more[..cells];
            for i in 0..count {
                let colour = colour_at(i, base)?;
                for k in 0..3 {
                    own[k * count + i] = colour[k] as f32;
                }
            }
            if flags & 2 != 0 {
                inside.fill(0.0);
                at = loops(p, block, region_at, region_count, (0.0, 0.0), inside, (width, height))?;
            } else {
                inside.copy_from_slice(acc);
            }
            for n in 0..bands {
                let band = block.get(band_at + 12 * n..band_at + 12 * n + 12)?;
                let shift = (f32_at(band, 0)?, f32_at(band, 4)?);
                let tint = [band[8] as usize, band[9] as usize, band[10] as usize];
                moved.fill(0.0);
                loops(p, block, region_at, region_count, shift, moved, (width, height))?;
                for y in 0..height {
                    let (mut total, mut within) = (0.0f64, 0.0f64);
                    let row = y * (width + 2);
                    for x in 0..width {
                        total += moved[row + x] as f64;
                        within += inside[row + x] as f64;
                        if least(1.0, abs(within)) <= 0.0 {
                            continue;
                        }
                        let part = 1.0 - least(1.0, abs(total));
                        if part > 0.0 {
                            let i = y * width + x;
                            let colour = colour_at(i, tint)?;
                            for k in 0..3 {
                                let mine = own[k * count + i] as f64;
                                own[k * count + i] = (mine + (colour[k] - mine) * part) as f32;
                            }
                        }
                    }
                }
            }
        } else if flags & 2 != 0 {
            // A region without shade is not written; step over it all the same.
            let mut skip = region_at;
            for _ in 0..region_count {
                let points = u16_at(block, skip)?;
                skip += 4;
                if points == 0 {
                    skip += 12;
                } else {
                    skip += 4;
                    for _ in 1..points {
                        skip += if *block.get(skip)? as i8 == -128 { 5 } else { 2 };
                    }
                }
            }
            at = skip;
        }
        let flat = [p.linear(base[0]), p.linear(base[1]), p.linear(base[2])];
        for y in 0..height {
            let mut total = 0.0f64;
            let row = y * (width + 2);
            for x in 0..width {
                total += acc[row + x] as f64;
                let mut c = least(1.0, abs(total));
                if c <= 0.0 {
                    continue;
                }
                let i = y * width + x;
                let colour = if shaded { [rest[i] as f64, rest[count + i] as f64, rest[2 * count + i] as f64] } else { flat };
                c *= opacity;
                let keep = 1.0 - c;
                for k in 0..3 {
                    planes[k * count + i] = (colour[k] * c + planes[k * count + i] as f64 * keep) as f32;
                }
                planes[3 * count + i] = (c + planes[3 * count + i] as f64 * keep) as f32;
            }
        }
    }
    let dest = dest.get_mut(..4 * count)?;
    for i in 0..count {
        let px = pixel(p, planes[i] as f64, planes[count + i] as f64, planes[2 * count + i] as f64, planes[3 * count + i] as f64);
        dest[4 * i..4 * i + 4].copy_from_slice(&px);
    }
    Some(())
}

/// Blend the RGBA8 `pixels` of `from` at `opacity` over the four planes of `rect`, where the two overlap.
fn over(p: &VectorProgram, planes: &mut [f32], rect: Rect, pixels: &[u8], from: Rect, opacity: f64) {
    let (left, top) = (rect[0].max(from[0]), rect[1].max(from[1]));
    let (right, bottom) = (rect[2].min(from[2]), rect[3].min(from[3]));
    let (width, height) = size_of(rect);
    let count = width * height;
    let from_width = size_of(from).0;
    for y in top..bottom {
        for x in left..right {
            let at = 4 * ((y - from[1]) as usize * from_width + (x - from[0]) as usize);
            let Some(px) = pixels.get(at..at + 4) else { return };
            if px[3] == 0 {
                continue;
            }
            let alpha = px[3] as f64 / 255.0;
            let keep = 1.0 - alpha * opacity;
            let i = (y - rect[1]) as usize * width + (x - rect[0]) as usize;
            for k in 0..3 {
                planes[k * count + i] = (p.linear(px[k] as usize) * alpha * opacity + planes[k * count + i] as f64 * keep) as f32;
            }
            planes[3 * count + i] = (alpha * opacity + planes[3 * count + i] as f64 * keep) as f32;
        }
    }
}

/// The sprite pixel which, over `below`, gives `want` (`tools/crisp_skin.py`'s `solve`).
fn solved(p: &VectorProgram, below: [f64; 4], want: [f64; 4]) -> [u8; 4] {
    let (ua, wa) = (below[3], want[3]);
    let shown = |colour: f64, alpha: f64, backdrop: f64| p.tone(least(1.0, colour + (1.0 - alpha) * backdrop));
    let mut same = abs(wa - ua) * 255.0 < 1.5;
    for k in 0..3 {
        for backdrop in [0.0, 1.0] {
            same = same && abs(shown(want[k], wa, backdrop) - shown(below[k], ua, backdrop)) * 255.0 < 1.5;
        }
    }
    if same {
        return [0; 4];
    }
    let mut candidates = [0.0f64; 4];
    candidates[0] = if ua > 1.0 - 1e-6 { 1.0 } else { most(0.0, 1.0 - (1.0 - wa) / (1.0 - ua)) };
    let mut n = 1;
    for k in 0..3 {
        let (u, w) = (below[k], want[k]);
        if w > u && u < 1.0 {
            candidates[n] = (w - u) / (1.0 - u);
            n += 1;
        } else if w < u {
            candidates[n] = 1.0 - w / u;
            n += 1;
        }
    }
    let mut best: Option<(f64, f64, [f64; 3])> = None;
    for &candidate in &candidates[..n] {
        let alpha = least(1.0, most(0.0, candidate));
        let mut sprite = [0.0; 3];
        for k in 0..3 {
            sprite[k] = least(alpha, most(0.0, want[k] - (1.0 - alpha) * below[k]));
        }
        let through = (1.0 - alpha) * (1.0 - ua);
        let mut error = 0.0;
        for k in 0..3 {
            for backdrop in [0.0, 1.0] {
                let got = p.tone(least(1.0, sprite[k] + (1.0 - alpha) * below[k] + through * backdrop));
                error = most(error, abs(got - shown(want[k], wa, backdrop)));
            }
        }
        if best.is_none_or(|b| error < b.0) {
            best = Some((error, alpha, sprite));
        }
    }
    let Some((_, alpha, sprite)) = best else { return [0; 4] };
    let alpha8 = least(255.0, half_up(alpha * 255.0));
    if alpha8 <= 0.0 {
        return [0; 4];
    }
    [p.byte_of(least(1.0, sprite[0] / alpha)), p.byte_of(least(1.0, sprite[1] / alpha)), p.byte_of(least(1.0, sprite[2] / alpha)), alpha8 as u8]
}

struct SetView<'a> {
    block: &'a [u8],
    controls: usize,
    controls_at: usize,
    released: f64,
    boxes: [Rect; MAX_LAYERS],
    places: [usize; MAX_LAYERS],
}

impl SetView<'_> {
    /// (kind, flags, layer at size 1, middle, pressed) of control `i`.
    fn control(&self, i: usize) -> Option<(u8, u8, i32, i32, i32)> {
        let at = self.controls_at + 8 * i;
        let c = self.block.get(at..at + 8)?;
        Some((c[0], c[1], i16_at(c, 2)?, i16_at(c, 4)?, i16_at(c, 6)?))
    }

    fn layer<'b>(&self, arena: &'b [u8], index: i32) -> Option<(&'b [u8], Rect)> {
        let index = usize::try_from(index).ok().filter(|&i| i < MAX_LAYERS)?;
        let rect = self.boxes[index];
        let (w, h) = size_of(rect);
        Some((arena.get(self.places[index]..self.places[index] + 4 * w * h)?, rect))
    }

    /// What v0.4.0 drew in `rect`: the pad, then each button that is not split (or, with `upto`, comes no later
    /// than that control) released, the one `pressed` at full opacity from its own layer.
    fn look(&self, p: &VectorProgram, arena: &[u8], planes: &mut [f32], rect: Rect, pressed: Option<(usize, i32)>, upto: Option<usize>) -> Option<()> {
        planes.fill(0.0);
        for index in 0..self.controls {
            let (kind, flags, one, _, _) = self.control(index)?;
            if kind == 2 || (kind == 1 && flags & 1 != 0 && upto.is_none_or(|u| index > u)) {
                continue;
            }
            let (which, opacity) = match pressed {
                Some((control, layer)) if kind == 1 && control == index => (layer, 1.0),
                _ => (one, if kind == 0 { 1.0 } else { self.released }),
            };
            let (pixels, from) = self.layer(arena, which)?;
            over(p, planes, rect, pixels, from, opacity);
        }
        Some(())
    }
}

/// Set `k` of the program as a linear RGBA atlas in `scratch`; its width and rows.
fn draw_set<'s>(p: &VectorProgram, k: usize, scratch: &'s mut VectorScratch, inflate: &mut DecompressorOxide) -> Option<(&'s [u8], usize, usize)> {
    let VectorScratch { pool, arena, atlas, set } = scratch;
    let (offset, length, raw) = (u32_at(p.data, SETS + 12 * k)?, u32_at(p.data, SETS + 12 * k + 4)?, u32_at(p.data, SETS + 12 * k + 8)?);
    inflate.init();
    let flags = TINFL_FLAG_PARSE_ZLIB_HEADER | TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF;
    let (status, _, written) = decompress(inflate, p.data.get(offset..offset + length)?, set.get_mut(..raw)?, 0, flags);
    if status != TINFLStatus::Done || written != raw {
        return None;
    }
    let block = &set[..raw];
    let (width, rows) = (u16_at(block, 0)?, u16_at(block, 2)?);
    let (controls, layers, panes) = (u16_at(block, 4)?, u16_at(block, 6)?, u16_at(block, 8)?);
    if layers > MAX_LAYERS || 4 * width * rows > ATLAS {
        return None;
    }
    let controls_at = 12;
    let panes_at = controls_at + 8 * controls;
    let layers_at = panes_at + 14 * panes;
    let mut view = SetView { block, controls, controls_at, released: *block.get(10)? as f64 / 255.0, boxes: [[0; 4]; MAX_LAYERS], places: [0; MAX_LAYERS] };
    let mut used = 0usize;
    for i in 0..layers {
        let at = layers_at + 16 * i;
        let rect = [i16_at(block, at)?, i16_at(block, at + 2)?, i16_at(block, at + 4)?, i16_at(block, at + 6)?];
        let (w, h) = size_of(rect);
        draw_layer(p, block, rect, u32_at(block, at + 8)?, u16_at(block, at + 12)?, pool, arena.get_mut(used..used + 4 * w * h)?)?;
        view.boxes[i] = rect;
        view.places[i] = used;
        used += 4 * w * h;
    }
    let atlas = &mut atlas[..4 * width * rows];
    atlas.fill(0);
    let mut pad: Option<(Rect, usize)> = None;
    for n in 0..panes {
        let at = panes_at + 14 * n;
        let (control, role) = (*block.get(at)? as usize, *block.get(at + 1)?);
        let rect = [i16_at(block, at + 2)?, i16_at(block, at + 4)?, i16_at(block, at + 6)?, i16_at(block, at + 8)?];
        let (ax, ay) = (u16_at(block, at + 10)?, u16_at(block, at + 12)?);
        let (w, h) = size_of(rect);
        let count = w * h;
        let solving = role == 2 || role == 3;
        if ax + w > width || ay + h > rows || pool.len() < (if solving { 8 } else { 4 }) * count {
            return None;
        }
        let (_, _, one, middle, pressed) = view.control(control)?;
        let (planes, below) = pool.split_at_mut(4 * count);
        let below = &mut below[..if solving { 4 * count } else { 0 }];
        match role {
            0 => view.look(p, &arena[..used], planes, rect, None, None)?,
            1 | 4 => {
                planes.fill(0.0);
                let (pixels, from) = view.layer(&arena[..used], one)?;
                over(p, planes, rect, pixels, from, 1.0);
            }
            _ => {
                let (pad_rect, pad_at) = pad?;
                let (pw, ph) = size_of(pad_rect);
                below.fill(0.0);
                over(p, below, rect, arena.get(pad_at..pad_at + 4 * pw * ph)?, pad_rect, 1.0);
                for index in 0..control {
                    let (_, flags, other, _, _) = view.control(index)?;
                    if flags & 1 != 0 {
                        let (pixels, from) = view.layer(&arena[..used], other)?;
                        over(p, below, rect, pixels, from, view.released);
                    }
                }
                let layer = if role == 2 { middle } else { pressed };
                view.look(p, &arena[..used], planes, rect, Some((control, layer)), Some(control))?;
            }
        }
        for i in 0..count {
            let want = [planes[i] as f64, planes[count + i] as f64, planes[2 * count + i] as f64, planes[3 * count + i] as f64];
            let px = if solving {
                solved(p, [below[i] as f64, below[count + i] as f64, below[2 * count + i] as f64, below[3 * count + i] as f64], want)
            } else {
                pixel(p, want[0], want[1], want[2], want[3])
            };
            let to = 4 * ((ay + i / w) * width + ax + i % w);
            atlas[to..to + 4].copy_from_slice(&px);
        }
        if role == 0 {
            // The pad's own pixels, kept beside the layers: every pressed sprite is solved against them.
            let keep = arena.get_mut(used..used + 4 * count)?;
            for y in 0..h {
                let from = 4 * ((ay + y) * width + ax);
                keep[4 * y * w..4 * (y + 1) * w].copy_from_slice(&atlas[from..from + 4 * w]);
            }
            pad = Some((rect, used));
            used += 4 * count;
        }
    }
    Some((&*atlas, width, rows))
}

/// Tegra block-linear block height (as a power of two) for a surface `rows` high.
fn block_height_log2(rows: usize) -> u32 {
    let blocks = (rows / 8).max(1);
    let mut height = 1usize;
    while height < blocks {
        height *= 2;
    }
    height.min(16).trailing_zeros()
}

/// RGBA8 `linear` (width x rows) into `out` in Tegra block-linear order (`tools/crisp_skin.py`'s `swizzle_rgba8`).
fn swizzle(linear: &[u8], width: usize, rows: usize, out: &mut [u8]) -> Option<()> {
    let row_bytes = width * 4;
    let gobs_x = row_bytes.div_ceil(64);
    let block = 1usize << block_height_log2(rows);
    if out.len() != gobs_x * 64 * rows.next_multiple_of(8 * block) {
        return None;
    }
    out.fill(0);
    for y in 0..rows {
        let base = (y / (8 * block)) * 512 * block * gobs_x + ((y % (8 * block)) / 8) * 512;
        let yy = y % 8;
        let row = base + (yy / 2) * 64 + (yy % 2) * 16;
        let line = y * row_bytes;
        let mut xb = 0;
        while xb < row_bytes {
            let x = xb % 64;
            let at = row + (xb / 64) * 512 * block + (x / 32) * 256 + ((x % 32) / 16) * 32;
            let n = (row_bytes - xb).min(16);
            out.get_mut(at..at + n)?.copy_from_slice(linear.get(line + xb..line + xb + n)?);
            xb += 16;
        }
    }
    Some(())
}

/// Draw set `k` into `out`, the texture's block-linear pixel data, which must be `width` x `rows`.
pub fn draw_texture(p: &VectorProgram, k: usize, width: usize, rows: usize, scratch: &mut VectorScratch, inflate: &mut DecompressorOxide, out: &mut [u8]) -> Option<()> {
    let (atlas, w, h) = draw_set(p, k, scratch, inflate)?;
    if (w, h) != (width, rows) {
        return None;
    }
    swizzle(atlas, w, h, out)
}
