"""The vector skins drawn to pictures at build time: a binary program per set, and the renderer for it.

    build(specs_sets)      -> the program's bytes
    render(program, k)     -> (RGBA atlas image, {pane name index: rectangle}) of set k

The vector files (`assets/skins/*.vec.json`) and the grid fitting (`vec_raster.Fitter`) are the source of the
skins. `build` places every outline of a set on that set's pixel grid; `render` draws the set's atlas from
that: coverage, shade, mixing in linear light, the composition of the panes and the solve of the pressed
sprites. `tools/crisp_skin.py build` runs both and the plugin embeds the pictures.

The program is a compact binary, and `render` stores every float as an f32, rounds by floor(x + 0.5) and
takes its tables from the program, because a renderer inside the plugin was built against it and agreed with
it byte for byte (branch `ref/vector-in-plugin`). It is not shipped: drawing the eight textures at every match
load took about 1.5 s in Eden and 3.2 MB of work space, to make the plugin 65 KB smaller.

File (little-endian):
    b"SGPOVEC1", u16 sets, u16 0
    256 f32   linear light of an sRGB byte
    256 f32   edge k: the least linear value shown as byte k (edge 0 is 0)
    1025 f32  the sRGB curve at i / 1024, for `solve`
    64 x (f32 cos, f32 sin)
    sets x (u32 offset, u32 length, u32 length inflated)
    the sets, each a zlib stream
Set (inflated; at most SET bytes):
    u16 atlas width, height, controls, layers, panes, u8 released alpha, u8 0
    controls x (u8 kind: 0 pad 1 button 2 stick, u8 flags: 1 split 2 analog, i16 layer at size 1, middle, pressed)
    panes    x (u8 control, u8 role: 0 pad 1 released 2 middle 3 pressed 4 stick, i16 box x 4, u16 atlas x, y)
    layers   x (i16 box x 4, u32 offset of its shapes from the set's start, u16 shapes, u16 0)
    the shapes
Shape:
    u8 r, g, b, u8 flags (1 ramp, 2 region), f32 opacity, u8 bands, u8 0, u16 loops, the loops,
    bands x (f32 dx, dy, u8 r, g, b, u8 0),
    with a ramp: f32 1/sx, ox, 1/sy, oy, then 3 x (f32 gx, gy)   level = colour + gx X + gy Y,
                 X = (column + 0.5) / sx + ox, Y likewise
    with a region: u16 loops, u16 0, the loops
Loop:
    u16 points (0: a circle), u16 flags (1: a circle that is a hole)
    a circle: i32 cx, cy, r; else points x (i16 x, y).  All in 1/64 pixel from the layer box's corner.
"""
import math
import struct
import sys
import zlib
from array import array
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crisp_skin as cs  # noqa: E402
import vec_raster as vr  # noqa: E402

MAGIC = b'SGPOVEC1'
UNIT = 64                 # steps per pixel
THIN = 1 / 16             # outline thinning, output pixels
SET = 48_000              # bytes of one set, inflated
POOL = 400_000            # f32 values of drawing scratch in the plugin
ARENA = 640_000           # bytes of 8-bit layers per set
ATLAS = 520_000           # bytes of one linear atlas
KIND = {'static': 0, 'button': 1, 'stick': 2}
ROLE = {'static': 0, 'released': 1, 'mid': 2, 'pressed': 3, 'stick': 4}


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def to_linear(u):
    return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4


def tables():
    linear = [f32(v) for v in cs.TO_LINEAR]
    edges = [0.0] + [f32(to_linear((k - 0.5) / 255)) for k in range(1, 256)]
    curve = [f32(cs.to_srgb(i / 1024)) for i in range(1025)]
    unit = [(f32(c), f32(s)) for c, s in vr.UNIT_CIRCLE]
    return linear, edges, curve, unit


# --- building ---------------------------------------------------------------------------------------------------

def thinned(points, tolerance):
    """A closed outline with the points it can do without, to `tolerance`, left out (Douglas-Peucker)."""
    if len(points) <= 4:
        return points
    far = max(range(len(points)), key=lambda i: (points[i][0] - points[0][0]) ** 2 + (points[i][1] - points[0][1]) ** 2)

    def part(run):
        stack = [(0, len(run) - 1)]
        chosen = {0, len(run) - 1}
        while stack:
            a, b = stack.pop()
            ax, ay = run[a]
            bx, by = run[b]
            length = math.hypot(bx - ax, by - ay)
            worst, at = 0.0, None
            for i in range(a + 1, b):
                px, py = run[i]
                off = (abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / length if length > 1e-12
                       else math.hypot(px - ax, py - ay))
                if off > worst:
                    worst, at = off, i
            if at is not None and worst > tolerance:
                chosen.add(at)
                stack += [(a, at), (at, b)]
        return [run[i] for i in sorted(chosen)]

    # The ends of an edge that was fitted to a pixel boundary stay: thinning must not tilt such an edge.
    count = len(points)

    def fitted(i):
        for j in ((i - 1) % count, (i + 1) % count):
            for axis in (0, 1):
                here = points[i][axis]
                if abs(here - points[j][axis]) < 1e-9 and abs(here - math.floor(here + 0.5)) < 1e-9:
                    return True
        return False

    fixed = [i for i in range(count) if fitted(i)]
    if len(fixed) < 2:
        first = part(points[:far + 1])
        second = part(points[far:] + points[:1])
        return first[:-1] + second[:-1]
    out = []
    for a, b in zip(fixed, fixed[1:] + [fixed[0] + count]):
        out += part([points[i % count] for i in range(a, b + 1)])[:-1]
    return out


def quantum(value):
    q = math.floor(value * UNIT + 0.5)
    if not -32768 <= q <= 32767:
        raise SystemExit(f'coordinate {value} does not fit')
    return q


def circle_in(loop):
    """(cx, cy, r, hole) when the loop is one of `vec_raster`'s 64-sided circles, else None."""
    if len(loop) != vr.CIRCLE_SIDES:
        return None
    cx = sum(p[0] for p in loop) / len(loop)
    cy = sum(p[1] for p in loop) / len(loop)
    radii = [math.hypot(p[0] - cx, p[1] - cy) for p in loop]
    if max(radii) - min(radii) > 1e-6:
        return None
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1]))
    return cx, cy, sum(radii) / len(radii), area < 0


def pack_loops(loops):
    out = bytearray()
    count = 0
    for loop in loops:
        circle = circle_in(loop)
        if circle:
            cx, cy, r, hole = circle
            out += struct.pack('<HHiii', 0, 1 if hole else 0, *(math.floor(v * UNIT + 0.5) for v in (cx, cy, r)))
            count += 1
            continue
        points = [(quantum(x), quantum(y)) for x, y in thinned(loop, THIN)]
        points = [p for i, p in enumerate(points) if p != points[i - 1]]
        if len(points) < 3:
            continue
        out += struct.pack('<HHhh', len(points), 0, *points[0])
        for (px, py), (x, y) in zip(points, points[1:]):
            if abs(x - px) <= 127 and abs(y - py) <= 127:
                out += struct.pack('<bb', x - px, y - py)
            else:
                out += struct.pack('<bhh', -128, x, y)
        count += 1
    return out, count


def layer_bytes(picture, where, box):
    """The shapes of one picture laid over `where`, for the layer whose pixels are `box`."""
    sx = (where[2] - where[0]) / picture.size[0]
    sy = (where[3] - where[1]) / picture.size[1]
    plan = picture.fit.plan(picture.traced, where)
    placed, weights = {}, {}

    def loops_at(index):
        if index not in placed:
            picture.weight = 1.0
            placed[index] = [[(x - box[0], y - box[1]) for x, y in loop]
                             for loop in picture.loops_of(index, picture.shapes[index], where, plan)]
            weights[index] = picture.weight
        return placed[index]

    out = bytearray()
    count = 0
    shaded = False
    for index, shape in enumerate(picture.shapes):
        loops = loops_at(index)
        packed, loop_count = pack_loops(loops)
        if not loop_count:
            continue
        region = b''
        if shape.get('shade') and shape.get('over'):
            cut = []
            for child in shape['over']:
                if 'glyph' in picture.shapes[child]:
                    continue
                cut += [loop[::-1] for loop, entry in zip(loops_at(child), picture.shapes[child]['loops'])
                        if not entry['hole']]
            if cut:
                region, region_count = pack_loops(loops + cut)
                region = struct.pack('<HH', region_count, 0) + region
        ramp = shape.get('ramp')
        bands = shape.get('shade', [])
        flags = (1 if ramp else 0) | (2 if region else 0)
        opacity = shape.get('alpha', 255) / 255 * weights[index]
        out += struct.pack('<BBBBfBBH', *shape['colour'], flags, opacity, len(bands), 0, loop_count) + packed
        for dx, dy, tint in bands:
            out += struct.pack('<ffBBBB', dx * sx, dy * sy, *tint, 0)
        if ramp:
            out += struct.pack('<ffff', 1 / sx, (box[0] - where[0]) / sx - ramp['at'][0],
                               1 / sy, (box[1] - where[1]) / sy - ramp['at'][1])
            for gx, gy in ramp['per_px']:
                out += struct.pack('<ff', gx, gy)
        out += region
        count += 1
        shaded = shaded or bool(bands) or bool(ramp)
    return bytes(out), count, shaded


def set_bytes(spec, set_name, height):
    """One set's block, and its panes' names in order."""
    k = cs.pixels_per_unit(spec, set_name, height)
    fitter = vr.Fitter(spec['vector'], spec, set_name, height, cs.LETTERS_FULL_STRENGTH)
    pictures = {name: vr.VectorPicture(picture, fitter) for name, picture in spec['vector'].items()}
    entries = cs.geometry(spec, set_name, height)
    margin = cs.VECTOR_MARGIN
    layers, controls = [], []
    arena = pool = 0

    def layer(control, scale):
        nonlocal arena, pool
        where = cs.rect(control, k, scale)
        b = cs.bounds(where)
        box = (b[0] - margin, b[1] - margin, b[2] + margin, b[3] + margin)
        data, count, shaded = layer_bytes(pictures[control['image']], where, box)
        w, h = box[2] - box[0], box[3] - box[1]
        arena += 4 * w * h
        # The plugin's drawing scratch for this layer: four planes and the coverage cells, and for a shaded
        # layer three colour planes and two more sets of cells.
        pool = max(pool, (7 if shaded else 4) * w * h + (3 if shaded else 1) * (w + 2) * h)
        layers.append((box, data, count))
        return len(layers) - 1

    for control in spec['controls']:
        flags = (1 if control.get('split') else 0) | (2 if control.get('analog') else 0)
        one = layer(control, 1.0)
        middle = layer(control, cs.mid_scale(spec)) if control.get('analog') else -1
        pressed = layer(control, spec['pressed_scale']) if control['kind'] == 'button' else -1
        controls.append((KIND[control['kind']], flags, one, middle, pressed))
    sizes = [(box[2] - box[0], box[3] - box[1]) for _, _, _, box in entries]
    (width, rows), places = cs.pack(sizes)
    # Composing a pane: four planes for the pad's, and what is wanted and what is below for a pressed sprite.
    pool = max(pool, max((4 if role == 'static' else 8) * w * h for (_, _, role, _), (w, h) in zip(entries, sizes)))
    if arena > ARENA or width * rows * 4 > ATLAS or pool > POOL:
        raise SystemExit(f"{spec['skin']} {set_name} {height}: over the plugin's scratch (layers {arena} of "
                         f'{ARENA} B, atlas {width * rows * 4} of {ATLAS} B, floats {pool} of {POOL})')
    index = {id(c): i for i, c in enumerate(spec['controls'])}
    head = struct.pack('<HHHHHBB', width, rows, len(controls), len(layers), len(entries), spec['released_alpha'], 0)
    body = b''.join(struct.pack('<BBhhh', *c) for c in controls)
    for (control, _, role, box), (x, y) in zip(entries, places):
        body += struct.pack('<BBhhhhHH', index[id(control)], ROLE[role], *box, x, y)
    at = len(head) + len(body) + 16 * len(layers)
    table, stream = b'', b''
    for box, data, count in layers:
        table += struct.pack('<hhhhIHH', *box, at + len(stream), count, 0)
        stream += data
    return head + body + table + stream, [name for _, name, _, _ in entries]


def build(sets):
    """The program file for `sets` = [(spec, set name, height)], and each set's pane names."""
    linear, edges, curve, unit = tables()
    blocks, names = [], []
    for spec, set_name, height in sets:
        block, panes = set_bytes(spec, set_name, height)
        blocks.append(block)
        names.append(panes)
    out = bytearray(MAGIC + struct.pack('<HH', len(blocks), 0))
    out += struct.pack('<256f', *linear) + struct.pack('<256f', *edges) + struct.pack('<1025f', *curve)
    for c, s in unit:
        out += struct.pack('<ff', c, s)
    packed = [zlib.compress(block, 9) for block in blocks]
    at = len(out) + 12 * len(blocks)
    for block, small in zip(blocks, packed):
        if len(block) > SET:
            raise SystemExit(f'a set of {len(block)} B is over the {SET} B the plugin inflates into')
        out += struct.pack('<III', at, len(small), len(block))
        at += len(small)
    for small in packed:
        out += small
    return bytes(out), names


# --- the reference renderer -------------------------------------------------------------------------------------

class Program:
    def __init__(self, data):
        if data[:8] != MAGIC:
            raise ValueError('not an SGPOVEC1 file')
        self.data = data
        self.sets, = struct.unpack_from('<H', data, 8)
        at = 12
        self.linear = struct.unpack_from('<256f', data, at)
        self.edges = struct.unpack_from('<256f', data, at + 1024)
        self.curve = struct.unpack_from('<1025f', data, at + 2048)
        self.unit = [struct.unpack_from('<ff', data, at + 6148 + 8 * i) for i in range(64)]
        self.table = at + 6148 + 512

    def block(self, k):
        offset, length, raw = struct.unpack_from('<III', self.data, self.table + 12 * k)
        block = zlib.decompress(self.data[offset:offset + length])
        if len(block) != raw:
            raise ValueError('a set does not inflate to its length')
        return block

    def byte_of(self, value):
        """The sRGB byte that shows the linear `value`."""
        low, high = 0, 255
        while low < high:
            middle = (low + high + 1) // 2
            if value >= self.edges[middle]:
                low = middle
            else:
                high = middle - 1
        return low

    def tone(self, value):
        """The sRGB curve at `value` (0 to 1), from the table."""
        t = min(1.0, max(0.0, value)) * 1024
        i = min(1023, int(t))
        return self.curve[i] + (self.curve[i + 1] - self.curve[i]) * (t - i)


def round_half_up(value):
    return math.floor(value + 0.5)


def accumulate(acc, width, height, points):
    """`vec_raster.accumulate` over f32 cells."""
    stride = width + 2
    count = len(points)
    for n in range(count):
        ax, ay = points[n]
        bx, by = points[(n + 1) % count]
        if ay == by:
            continue
        sign = 1.0
        if ay > by:
            ax, ay, bx, by, sign = bx, by, ax, ay, -1.0
        if by <= 0 or ay >= height:
            continue
        slope = (bx - ax) / (by - ay)
        x = ax
        if ay < 0:
            x -= ay * slope
            ay = 0.0
        for y in range(int(ay), min(height, math.ceil(by))):
            dy = min(y + 1, by) - max(y, ay)
            if dy <= 0:
                continue
            x_next = x + slope * dy
            d = dy * sign
            x0, x1 = (x, x_next) if x < x_next else (x_next, x)
            x0 = min(max(x0, 0.0), float(width))
            x1 = min(max(x1, 0.0), float(width))
            row = y * stride
            x0i = int(x0)
            x1i = math.ceil(x1)
            if x1i <= x0i + 1:
                middle = 0.5 * (x0 + x1) - x0i
                acc[row + x0i] += d - d * middle
                acc[row + x0i + 1] += d * middle
            else:
                s = 1.0 / (x1 - x0)
                x0f = x0 - x0i
                a0 = 0.5 * s * (1.0 - x0f) * (1.0 - x0f)
                x1f = x1 - x1i + 1.0
                am = 0.5 * s * x1f * x1f
                acc[row + x0i] += d * a0
                if x1i == x0i + 2:
                    acc[row + x0i + 1] += d * (1.0 - a0 - am)
                else:
                    a1 = s * (1.5 - x0f)
                    acc[row + x0i + 1] += d * (a1 - a0)
                    for xi in range(x0i + 2, x1i - 1):
                        acc[row + xi] += d * s
                    a2 = a1 + (x1i - x0i - 3) * s
                    acc[row + x1i - 1] += d * (1.0 - a2 - am)
                acc[row + x1i] += d * am
            x = x_next


def read_loops(program, data, at, count):
    """`count` loops at `at`: lists of points in pixels, and the offset after them."""
    loops = []
    for _ in range(count):
        points, flags = struct.unpack_from('<HH', data, at)
        at += 4
        if points == 0:
            cx, cy, r = (v / UNIT for v in struct.unpack_from('<iii', data, at))
            at += 12
            loop = [(cx + r * c, cy + r * s) for c, s in program.unit]
            if flags & 1:
                loop.reverse()
        else:
            x, y = struct.unpack_from('<hh', data, at)
            at += 4
            loop = [(x / UNIT, y / UNIT)]
            for _ in range(points - 1):
                dx, = struct.unpack_from('<b', data, at)
                if dx == -128:
                    x, y = struct.unpack_from('<hh', data, at + 1)
                    at += 5
                else:
                    dy, = struct.unpack_from('<b', data, at + 1)
                    x, y = x + dx, y + dy
                    at += 2
                loop.append((x / UNIT, y / UNIT))
        loops.append(loop)
    return loops, at


def cover_of(loops, width, height, dx=0.0, dy=0.0):
    acc = array('f', bytes(4 * (width + 2) * height))
    for loop in loops:
        accumulate(acc, width, height, [(x + dx, y + dy) for x, y in loop] if dx or dy else loop)
    return acc


def draw_layer(program, block, box, at, shapes):
    """The layer's RGBA8 pixels (straight alpha), row by row."""
    width, height = box[2] - box[0], box[3] - box[1]
    count = width * height
    planes = [array('f', bytes(4 * count)) for _ in range(4)]
    linear = program.linear
    for _ in range(shapes):
        r, g, b, flags, opacity, bands, _, loop_count = struct.unpack_from('<BBBBfBBH', block, at)
        loops, at = read_loops(program, block, at + 12, loop_count)
        shade = [struct.unpack_from('<ffBBBB', block, at + 12 * i) for i in range(bands)]
        at += 12 * bands
        ramp = None
        if flags & 1:
            ramp = struct.unpack_from('<10f', block, at)
            at += 40
        region = loops
        if flags & 2:
            region_count, _ = struct.unpack_from('<HH', block, at)
            region, at = read_loops(program, block, at + 4, region_count)
        base = (r, g, b)

        def colour_at(i, colour):
            if ramp is None:
                return [linear[colour[0]], linear[colour[1]], linear[colour[2]]]
            x = (i % width + 0.5) * ramp[0] + ramp[1]
            y = (i // width + 0.5) * ramp[2] + ramp[3]
            return [linear[max(0, min(255, round_half_up(colour[k] + ramp[4 + 2 * k] * x + ramp[5 + 2 * k] * y)))]
                    for k in range(3)]

        acc = cover_of(loops, width, height)
        own = None
        if shade or ramp is not None:
            own = [array('f', bytes(4 * count)) for _ in range(3)]
            inside = cover_of(region, width, height) if flags & 2 else None
            for i in range(count):
                colour = colour_at(i, base)
                own[0][i], own[1][i], own[2][i] = colour
            for dx, dy, tr, tg, tb, _ in shade:
                moved = cover_of(region, width, height, dx, dy)
                for y in range(height):
                    total = within = 0.0
                    row = y * (width + 2)
                    for x in range(width):
                        total += moved[row + x]
                        if inside is not None:
                            within += inside[row + x]
                        else:
                            within += acc[row + x]
                        if min(1.0, abs(within)) <= 0.0:
                            continue
                        part = 1.0 - min(1.0, abs(total))
                        if part > 0.0:
                            i = y * width + x
                            band = colour_at(i, (tr, tg, tb))
                            for k in range(3):
                                own[k][i] += (band[k] - own[k][i]) * part
        flat = [linear[r], linear[g], linear[b]]
        for y in range(height):
            total = 0.0
            row = y * (width + 2)
            for x in range(width):
                total += acc[row + x]
                c = min(1.0, abs(total))
                if c <= 0.0:
                    continue
                i = y * width + x
                colour = (own[0][i], own[1][i], own[2][i]) if own else flat
                c *= opacity
                keep = 1.0 - c
                planes[0][i] = colour[0] * c + planes[0][i] * keep
                planes[1][i] = colour[1] * c + planes[1][i] * keep
                planes[2][i] = colour[2] * c + planes[2][i] * keep
                planes[3][i] = c + planes[3][i] * keep
    return to_bytes(program, planes, count)


def to_bytes(program, planes, count):
    """Straight-alpha sRGB RGBA8 of premultiplied linear planes; a clear pixel is zero."""
    out = bytearray(4 * count)
    for i in range(count):
        a = planes[3][i]
        alpha = min(255, round_half_up(a * 255))
        if alpha <= 0:
            continue
        for k in range(3):
            out[4 * i + k] = program.byte_of(min(1.0, planes[k][i] / a))
        out[4 * i + 3] = alpha
    return out


def blank(box):
    count = (box[2] - box[0]) * (box[3] - box[1])
    return [array('f', bytes(4 * count)) for _ in range(4)]


def over(program, planes, box, pixels, layer_box, opacity):
    """Blend the RGBA8 `pixels` of `layer_box` at `opacity` over the planes of `box`, where they overlap."""
    left, top = max(box[0], layer_box[0]), max(box[1], layer_box[1])
    right, bottom = min(box[2], layer_box[2]), min(box[3], layer_box[3])
    width, layer_width = box[2] - box[0], layer_box[2] - layer_box[0]
    linear = program.linear
    for y in range(top, bottom):
        for x in range(left, right):
            at = 4 * ((y - layer_box[1]) * layer_width + x - layer_box[0])
            if pixels[at + 3] == 0:
                continue
            alpha = pixels[at + 3] / 255
            keep = 1.0 - alpha * opacity
            i = (y - box[1]) * width + x - box[0]
            for k in range(3):
                planes[k][i] = linear[pixels[at + k]] * alpha * opacity + planes[k][i] * keep
            planes[3][i] = alpha * opacity + planes[3][i] * keep


def solve(program, below, want, count):
    """`crisp_skin.solve` on planes, to RGBA8: the sprite which, over `below`, gives `want`."""
    out = bytearray(4 * count)
    tone = program.tone
    for i in range(count):
        ua, wa = below[3][i], want[3][i]
        colours = [(below[k][i], want[k][i]) for k in range(3)]
        if abs(wa - ua) * 255 < 1.5 and all(
                abs(tone(min(1.0, w + (1 - wa) * backdrop)) - tone(min(1.0, u + (1 - ua) * backdrop))) * 255 < 1.5
                for u, w in colours for backdrop in (0.0, 1.0)):
            continue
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
            error = 0.0
            for p, (u, w) in zip(sprite, colours):
                for backdrop in (0.0, 1.0):
                    error = max(error, abs(tone(min(1.0, p + (1 - alpha) * u + through * backdrop))
                                           - tone(min(1.0, w + (1 - wa) * backdrop))))
            if best is None or error < best[0]:
                best = (error, alpha, sprite)
        alpha = min(255, round_half_up(best[1] * 255))
        if alpha <= 0:
            continue
        for k in range(3):
            out[4 * i + k] = program.byte_of(min(1.0, best[2][k] / best[1]))
        out[4 * i + 3] = alpha
    return out


def render(program, k):
    """Set k: the atlas (RGBA) and each pane's rectangle in it, in pane order."""
    block = program.block(k)
    width, rows, n_controls, n_layers, n_panes, released, _ = struct.unpack_from('<HHHHHBB', block, 0)
    released /= 255
    at = 12
    controls = [struct.unpack_from('<BBhhh', block, at + 8 * i) for i in range(n_controls)]
    at += 8 * n_controls
    panes = [struct.unpack_from('<BBhhhhHH', block, at + 14 * i) for i in range(n_panes)]
    at += 14 * n_panes
    layers = []
    for i in range(n_layers):
        x0, y0, x1, y1, offset, shapes, _ = struct.unpack_from('<hhhhIHH', block, at + 16 * i)
        layers.append(((x0, y0, x1, y1), draw_layer(program, block, (x0, y0, x1, y1), offset, shapes)))
    atlas = bytearray(4 * width * rows)
    rects = []
    static = None

    def look(box, pressed=None, layer=None, upto=None):
        planes = blank(box)
        for index, (kind, flags, one, _, _) in enumerate(controls):
            if kind == 0:
                over(program, planes, box, layers[one][1], layers[one][0], 1.0)
            elif kind == 1:
                if flags & 1 and (upto is None or index > upto):
                    continue
                if index == pressed:
                    over(program, planes, box, layers[layer][1], layers[layer][0], 1.0)
                else:
                    over(program, planes, box, layers[one][1], layers[one][0], released)
        return planes

    for control, role, x0, y0, x1, y1, ax, ay in panes:
        box = (x0, y0, x1, y1)
        w, h = x1 - x0, y1 - y0
        kind, flags, one, middle, pressed = controls[control]
        if role == 0:
            pixels = to_bytes(program, look(box), w * h)
            static = (box, pixels)
        elif role in (1, 4):
            planes = blank(box)
            over(program, planes, box, layers[one][1], layers[one][0], 1.0)
            pixels = to_bytes(program, planes, w * h)
        else:
            below = blank(box)
            over(program, below, box, static[1], static[0], 1.0)
            for index in range(control):
                if controls[index][1] & 1:
                    other = controls[index][2]
                    over(program, below, box, layers[other][1], layers[other][0], released)
            want = look(box, pressed=control, layer=middle if role == 2 else pressed, upto=control)
            pixels = solve(program, below, want, w * h)
        for y in range(h):
            atlas[4 * ((ay + y) * width + ax):4 * ((ay + y) * width + ax + w)] = pixels[4 * y * w:4 * (y + 1) * w]
        rects.append([ax, ay, w, h])
    return Image.frombytes('RGBA', (width, rows), bytes(atlas)), rects
