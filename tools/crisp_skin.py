"""Build the textured skins from the project's own SVG art, at exactly the size the overlay draws them.

    python3 tools/crisp_skin.py build     rasterise, pack and write every generated file
    python3 tools/crisp_skin.py check     regenerate in memory and fail on any difference from the committed files
    python3 tools/crisp_skin.py sheets <out dir>   contact sheets for review (not repository files)

Inputs (assets/skins/): `<skin>.svg` and `<skin>.json`. The SVG's units are 1080p pixels; `base` is the released
pad and every control has its own element id (`layer` in the json), rendered alone. Each control's `box` is
`x, y, w, h` from the canvas's top-left, in multiples of 3: 3 layout units are 3 pixels at 1080p and 2 at 720p,
so one pane geometry is pixel-exact at both output heights.

Outputs:
    assets/skins/<skin>-<height>.png          the atlas for one skin and output height (RGBA, straight alpha)
    assets/skins/<skin>-<height>.atlas.json   each pane's rectangle in that atlas
    assets/skins/sgpo-skins.bin               the skin blob the plugin embeds (format below)
    src/skin_crisp.rs                         the skins' element tables

Blob (little-endian), read by `crates/sgpo-layout-merge` (`SkinBlob`):
    0x00 b"SGPOSKN2"
    0x08 u16 pics, u16 pic_len, u16 mat_len, u16 mat_texmap_offset
    0x10 u32 data_len, u32 zlib_len, u32 data_align, u16 mats, u16 textures
    0x20 textures * 32-byte NUL-padded texture names (also the txl1 names)
         pics * pic_len   pic1 sections; the u16 at 0x64 is the material's index within the blob
         mats * mat_len   mat1 entries; the u16 at mat_texmap_offset is the texture's index within the blob
         textures * 0xA0  BRTI headers, size and pointer fields zero
         zlib_len         zlib stream of the pixel data, each texture at the next data_align boundary

Rasterising needs librsvg and cairo (the shared libraries, through ctypes) and Pillow; `check` without librsvg
compares everything but the SVG rendering itself.
"""
import ctypes
import ctypes.util
import io
import json
import math
import struct
import sys
import zlib
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SKINS = ROOT / 'assets' / 'skins'
SKIN_FILES = ('switch_pro', 'gamecube')
HEIGHTS = (1080, 720)
GRID = 3
GUTTER = 2
PIC_LEN = 136
MAT_LEN = 84
MAT_TEXMAP = 44
BRTI_LEN = 0xA0
DATA_ALIGN = 512
FORMAT_RGBA8_SRGB = 0x0B06
MAGIC = b'SGPOSKN2'
BLOB = SKINS / 'sgpo-skins.bin'
TABLE = ROOT / 'src' / 'skin_crisp.rs'
BUILDERS = {'static': 'crisp_static', 'button': 'crisp_button', 'stick': 'crisp_stick'}


def load_skin(name):
    spec = json.loads((SKINS / f'{name}.json').read_text())
    spec['file'] = name
    width, height = spec['canvas']
    if width % (2 * GRID) or height % (2 * GRID):
        raise SystemExit(f'{name}: canvas {width}x{height} is not a multiple of {2 * GRID}')
    for control in spec['controls']:
        x, y, w, h = control['box']
        if any(v % GRID for v in (x, y, w, h)) or x < 0 or y < 0 or x + w > width or y + h > height:
            raise SystemExit(f"{name}: {control['pane']} box {control['box']} is off the {GRID}-unit grid or the canvas")
        if any(v % GRID for v in control.get('move', ())):
            raise SystemExit(f"{name}: {control['pane']} move {control['move']} is off the {GRID}-unit grid")
        for height_key in spec['prefix'].values():
            if len(height_key + control['pane']) > 23:
                raise SystemExit(f"{name}: pane name {height_key + control['pane']} is longer than 23 bytes")
    return spec


def scaled(value, height):
    """A 1080p length in output pixels at `height` (exact: boxes are multiples of 3)."""
    number = value * height
    if number % 1080:
        raise SystemExit(f'{value} units is not a whole number of pixels at {height}p')
    return int(number // 1080)


class RsvgUnavailable(Exception):
    """librsvg or cairo is not installed: the SVGs cannot be rendered here."""


class _Rect(ctypes.Structure):
    _fields_ = [(name, ctypes.c_double) for name in ('x', 'y', 'width', 'height')]


def _libraries():
    """librsvg, cairo and gobject through ctypes (no Python binding needed)."""
    found = {}
    for key, name in (('rsvg', 'rsvg-2'), ('cairo', 'cairo'), ('gobject', 'gobject-2.0')):
        path = ctypes.util.find_library(name)
        if path is None:
            raise RsvgUnavailable(f'lib{name} not found')
        found[key] = ctypes.CDLL(path)
    rsvg, cairo, gobject = found['rsvg'], found['cairo'], found['gobject']
    pointer = ctypes.c_void_p
    rsvg.rsvg_handle_new_from_file.restype = pointer
    rsvg.rsvg_handle_new_from_file.argtypes = [ctypes.c_char_p, ctypes.POINTER(pointer)]
    rsvg.rsvg_handle_render_layer.restype = ctypes.c_int
    rsvg.rsvg_handle_render_layer.argtypes = [pointer, pointer, ctypes.c_char_p, ctypes.POINTER(_Rect),
                                              ctypes.POINTER(pointer)]
    rsvg.rsvg_handle_has_sub.restype = ctypes.c_int
    rsvg.rsvg_handle_has_sub.argtypes = [pointer, ctypes.c_char_p]
    cairo.cairo_image_surface_create.restype = pointer
    cairo.cairo_image_surface_create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    cairo.cairo_create.restype = pointer
    cairo.cairo_create.argtypes = [pointer]
    cairo.cairo_image_surface_get_data.restype = ctypes.POINTER(ctypes.c_ubyte)
    cairo.cairo_image_surface_get_data.argtypes = [pointer]
    cairo.cairo_image_surface_get_stride.restype = ctypes.c_int
    cairo.cairo_image_surface_get_stride.argtypes = [pointer]
    for call in (cairo.cairo_surface_flush, cairo.cairo_destroy, cairo.cairo_surface_destroy, gobject.g_object_unref):
        call.restype = None
        call.argtypes = [pointer]
    return rsvg, cairo, gobject


def renderer_versions():
    """librsvg's and cairo's versions, for PROVENANCE.md."""
    rsvg, cairo, _ = _libraries()
    numbers = [ctypes.c_uint.in_dll(rsvg, f'rsvg_{part}_version').value for part in ('major', 'minor', 'micro')]
    cairo.cairo_version_string.restype = ctypes.c_char_p
    return '.'.join(map(str, numbers)), cairo.cairo_version_string().decode()


def render_layer(spec, layer, height):
    """One SVG element alone, on the whole canvas at `height`, as straight-alpha RGBA."""
    rsvg, cairo, gobject = _libraries()
    width, rows = (scaled(v, height) for v in spec['canvas'])
    handle = rsvg.rsvg_handle_new_from_file(str(SKINS / spec['svg']).encode(), None)
    if not handle:
        raise SystemExit(f"{spec['svg']}: librsvg could not read it")
    surface = cairo.cairo_image_surface_create(0, width, rows)  # CAIRO_FORMAT_ARGB32
    context = cairo.cairo_create(surface)
    try:
        if not rsvg.rsvg_handle_has_sub(handle, f'#{layer}'.encode()):
            raise SystemExit(f"{spec['svg']}: no element with id {layer}")
        viewport = _Rect(0, 0, width, rows)
        if not rsvg.rsvg_handle_render_layer(handle, context, f'#{layer}'.encode(), ctypes.byref(viewport), None):
            raise SystemExit(f"{spec['svg']}: rendering {layer} failed")
        cairo.cairo_surface_flush(surface)
        stride = cairo.cairo_image_surface_get_stride(surface)
        data = ctypes.string_at(cairo.cairo_image_surface_get_data(surface), stride * rows)
    finally:
        cairo.cairo_destroy(context)
        cairo.cairo_surface_destroy(surface)
        gobject.g_object_unref(handle)
    return Image.frombuffer('RGBa', (width, rows), data, 'raw', 'BGRa', stride, 1).convert('RGBA')


def sprites(spec, height):
    """Each control's sprite at `height`: (control, image), in draw order."""
    out = []
    for control in spec['controls']:
        x, y, w, h = (scaled(v, height) for v in control['box'])
        out.append((control, render_layer(spec, control['layer'], height).crop((x, y, x + w, y + h))))
    return out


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


def atlas(spec, height):
    """The packed atlas image for one skin and height, and each pane's rectangle in it."""
    items = sprites(spec, height)
    (width, rows), places = pack([image.size for _, image in items])
    sheet = Image.new('RGBA', (width, rows), (0, 0, 0, 0))
    rects = {}
    for (control, image), (x, y) in zip(items, places):
        sheet.paste(image, (x, y))
        rects[control['pane']] = [x, y, image.width, image.height]
    return sheet, rects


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


def sets():
    normal = [(load_skin(name), height) for name in SKIN_FILES for height in HEIGHTS]
    return normal + [(compact_switch(height), height) for height in HEIGHTS]


def compact_switch(height):
    """Rasterise the same SVG into the compact HUD's actual viewport, never resize an atlas."""
    spec = load_skin('switch_pro')
    w, h = spec['canvas']
    width = round(269 * height / 1080)
    rows = round(width * h / w)
    scale = min(width / w, rows / h)  # librsvg's default xMidYMid meet
    dx, dy = (width - w * scale) / 2, (rows - h * scale) / 2
    unit = 1080 / height
    for control in spec['controls']:
        x, y, cw, ch = control['box']
        left, top = math.floor(x * scale + dx), math.floor(y * scale + dy)
        right, bottom = math.ceil((x + cw) * scale + dx), math.ceil((y + ch) * scale + dy)
        if control['pane'] == 'background':
            left, top, right, bottom = 0, 0, width, rows
        control['box'] = [n * unit for n in (left, top, right - left, bottom - top)]
        if 'move' in control:
            control['move'] = [round(v * scale) * unit for v in control['move']]
    spec.update(file='switch_pro-compact', table='SWITCH_PRO_COMPACT',
                prefix={'1080': 'sgpo_c10_', '720': 'sgpo_c72_'},
                texture={'1080': 'tex_sgpo_c10', '720': 'tex_sgpo_c72'},
                canvas=(width * unit, rows * unit),
                anchor=((width // 2) * unit, (rows // 2) * unit))
    return spec


def centre(spec, control):
    # The anchor, not necessarily the canvas midpoint for odd rasters, lands on a whole pixel.
    ox, oy = spec.get('anchor', (spec['canvas'][0] / 2, spec['canvas'][1] / 2))
    x, y, w, h = control['box']
    return x + w / 2 - ox, oy - (y + h / 2)


def build_blob(atlases):
    """The blob from `atlases`: one (spec, height, image, rects) per set, in `sets()` order."""
    names, pics, mats, headers, data = [], [], [], [], bytearray()
    for index, (spec, height, image, rects) in enumerate(atlases):
        texture = spec['texture'][str(height)]
        names.append(texture.encode())
        mats.append(mat1_entry('mat' + texture[3:], index))
        pixels, log2 = swizzle_rgba8(image)
        headers.append(brti(image.width, image.height, log2, len(pixels)))
        data += bytes(-len(data) % DATA_ALIGN)
        data += pixels
        for control in spec['controls']:
            w, h = control['box'][2:]
            ax, ay, aw, ah = rects[control['pane']]
            uv = (ax / image.width, ay / image.height, (ax + aw) / image.width, (ay + ah) / image.height)
            pics.append(pic1(spec['prefix'][str(height)] + control['pane'], centre(spec, control), (w, h), index, uv))
    packed = zlib.compress(bytes(data), 9)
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


def rust_table(atlases):
    """`src/skin_crisp.rs`: one element table per skin and output height."""
    lines = [
        '// Generated by `python3 tools/crisp_skin.py build` from assets/skins/*.json. Do not edit by hand.',
        '//',
        '// Dimensions are layout units. Each output uses a native raster and whole-pixel pane edges.',
        '',
        'use crate::input::ControlId;',
        'use crate::skin::{crisp_button, crisp_static, crisp_stick, SkinElement};',
    ]
    for spec, height, _, _ in atlases:
        prefix = spec['prefix'][str(height)]
        lines += ['', '#[rustfmt::skip]',
                  f"pub(crate) const {spec['table']}_{height}: [SkinElement; {len(spec['controls'])}] = ["]
        for control in spec['controls']:
            w, h = map(float, control['box'][2:])
            cx, cy = centre(spec, control)
            head = f"{BUILDERS[control['kind']]}(ControlId::{control['control']}, b\"{prefix}{control['pane']}\\0\""
            if control['kind'] == 'stick':
                mx, my = control['move']
                lines.append(f'    {head}, ({cx}, {cy}), ({w}, {h}), ({mx:.1f}, {my:.1f})),')
            else:
                lines.append(f'    {head}, {cx}, {cy}, {w}, {h}),')
        lines.append('];')
    return '\n'.join(lines) + '\n'


def png_bytes(image):
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


def rect_json(spec, height, image, rects):
    return json.dumps({'skin': spec['skin'], 'height': height, 'size': list(image.size), 'panes': rects},
                      indent=1) + '\n'


def rendered():
    return [(spec, height, *atlas(spec, height)) for spec, height in sets()]


def committed():
    """The sets with the committed atlases and rectangles instead of a fresh rendering."""
    out = []
    for spec, height in sets():
        image = Image.open(SKINS / f"{spec['file']}-{height}.png").convert('RGBA')
        rects = json.loads((SKINS / f"{spec['file']}-{height}.atlas.json").read_text())['panes']
        out.append((spec, height, image, rects))
    return out


def build():
    atlases = rendered()
    for spec, height, image, rects in atlases:
        (SKINS / f"{spec['file']}-{height}.png").write_bytes(png_bytes(image))
        (SKINS / f"{spec['file']}-{height}.atlas.json").write_text(rect_json(spec, height, image, rects))
        print(f"{spec['file']}-{height}.png: {image.width}x{image.height}, {len(rects)} panes")
    blob = build_blob(atlases)
    BLOB.write_bytes(blob)
    TABLE.write_text(rust_table(atlases))
    parsed = parse_blob(blob)
    print(f"{BLOB.name}: {len(blob)} B; {len(parsed['pics'])} panes, {len(parsed['mats'])} materials, "
          f"{len(parsed['names'])} textures, {parsed['data_len']} B of pixels")


def same_blob(a, b):
    left, right = parse_blob(a), parse_blob(b)
    return all(left[k] == right[k] for k in ('names', 'pics', 'mats', 'brtis', 'texmap', 'align', 'data_len')) and \
        all(x.tobytes() == y.tobytes() and x.size == y.size for x, y in zip(left['images'], right['images']))


def check():
    """Problems found comparing the committed generated files with a regeneration; empty when current."""
    problems = []
    kept = committed()
    try:
        fresh = rendered()
    except RsvgUnavailable as error:
        print(f'note: SVG rendering unavailable ({error}); comparing from the committed atlases', file=sys.stderr)
        fresh = None
    for index, (spec, height, image, rects) in enumerate(kept):
        label = f"{spec['file']}-{height}"
        if fresh is not None:
            _, _, new_image, new_rects = fresh[index]
            if new_image.size != image.size or new_image.tobytes() != image.tobytes():
                problems.append(f'{label}.png differs from the SVG rendering')
            if new_rects != rects:
                problems.append(f'{label}.atlas.json differs from the packing')
        else:
            sizes = [(scaled(c['box'][2], height), scaled(c['box'][3], height)) for c in spec['controls']]
            (width, rows), places = pack(sizes)
            expected = {c['pane']: [x, y, w, h] for c, (x, y), (w, h) in zip(spec['controls'], places, sizes)}
            if expected != rects or (width, rows) != image.size:
                problems.append(f'{label}.atlas.json or the atlas size differs from the packing')
    if not same_blob(BLOB.read_bytes(), build_blob(kept)):
        problems.append(f'{BLOB.name} differs from the atlases')
    if TABLE.read_text() != rust_table(kept):
        problems.append(f'{TABLE.relative_to(ROOT)} differs from the json')
    return problems


def sheets(out_dir):
    """Contact sheets: released, everything pressed, and the stick caps, at 1x and 4x, on two backgrounds."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name in SKIN_FILES:
        spec = load_skin(name)
        rows = []
        for height in HEIGHTS:
            items = sprites(spec, height)
            canvas = tuple(scaled(v, height) for v in spec['canvas'])
            released = Image.new('RGBA', canvas, (0, 0, 0, 0))
            pressed = Image.new('RGBA', canvas, (0, 0, 0, 0))
            for control, image in items:
                at = (scaled(control['box'][0], height), scaled(control['box'][1], height))
                if control['kind'] != 'button':
                    released.alpha_composite(image, at)
                pressed.alpha_composite(image, at)
            rows.append((height, released, pressed))
        scale = 4
        pad = 12
        width = max(r.width for _, r, _ in rows) * (1 + scale) + 3 * pad
        total = sum(r.height * scale + pad for _, r, _ in rows) * 2 + pad
        for label, colour in (('grey', (128, 128, 128, 255)), ('dark', (30, 44, 58, 255))):
            sheet = Image.new('RGBA', (width, total), colour)
            y = pad
            for _, released, pressed in rows:
                for image in (released, pressed):
                    sheet.alpha_composite(image, (pad, y))
                    big = image.resize((image.width * scale, image.height * scale), Image.NEAREST)
                    sheet.alpha_composite(big, (2 * pad + image.width, y))
                    y += image.height * scale + pad
            sheet.convert('RGB').save(out / f'sheet-{name}-{label}.png')
            print(out / f'sheet-{name}-{label}.png')


def main(argv):
    command = argv[1] if len(argv) > 1 else ''
    if command == 'build':
        build()
    elif command == 'check':
        problems = check()
        for problem in problems:
            print(problem)
        return 1 if problems else 0
    elif command == 'sheets' and len(argv) > 2:
        sheets(argv[2])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
