"""Build the textured skins from their original art, pre-scaled to exactly the size the overlay draws them.

    python3 tools/crisp_skin.py build     resample, pack and write every generated file
    python3 tools/crisp_skin.py check     regenerate in memory and fail on any difference from the committed files
    python3 tools/crisp_skin.py report    how closely each pressed sprite reproduces the original pressed look

Up to v0.4.0 the skins were full-resolution textures (the Switch pad 1280 x 968) that the game drew at 0.231 of
their size through a bilinear sampler: 4.3 texels per pixel, 6.5 in handheld. That minification was the blur. The
art is unchanged here. It is scaled once, offline, with a Lanczos filter in linear light and premultiplied alpha,
to the pixel sizes v0.4.0 drew it at, and the plugin draws the result one texel per pixel.

Inputs: `assets/skins/<skin>.json`, the v0.4.0 geometry in the skin's own units (each control's image, centre,
size and a stick's travel; the skin's root scale; a released button's opacity and a pressed one's scale), and the
full-resolution originals `<SGPO_ORIGINAL_SKINS>/<source>/<image>.png`. The originals are not in the repository;
without them `check` still compares the blob, the table and the packing with the committed atlases.

A set is one skin at one HUD size (`regular`: P1's parts at 0.55; `compact`: the five-to-eight-player parts at
0.5) and one output height. Its scale is parts scale x root scale x height / 1080 output pixels per skin unit,
with the skin's origin on a whole pixel, as v0.4.0 had it. Three kinds of sprite come out of it:

    background   the pad with every button's released look (the button's image at 70/255) blended in
    a button     drawn only while pressed: the sprite which, over that background, gives the original pressed
                 look (the image at full opacity and 1.05 of its size, the other buttons released)
    a stick      the cap at its rest position; the plugin moves it in whole output pixels

Every sprite's edges are whole output pixels, so a pane is `pixels x 1080 / height` layout units.

Outputs:
    assets/skins/<file>-<height>.png          the atlas for one set (RGBA, straight alpha)
    assets/skins/<file>-<height>.atlas.json   each pane's rectangle in that atlas
    assets/skins/sgpo-skins.bin               the skin blob the plugin embeds (format below)
    src/skin_crisp.rs                         the sets' element tables

Blob (little-endian), read by `crates/sgpo-layout-merge` (`SkinBlob`):
    0x00 b"SGPOSKN2"
    0x08 u16 pics, u16 pic_len, u16 mat_len, u16 mat_texmap_offset
    0x10 u32 data_len, u32 zlib_len, u32 data_align, u16 mats, u16 textures
    0x20 textures * 32-byte NUL-padded texture names (also the txl1 names)
         pics * pic_len   pic1 sections; the u16 at 0x64 is the material's index within the blob
         mats * mat_len   mat1 entries; the u16 at mat_texmap_offset is the texture's index within the blob
         textures * 0xA0  BRTI headers, size and pointer fields zero
         zlib_len         zlib stream of the pixel data, each texture at the next data_align boundary

Needs Pillow.
"""
import io
import json
import math
import os
import struct
import sys
import zlib
from array import array
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SKINS = ROOT / 'assets' / 'skins'
SKIN_FILES = ('switch_pro', 'gamecube')
SET_NAMES = ('regular', 'compact')
HEIGHTS = (1080, 720)
GUTTER = 2
PIC_LEN = 136
MAT_LEN = 84
MAT_TEXMAP = 44
BRTI_LEN = 0xA0
DATA_ALIGN = 512
FORMAT_RGBA8_SRGB = 0x0B06
MAGIC = b'SGPOSKN2'
BLOB = SKINS / 'sgpo-skins.bin'            # with the pixels: what the tests compare the plugin's drawing with
LITE = SKINS / 'sgpo-skins-vec.bin'        # the same without pixel data: what the plugin embeds
PROGRAM = SKINS / 'sgpo-skins.vec'         # what the plugin draws the pixels from (`vec_program.py`)
TABLE = ROOT / 'src' / 'skin_crisp.rs'
BUILDERS = {'static': 'crisp_static', 'released': 'crisp_released', 'pressed': 'crisp_button', 'stick': 'crisp_stick'}
ORIGINALS_ENV = 'SGPO_ORIGINAL_SKINS'
MARGIN = 32
TO_LINEAR = [v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in range(256)]


class OriginalsUnavailable(Exception):
    """The full-resolution originals are not on this machine: nothing can be resampled here."""


def originals():
    path = os.environ.get(ORIGINALS_ENV)
    if not path or not Path(path).is_dir():
        raise OriginalsUnavailable(f'{ORIGINALS_ENV} does not name a folder')
    return Path(path)


# A skin with `assets/skins/<name>.vec.json` is drawn from that vector file on the pixel grid (`vec_raster.py`)
# instead of being resampled from its original pictures. Its letters are drawn at full strength.
LETTERS_FULL_STRENGTH = True
VECTOR_MARGIN = 1    # pixels a vector skin's pane grows on every side: a fitted shape may sit half a pixel out


# An analog trigger (`"analog": true`) is drawn at a size that grows with its travel, and a sprite is one size.
# It has three: the released one up to the first travel below, a middle one (pane `<name>_m`, halfway between
# the released and the pressed size) up to the second, and the pressed one from there.
TRAVEL = (0.25, 0.75)


def mid_scale(spec):
    return (1 + spec['pressed_scale']) / 2


def load_skin(name):
    spec = json.loads((SKINS / f'{name}.json').read_text())
    for control in spec['controls']:
        if control.get('analog') and not control.get('split'):
            raise SystemExit(f"{name}: analog control {control['pane']} must be split")
    vector = SKINS / f'{name}.vec.json'
    spec['vector'] = json.loads(vector.read_text())['pictures'] if vector.exists() else None
    for group in spec['sets'].values():
        for prefix in group['prefix'].values():
            for control in spec['controls']:
                if len(prefix + control['pane']) > 23:
                    raise SystemExit(f"{name}: pane name {prefix + control['pane']} is longer than 23 bytes")
    return spec


def sets():
    """Every (spec, set name, height), in blob order: the regular sets of each skin, then the compact ones."""
    specs = [load_skin(name) for name in SKIN_FILES]
    return [(spec, name, height) for name in SET_NAMES for spec in specs for height in HEIGHTS]


def pixels_per_unit(spec, set_name, height):
    return spec['sets'][set_name]['parts_scale'] * spec['root_scale'] * height / 1080


def rect(control, k, scale=1.0):
    """The control's rectangle in output pixels from the skin's origin, y down: left, top, right, bottom."""
    (cx, cy), (w, h) = control['centre'], control['size']
    return ((cx - w * scale / 2) * k, -(cy + h * scale / 2) * k, (cx + w * scale / 2) * k, -(cy - h * scale / 2) * k)


def bounds(*rects):
    """The whole-pixel rectangle that holds every rectangle given."""
    return (math.floor(min(r[0] for r in rects) + 1e-9), math.floor(min(r[1] for r in rects) + 1e-9),
            math.ceil(max(r[2] for r in rects) - 1e-9), math.ceil(max(r[3] for r in rects) - 1e-9))


def geometry(spec, set_name, height):
    """Every pane of the set, in draw order: (control, pane name, role, rectangle in whole output pixels from the
    skin's origin). No image is needed. Roles: `static` (the background), `released` (a split button's released
    look, pane `<name>_u`), `mid` (an analog trigger half pressed, pane `<name>_m`), `pressed` and `stick`."""
    k = pixels_per_unit(spec, set_name, height)
    baked = [c for c in spec['controls'] if c['kind'] == 'button' and not c.get('split')]
    out = []
    for control in spec['controls']:
        name = control['pane']
        if control['kind'] == 'static':
            out.append((control, name, 'static', bounds(rect(control, k), *(rect(b, k) for b in baked))))
        elif control['kind'] == 'button':
            if control.get('split'):
                out.append((control, name + '_u', 'released', bounds(rect(control, k))))
            if control.get('analog'):
                out.append((control, name + '_m', 'mid', bounds(rect(control, k), rect(control, k, mid_scale(spec)))))
            out.append((control, name, 'pressed', bounds(rect(control, k), rect(control, k, spec['pressed_scale']))))
        else:
            out.append((control, name, 'stick', bounds(rect(control, k))))
    if spec.get('vector'):
        m = VECTOR_MARGIN
        out = [(c, n, role, (b[0] - m, b[1] - m, b[2] + m, b[3] + m)) for c, n, role, b in out]
    return out


# --- images in linear light, premultiplied alpha ---------------------------------------------------------------

class Layer:
    """RGBA floats (linear light, premultiplied) over the pixel rectangle `box` = left, top, right, bottom."""

    def __init__(self, box, channels):
        self.box = box
        self.channels = channels

    @property
    def size(self):
        return self.box[2] - self.box[0], self.box[3] - self.box[1]


class Original:
    """A full-resolution image as four float planes with a transparent margin, ready to resample."""

    def __init__(self, path):
        image = Image.open(path).convert('RGBA')
        self.size = image.size
        data = image.tobytes()
        alpha = [v / 255 for v in data[3::4]]
        self.planes = []
        for channel in range(3):
            self.planes.append(self._plane(array('f', [TO_LINEAR[v] * a for v, a in zip(data[channel::4], alpha)])))
        self.planes.append(self._plane(array('f', alpha)))

    def _plane(self, values):
        width, height = self.size
        plane = Image.new('F', (width + 2 * MARGIN, height + 2 * MARGIN), 0.0)
        plane.paste(Image.frombytes('F', self.size, values.tobytes()), (MARGIN, MARGIN))
        return plane

    def resample(self, where, box):
        """The whole image laid over the rectangle `where` (floats, output pixels), as the pixels of `box`."""
        width, height = self.size
        sx, sy = width / (where[2] - where[0]), height / (where[3] - where[1])
        source = (MARGIN + (box[0] - where[0]) * sx, MARGIN + (box[1] - where[1]) * sy,
                  MARGIN + (box[2] - where[0]) * sx, MARGIN + (box[3] - where[1]) * sy)
        size = (box[2] - box[0], box[3] - box[1])
        planes = [list(plane.resize(size, Image.LANCZOS, box=source).get_flattened_data()) for plane in self.planes]
        alpha = [min(1.0, max(0.0, a)) for a in planes[3]]
        return Layer(box, [[min(a, max(0.0, v)) for v, a in zip(plane, alpha)] for plane in planes[:3]] + [alpha])


def blank(box):
    count = (box[2] - box[0]) * (box[3] - box[1])
    return Layer(box, [[0.0] * count for _ in range(4)])


def over(target, layer, opacity=1.0):
    """Blend `layer` at `opacity` over `target`, in place, where they overlap."""
    left, top = max(target.box[0], layer.box[0]), max(target.box[1], layer.box[1])
    right, bottom = min(target.box[2], layer.box[2]), min(target.box[3], layer.box[3])
    if left >= right or top >= bottom:
        return
    tw, lw = target.size[0], layer.size[0]
    for y in range(top, bottom):
        t0 = (y - target.box[1]) * tw + left - target.box[0]
        l0 = (y - layer.box[1]) * lw + left - layer.box[0]
        keep = [1.0 - a * opacity for a in layer.channels[3][l0:l0 + right - left]]
        for channel in range(4):
            source, dest = layer.channels[channel], target.channels[channel]
            dest[t0:t0 + right - left] = [s * opacity + d * q for s, d, q in
                                          zip(source[l0:l0 + right - left], dest[t0:t0 + right - left], keep)]


def crop(layer, box):
    out = blank(box)
    over(out, layer)
    return out


def to_srgb(value):
    return 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055


def to_image(layer):
    """Straight-alpha sRGB RGBA8; a fully transparent pixel is zero."""
    out = bytearray()
    for r, g, b, a in zip(*layer.channels):
        alpha = round(a * 255)
        if alpha == 0:
            out += b'\0\0\0\0'
        else:
            out += bytes(min(255, max(0, round(255 * to_srgb(min(1.0, v / a))))) for v in (r, g, b)) + bytes((alpha,))
    return Image.frombytes('RGBA', layer.size, bytes(out))


def from_image(image, box):
    """The layer the game composes from a sprite's RGBA8 pixels."""
    data = image.tobytes()
    alpha = [v / 255 for v in data[3::4]]
    return Layer(box, [[TO_LINEAR[v] * a for v, a in zip(data[channel::4], alpha)] for channel in range(3)] + [alpha])


# --- the original look, and the sprites that reproduce it ------------------------------------------------------

class Scene:
    """One set's original art, resampled layer by layer onto the output pixel grid."""

    def __init__(self, spec, set_name, height, source=None):
        self.spec, self.set_name, self.height = spec, set_name, height
        self.k = pixels_per_unit(spec, set_name, height)
        self.entries = geometry(spec, set_name, height)
        self.source = source if source is not None else {}
        if spec.get('vector') and source is None:
            import vec_raster
            fitter = vec_raster.Fitter(spec['vector'], spec, set_name, height, LETTERS_FULL_STRENGTH)
            self.source = {name: vec_raster.VectorPicture(picture, fitter) for name, picture in spec['vector'].items()}
        for control in spec['controls']:
            if control['image'] not in self.source:
                self.source[control['image']] = Original(originals() / spec['source'] / f"{control['image']}.png")
        self.layers = {}

    def layer(self, control, scale=1.0):
        key = (control['pane'], scale)
        if key not in self.layers:
            where = rect(control, self.k, scale)
            self.layers[key] = self.source[control['image']].resample(where, bounds(where))
        return self.layers[key]

    def look(self, box, pressed=None, sticks=False, only=None, scale=None):
        """What v0.4.0 drew in `box`: the pad, then each button in table order (released: its image at
        `released_alpha`; `pressed`: at full opacity and `pressed_scale`, or `scale` when given), then the stick
        caps if asked for. `only`, when given, tells which buttons to draw."""
        out = blank(box)
        released = self.spec['released_alpha'] / 255
        for control in self.spec['controls']:
            if control['kind'] == 'static':
                over(out, self.layer(control))
            elif control['kind'] == 'button':
                if only is not None and not only(control):
                    continue
                if control['pane'] == pressed:
                    over(out, self.layer(control, scale or self.spec['pressed_scale']))
                else:
                    over(out, self.layer(control), released)
            elif sticks:
                over(out, self.layer(control))
        return out

    def sprites(self):
        """(pane name, image) per pane in draw order.

        The background holds the released look of every button that is not split. A pressed sprite is solved
        against what is under it when it is drawn (the background and the released sprites of the split buttons
        before it) so that the result is v0.4.0's picture with that button pressed. An analog trigger's middle
        sprite is solved the same way, for the trigger at its middle size."""
        order = [control['pane'] for control in self.spec['controls']]
        released = self.spec['released_alpha'] / 255
        out, under = [], None
        for control, name, role, box in self.entries:
            if role == 'static':
                image = to_image(self.look(box, only=lambda c: not c.get('split')))
                under = from_image(image, box)
            elif role in ('released', 'stick'):
                image = to_image(crop(self.layer(control), box))
            else:
                here = order.index(control['pane'])
                earlier = [c for c in self.spec['controls'][:here] if c.get('split')]
                below = crop(under, box)
                for other in earlier:
                    over(below, from_image(to_image(crop(self.layer(other), bounds(rect(other, self.k)))),
                                           bounds(rect(other, self.k))), released)
                want = self.look(box, pressed=control['pane'], scale=mid_scale(self.spec) if role == 'mid' else None,
                                 only=lambda c: not c.get('split') or order.index(c['pane']) <= here)
                image = to_image(solve(below, want))
            out.append((name, image))
        return out

    def drawn(self, sprites, box, pressed=None):
        """What the plugin draws in `box` from `sprites` with `pressed` held (the stick caps left out)."""
        out = blank(box)
        released = self.spec['released_alpha'] / 255
        images = dict(sprites)
        for control, name, role, pane_box in self.entries:
            layer = from_image(images[name], pane_box)
            if role == 'static':
                over(out, layer)
            elif role == 'released' and control['pane'] != pressed:
                over(out, layer, released)
            elif role == 'pressed' and control['pane'] == pressed:
                over(out, layer)
        return out

    def errors(self, sprites):
        """The largest difference from v0.4.0's picture, in 8-bit sRGB steps over a black and a white backdrop:
        with nothing pressed (`released`) and with each button pressed alone."""
        whole = bounds(*(box for _, _, _, box in self.entries))
        out = {'released': difference(self.drawn(sprites, whole), self.look(whole))}
        for control, name, role, box in self.entries:
            if role == 'pressed':
                out[name] = difference(self.drawn(sprites, box, name), self.look(box, pressed=name))
        return out


def solve(under, want):
    """The layer which, blended over `under`, gives `want` over any backdrop (clamped where none exists)."""
    out = blank(want.box)
    for index, (ua, wa) in enumerate(zip(under.channels[3], want.channels[3])):
        colours = [(under.channels[c][index], want.channels[c][index]) for c in range(3)]
        # `under` is what the 8-bit sprites below already show, so a difference that rounds to one 8-bit step or less is
        # their rounding and not a change this sprite makes. A sprite pixel there would repeat the released look
        # of whatever lies under it, and hide a neighbouring button that is pressed at the same time.
        if abs(wa - ua) * 255 < 1.5 and all(
                abs(to_srgb(min(1.0, w + (1 - wa) * backdrop)) - to_srgb(min(1.0, u + (1 - ua) * backdrop))) * 255 < 1.5
                for u, w in colours for backdrop in (0.0, 1.0)):
            continue
        # One opacity lets the same share of the backdrop through. A sprite can only add light up to its own
        # opacity and only remove what it covers, so where the colours need more, the opacities that would make
        # each colour exact are tried too, and the one with the smallest visible error wins.
        candidates = [1.0 if ua > 1 - 1e-6 else max(0.0, 1 - (1 - wa) / (1 - ua))]
        for u, w in colours:
            if w > u and u < 1:
                candidates.append((w - u) / (1 - u))
            elif w < u:
                candidates.append(1 - w / u)
        best = None
        for alpha in candidates:
            alpha = min(1.0, max(0.0, alpha))
            sprite = [min(alpha, max(0.0, w - (1 - alpha) * u)) for u, w in colours]
            through = (1 - alpha) * (1 - ua)
            error = max(abs(to_srgb(min(1.0, p + (1 - alpha) * u + through * backdrop))
                            - to_srgb(min(1.0, w + (1 - wa) * backdrop)))
                        for p, (u, w) in zip(sprite, colours) for backdrop in (0.0, 1.0))
            if best is None or error < best[0]:
                best = (error, alpha, sprite)
        out.channels[3][index] = best[1]
        for c in range(3):
            out.channels[c][index] = best[2][c]
    return out


def difference(got, want):
    """The largest difference between two layers, in 8-bit sRGB steps, each seen over a black and over a white
    backdrop."""
    worst = 0.0
    for index in range(len(want.channels[3])):
        for backdrop in (0.0, 1.0):
            for c in range(3):
                a = got.channels[c][index] + (1 - got.channels[3][index]) * backdrop
                b = want.channels[c][index] + (1 - want.channels[3][index]) * backdrop
                worst = max(worst, abs(to_srgb(min(1.0, a)) - to_srgb(min(1.0, b))) * 255)
    return round(worst, 2)


def pack(sizes):
    """Shelf-pack rectangles in order: the first at (0, 0), the rest on shelves below it with a gutter.

    Returns the atlas size and each rectangle's top-left corner."""
    width = max(w for w, _ in sizes)
    width += -width % 4
    places = [(0, 0)]
    x, y, shelf = 0, sizes[0][1] + GUTTER, 0
    for w, h in sizes[1:]:
        if x and x + w > width:
            x, y, shelf = 0, y + shelf + GUTTER, 0
        places.append((x, y))
        x += w + GUTTER
        shelf = max(shelf, h)
    return (width, y + shelf), places


def atlas(scene):
    """The packed atlas image for one set, each pane's rectangle in it, and its differences from v0.4.0's look."""
    items = scene.sprites()
    (width, rows), places = pack([image.size for _, image in items])
    sheet = Image.new('RGBA', (width, rows), (0, 0, 0, 0))
    rects = {}
    for (name, image), (x, y) in zip(items, places):
        sheet.paste(image, (x, y))
        rects[name] = [x, y, image.width, image.height]
    return sheet, rects, scene.errors(items)


# --- the blob ---------------------------------------------------------------------------------------------------

def block_height_log2(rows):
    """Tegra block-linear block height for a surface `rows` high (in blocks of 8 rows), as BNTX tools pick it."""
    blocks = max(1, rows // 8)
    height = 1
    while height < blocks:
        height *= 2
    return min(16, height).bit_length() - 1


def swizzle_rgba8(image):
    """RGBA8 pixels in Tegra block-linear order, and the block-height exponent.

    The inverse of the read in the playbook's `tools/assets/bntx_view.py`: 64-byte by 8-row GOBs, `block height`
    GOBs per block."""
    width, rows = image.size
    linear = image.tobytes()
    row_bytes = width * 4
    gobs_x = (row_bytes + 63) // 64
    log2 = block_height_log2(rows)
    block = 1 << log2
    out = bytearray(gobs_x * 64 * (rows + -rows % (8 * block)))
    for y in range(rows):
        base = (y // (8 * block)) * 512 * block * gobs_x + ((y % (8 * block)) // 8) * 512
        yy = y % 8
        row = base + (yy // 2) * 64 + (yy % 2) * 16
        line = y * row_bytes
        for xb in range(0, row_bytes, 16):
            x = xb % 64
            at = row + (xb // 64) * 512 * block + (x // 32) * 256 + ((x % 32) // 16) * 32
            out[at:at + min(16, row_bytes - xb)] = linear[line + xb:line + min(xb + 16, row_bytes)]
    return bytes(out), log2


def deswizzle_rgba8(data, width, rows, log2):
    """The reverse of `swizzle_rgba8`, for checks."""
    row_bytes = width * 4
    gobs_x = (row_bytes + 63) // 64
    block = 1 << log2
    out = bytearray(row_bytes * rows)
    for y in range(rows):
        base = (y // (8 * block)) * 512 * block * gobs_x + ((y % (8 * block)) // 8) * 512
        yy = y % 8
        row = base + (yy // 2) * 64 + (yy % 2) * 16
        for xb in range(0, row_bytes, 16):
            x = xb % 64
            at = row + (xb // 64) * 512 * block + (x // 32) * 256 + ((x % 32) // 16) * 32
            n = min(16, row_bytes - xb)
            out[y * row_bytes + xb:y * row_bytes + xb + n] = data[at:at + n]
    return Image.frombytes('RGBA', (width, rows), bytes(out))


def pic1(name, centre, size, material, uv):
    """A `pic1` pane as `tools/sgpo_installer` writes its skin panes: hidden (alpha 0) until the plugin shows it."""
    section = bytearray(PIC_LEN)
    section[0:4] = b'pic1'
    struct.pack_into('<I', section, 4, PIC_LEN)
    section[0x08:0x0C] = bytes((1, 0, 0, 2))
    section[0x0C:0x0C + len(name)] = name.encode()
    struct.pack_into('<3f', section, 0x2C, centre[0], centre[1], 0.0)
    struct.pack_into('<2f', section, 0x44, 1.0, 1.0)
    struct.pack_into('<2f', section, 0x4C, *size)
    section[0x54:0x64] = b'\xff' * 16
    struct.pack_into('<HBB', section, 0x64, material, 1, 0)
    u0, v0, u1, v1 = uv
    struct.pack_into('<8f', section, 0x68, u0, v0, u1, v0, u0, v1, u1, v1)
    return bytes(section)


def mat1_entry(name, texture):
    """A one-texture material: white, clamped, linear filtering, identity texture matrix."""
    entry = bytearray(MAT_LEN)
    entry[0:len(name)] = name.encode()
    struct.pack_into('<I', entry, 0x1C, 0x15)
    entry[0x20:0x24] = bytes((0, 2, 4, 8))
    entry[0x28:0x2C] = b'\xff' * 4
    struct.pack_into('<HBB', entry, MAT_TEXMAP, texture, 4, 4)
    struct.pack_into('<5f', entry, 0x30, 0.0, 0.0, 0.0, 1.0, 1.0)
    return bytes(entry)


def brti(width, rows, log2, size):
    """A BRTI header for one RGBA8 sRGB mip; the merge fills the size and pointer fields."""
    header = bytearray(BRTI_LEN)
    header[0:4] = b'BRTI'
    header[0x10:0x18] = bytes((1, 2, 0, 0, 0, 0, 1, 0))
    struct.pack_into('<IIIiiIII', header, 0x18, 1, FORMAT_RGBA8_SRGB, 0x20, width, rows, 1, 1, log2)
    header[0x38:0x3C] = bytes((7, 0, 1, 0))
    struct.pack_into('<II', header, 0x50, size, DATA_ALIGN)
    header[0x58:0x5C] = bytes((2, 3, 4, 5))
    struct.pack_into('<I', header, 0x5C, 1)
    return bytes(header)


def panes(spec, set_name, height):
    """(control, pane name, role, centre, size, travel) per pane in layout units from the skin root, y up."""
    unit = 1080 / height
    travel = spec['sets'][set_name]['parts_scale'] * spec['root_scale']
    out = []
    for control, name, role, (left, top, right, bottom) in geometry(spec, set_name, height):
        move = tuple(v * travel for v in control['move']) if role == 'stick' else None
        out.append((control, name, role, ((left + right) / 2 * unit, -(top + bottom) / 2 * unit),
                    ((right - left) * unit, (bottom - top) * unit), move))
    return out


def build_blob(atlases, with_pixels=True):
    """The blob from `atlases`: one (spec, set name, height, image, rects) per set, in `sets()` order. Without
    `with_pixels` the pixel data is left out (its length stays): the plugin draws it."""
    names, pics, mats, headers, data = [], [], [], [], bytearray()
    for index, (spec, set_name, height, image, rects) in enumerate(atlases):
        group = spec['sets'][set_name]
        texture = group['texture'][str(height)]
        names.append(texture.encode())
        mats.append(mat1_entry('mat' + texture[3:], index))
        pixels, log2 = swizzle_rgba8(image)
        headers.append(brti(image.width, image.height, log2, len(pixels)))
        data += bytes(-len(data) % DATA_ALIGN)
        data += pixels
        for _, name, _, centre, size, _ in panes(spec, set_name, height):
            ax, ay, aw, ah = rects[name]
            uv = (ax / image.width, ay / image.height, (ax + aw) / image.width, (ay + ah) / image.height)
            pics.append(pic1(group['prefix'][str(height)] + name, centre, size, index, uv))
    packed = zlib.compress(bytes(data), 9) if with_pixels else b''
    out = bytearray(MAGIC)
    out += struct.pack('<HHHH', len(pics), PIC_LEN, MAT_LEN, MAT_TEXMAP)
    out += struct.pack('<IIIHH', len(data), len(packed), DATA_ALIGN, len(mats), len(names))
    for name in names:
        if not 9 < len(name) < 32:
            raise SystemExit(f'texture name {name!r} must be 10 to 31 bytes')
        out += name + bytes(32 - len(name))
    for chunk in (pics, mats, headers):
        out += b''.join(chunk)
    return bytes(out + packed)


def parse_blob(blob):
    """The blob's fields, with the pixel data inflated (for `check` and the tests)."""
    if blob[:8] != MAGIC:
        raise ValueError('not an SGPOSKN2 blob')
    pics, pic_len, mat_len, texmap = struct.unpack_from('<HHHH', blob, 8)
    data_len, zlib_len, align, mats, textures = struct.unpack_from('<IIIHH', blob, 16)
    at = 0x20
    names = [blob[at + 32 * k:at + 32 * (k + 1)].rstrip(b'\0').decode() for k in range(textures)]
    at += 32 * textures
    pic_list = [blob[at + pic_len * k:at + pic_len * (k + 1)] for k in range(pics)]
    at += pic_len * pics
    mat_list = [blob[at + mat_len * k:at + mat_len * (k + 1)] for k in range(mats)]
    at += mat_len * mats
    brtis = [blob[at + BRTI_LEN * k:at + BRTI_LEN * (k + 1)] for k in range(textures)]
    at += BRTI_LEN * textures
    data = zlib.decompress(blob[at:at + zlib_len])
    if len(data) != data_len or at + zlib_len != len(blob):
        raise ValueError('blob lengths disagree')
    images, cursor = [], 0
    for header in brtis:
        width, rows = struct.unpack_from('<ii', header, 0x24)
        log2, = struct.unpack_from('<I', header, 0x34)
        size, = struct.unpack_from('<I', header, 0x50)
        cursor += -cursor % align
        images.append(deswizzle_rgba8(data[cursor:cursor + size], width, rows, log2))
        cursor += size
    return {'names': names, 'pics': pic_list, 'mats': mat_list, 'brtis': brtis, 'images': images,
            'texmap': texmap, 'align': align, 'data_len': data_len}


def number(value):
    return repr(float(round(value, 6)))


def rust_table(atlases):
    """`src/skin_crisp.rs`: one element table per set."""
    lines = [
        '// Generated by `python3 tools/crisp_skin.py build` from assets/skins/*.json. Do not edit by hand.',
        '//',
        '// Positions and sizes are layout units from the skin root. Each set is the original art scaled offline to',
        '// the pixels it is drawn at, so every pane edge is a whole output pixel: 1 unit docked, 1.5 handheld.',
        '',
        'use crate::input::ControlId;',
        'use crate::skin::{',
        '    crisp_button, crisp_pressed, crisp_released, crisp_static, crisp_stick, crisp_travel,',
        '    crisp_travel_released, SkinElement,',
        '};',
    ]
    for spec, set_name, height, _, _ in atlases:
        group = spec['sets'][set_name]
        prefix = group['prefix'][str(height)]
        rows = panes(spec, set_name, height)
        lines += ['', '#[rustfmt::skip]',
                  f"pub(crate) const {group['table']}_{height}: [SkinElement; {len(rows)}] = ["]
        for control, name, role, (cx, cy), (w, h), move in rows:
            if control.get('analog'):
                # One element per part of the trigger's travel.
                ident = f"ControlId::{control['control']}, b\"{prefix}{name}\\0\""
                where = f"({number(cx)}, {number(cy)}), ({number(w)}, {number(h)}), {spec['released_alpha']}"
                if role == 'released':
                    lines.append(f'    crisp_travel_released({ident}, {where}, {number(TRAVEL[0])}),')
                else:
                    low, high = TRAVEL if role == 'mid' else (TRAVEL[1], 2.0)
                    lines.append(f'    crisp_travel({ident}, {where}, ({number(low)}, {number(high)})),')
                continue
            builder = BUILDERS[role] if role != 'pressed' or not control.get('split') else 'crisp_pressed'
            head = f"{builder}(ControlId::{control['control']}, b\"{prefix}{name}\\0\""
            place = f'{number(cx)}, {number(cy)}, {number(w)}, {number(h)}'
            if move:
                lines.append(f'    {head}, ({number(cx)}, {number(cy)}), ({number(w)}, {number(h)}), '
                             f'({number(move[0])}, {number(move[1])})),')
            elif builder in ('crisp_released', 'crisp_pressed'):
                lines.append(f"    {head}, {place}, {spec['released_alpha']}),")
            else:
                lines.append(f'    {head}, {place}),')
        lines.append('];')
    return '\n'.join(lines) + '\n'


def png_bytes(image):
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


def rect_json(spec, set_name, height, image, rects):
    return json.dumps({'skin': spec['skin'], 'set': set_name, 'height': height, 'size': list(image.size),
                       'panes': rects}, indent=1) + '\n'


def file_stem(spec, set_name, height):
    return f"{spec['sets'][set_name]['file']}-{height}"


def drawn():
    """The program file, and every set drawn from it by the reference renderer: (spec, set name, height, image,
    rects, residuals). The residuals are empty: these skins are drawn from vectors, not resampled."""
    import vec_program
    every = sets()
    for spec, _, _ in every:
        if not spec.get('vector'):
            raise SystemExit(f"{spec['skin']}: no assets/skins/<name>.vec.json; every skin is drawn from vectors")
    data, names = vec_program.build(every)
    program = vec_program.Program(data)
    out = []
    for k, (spec, set_name, height) in enumerate(every):
        image, rects = vec_program.render(program, k)
        out.append((spec, set_name, height, image, dict(zip(names[k], rects)), {}))
    return data, out


def rendered():
    return drawn()[1]


def committed():
    """The sets with the committed atlases and rectangles instead of a fresh resampling."""
    out = []
    for spec, set_name, height in sets():
        stem = file_stem(spec, set_name, height)
        image = Image.open(SKINS / f'{stem}.png').convert('RGBA')
        rects = json.loads((SKINS / f'{stem}.atlas.json').read_text())['panes']
        out.append((spec, set_name, height, image, rects))
    return out


def build():
    program, atlases = drawn()
    for spec, set_name, height, image, rects, _ in atlases:
        stem = file_stem(spec, set_name, height)
        (SKINS / f'{stem}.png').write_bytes(png_bytes(image))
        (SKINS / f'{stem}.atlas.json').write_text(rect_json(spec, set_name, height, image, rects))
        print(f'{stem}.png: {image.width}x{image.height}, {len(rects)} panes, pad {rects["background"][2:]} px')
    plain = [entry[:5] for entry in atlases]
    blob = build_blob(plain)
    BLOB.write_bytes(blob)
    LITE.write_bytes(build_blob(plain, with_pixels=False))
    PROGRAM.write_bytes(program)
    TABLE.write_text(rust_table(plain))
    parsed = parse_blob(blob)
    print(f"{BLOB.name}: {len(blob)} B; {len(parsed['pics'])} panes, {len(parsed['mats'])} materials, "
          f"{len(parsed['names'])} textures, {parsed['data_len']} B of pixels")
    print(f'{LITE.name}: {LITE.stat().st_size} B; {PROGRAM.name}: {len(program)} B')


def same_blob(a, b):
    left, right = parse_blob(a), parse_blob(b)
    return all(left[k] == right[k] for k in ('names', 'pics', 'mats', 'brtis', 'texmap', 'align', 'data_len')) and \
        all(x.tobytes() == y.tobytes() and x.size == y.size for x, y in zip(left['images'], right['images']))


def check():
    """Problems found comparing the committed generated files with a regeneration; empty when current."""
    problems = []
    kept = committed()
    program, fresh = drawn()
    if PROGRAM.read_bytes() != program:
        problems.append(f'{PROGRAM.name} differs from the vector files')
    if LITE.read_bytes() != build_blob(kept, with_pixels=False):
        problems.append(f'{LITE.name} differs from the atlases')
    for index, (spec, set_name, height, image, rects) in enumerate(kept):
        label = file_stem(spec, set_name, height)
        if fresh is not None:
            new_image, new_rects = fresh[index][3:5]
            if new_image.size != image.size or new_image.tobytes() != image.tobytes():
                problems.append(f'{label}.png differs from what the program draws')
            if new_rects != rects:
                problems.append(f'{label}.atlas.json differs from the packing')
        else:
            entries = geometry(spec, set_name, height)
            sizes = [(box[2] - box[0], box[3] - box[1]) for _, _, _, box in entries]
            (width, rows), places = pack(sizes)
            expected = {name: [x, y, w, h] for (_, name, _, _), (x, y), (w, h) in zip(entries, places, sizes)}
            if expected != rects or (width, rows) != image.size:
                problems.append(f'{label}.atlas.json or the atlas size differs from the packing')
    if not same_blob(BLOB.read_bytes(), build_blob(kept)):
        problems.append(f'{BLOB.name} differs from the atlases')
    if TABLE.read_text() != rust_table(kept):
        problems.append(f'{TABLE.relative_to(ROOT)} differs from the json')
    return problems


def report():
    print('The skins are drawn from vectors; how close they are to the original art is measured by '
          '`tools/vec_raster.py proof`.')


def main(argv):
    command = argv[1] if len(argv) > 1 else ''
    if command == 'build':
        build()
    elif command == 'check':
        problems = check()
        for problem in problems:
            print(problem)
        return 1 if problems else 0
    elif command == 'report':
        report()
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
