"""Reference rasterizer for the traced skins (pure Python), the model for the plugin's Rust one.

    vec_raster.py proof   <vec.json> <originals folder> <out folder> [picture ...]
    vec_raster.py preview <vec.json> <skin json name> <out folder>

- Coverage is exact area per pixel (signed-area accumulation along scan lines); colours mix in linear light.
- Grid fitting is by feature (see `Fitter`): circles that share a centre get whole diameters about one snapped
  centre, and what lies inside them follows.

`proof` draws each picture at its own size, unfitted, softens it by the blur that fits the original best
(the textures' edges are about two pixels soft) and compares: `<name>-proof.png` (original | vector | vector
blurred | difference x8, enlarged) and one line of numbers per picture in `PROOF.txt`. `preview` composes the pad at every size
the overlay draws, 4x: the 1:1 atlas look | the vector unfitted | the vector fitted.
"""
import json
import math
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crisp_skin as cs  # noqa: E402

CIRCLE_SIDES = 64
UNIT_CIRCLE = [(math.cos(2 * math.pi * i / CIRCLE_SIDES), math.sin(2 * math.pi * i / CIRCLE_SIDES))
               for i in range(CIRCLE_SIDES)]


def accumulate(acc, width, height, loop):
    """Add the signed area the closed `loop` (points in pixels from the box's corner) covers to `acc`, which
    holds `width + 2` cells per row; a running sum along each row is then the coverage."""
    stride = width + 2
    for (ax, ay), (bx, by) in zip(loop, loop[1:] + loop[:1]):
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


def coverage(loops, width, height):
    acc = [0.0] * ((width + 2) * height)
    for loop in loops:
        accumulate(acc, width, height, loop)
    out = []
    for y in range(height):
        total = 0.0
        row = y * (width + 2)
        for x in range(width):
            total += acc[row + x]
            out.append(min(1.0, abs(total)))
    return out


# Stroke letters: centre lines in a unit box (x right, y down). A point is (x, y); a stroke is a list of points.
# 'bars' are the heights of horizontal strokes that lie between the top and the bottom, which are put on pixel
# centres when fitted; 'odd' letters have a centre feature and get an odd width in pixels.
def _arc(x0, y0, y1, bulge, steps=10):
    """Half an ellipse from (x0, y0) round the right to (x0, y1)."""
    return [(x0 + bulge * math.sin(math.pi * i / steps), (y0 + y1) / 2 - (y1 - y0) / 2 * math.cos(math.pi * i / steps))
            for i in range(steps + 1)]


GLYPHS = {
    'A': {'strokes': [[(0.0, 1.0), (0.5, 0.0), (1.0, 1.0)], [(0.19, 0.62), (0.81, 0.62)]], 'bars': [0.62], 'odd': True},
    'X': {'strokes': [[(0.0, 0.0), (1.0, 1.0)], [(1.0, 0.0), (0.0, 1.0)]], 'bars': [], 'odd': False},
    'Y': {'strokes': [[(0.0, 0.0), (0.5, 0.5), (1.0, 0.0)], [(0.5, 0.5), (0.5, 1.0)]], 'bars': [], 'odd': True},
    'B': {'strokes': [[(0.0, 0.0), (0.0, 1.0)], [(0.0, 0.0), (0.5, 0.0)] + _arc(0.5, 0.0, 0.47, 0.42) + [(0.0, 0.47)],
                      [(0.5, 0.47)] + _arc(0.5, 0.47, 1.0, 0.5) + [(0.0, 1.0)]], 'bars': [0.47], 'odd': False},
}


def glyph_length(letter, box):
    """The length of the letter's centre lines laid in `box`."""
    w, h = box[2] - box[0], box[3] - box[1]
    return sum(math.hypot((b[0] - a[0]) * w, (b[1] - a[1]) * h)
               for stroke in GLYPHS[letter]['strokes'] for a, b in zip(stroke, stroke[1:]))


def same_way(loop):
    """The loop with a positive signed area, so that overlapping loops add."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1]))
    return loop if area >= 0 else loop[::-1]


def pixel_strokes(letter, w, h):
    """The letter's strokes on a grid of w x h pixels: lists of (column, row), corners at whole pixels."""
    last, base = w - 1, h - 1
    mid = last / 2
    if letter == 'B':
        m = round(0.47 * base)
        return [[(0, 0), (0, base)],
                [(0, 0), (last - 1, 0), (last, 1), (last, m - 1), (last - 1, m), (0, m)],
                [(last - 1, m), (last, m + 1), (last, base - 1), (last - 1, base), (0, base)]]
    if w == 3:
        if letter == 'A':
            return [[(0, base), (0, 1), (1, 0), (2, 1), (2, base)], [(0, round(0.5 * base)), (2, round(0.5 * base))]]
        if letter == 'X':
            c = base / 2
            return [[(0, 0), (0, c - 1), (1, c), (2, c + 1), (2, base)], [(2, 0), (2, c - 1), (1, c), (0, c + 1), (0, base)]]
        j = round(0.5 * base)
        return [[(0, 0), (0, j - 1), (1, j), (1, base)], [(2, 0), (2, j - 1), (1, j)]]
    if letter == 'A':
        r = round(0.62 * base)
        inset = mid * (1 - r / base)
        return [[(0, base), (mid, 0), (last, base)], [(inset, r), (last - inset, r)]]
    if letter == 'X':
        return [[(0, 0), (last, base)], [(last, 0), (0, base)]]
    j = round(0.5 * base)
    return [[(0, 0), (mid, j), (last, 0)], [(mid, j), (mid, base)]]


def pixel_glyph(letter, left, top, w, h):
    """Loops for a one-pixel-stroke letter whose box is the w x h pixels at (left, top)."""
    loops = []
    for stroke in pixel_strokes(letter, w, h):
        points = [(left + i + 0.5, top + j + 0.5) for i, j in stroke]
        for x, y in points:
            loops.append([(x - 0.5, y - 0.5), (x + 0.5, y - 0.5), (x + 0.5, y + 0.5), (x - 0.5, y + 0.5)])
        for a, b in zip(points, points[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            if length < 1e-9 or (abs(dx) <= 1 and abs(dy) <= 1):
                continue                                   # neighbouring pixels: their own squares are the stroke
            nx, ny = -dy / length * 0.5, dx / length * 0.5
            loops.append([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)])
    return [same_way(loop) for loop in loops]


def glyph_fit(letter, box, width):
    """(left, top, wide, high, stroke width), all whole pixels, for the letter whose inked box is `box`."""
    x0, y0, x1, y1 = box
    width = max(1, round(width))
    wide, high = max(3, round(x1 - x0)), max(3, round(y1 - y0))
    if GLYPHS[letter]['odd'] and (wide - width) % 2:
        wide += 1 if (x1 - x0) > wide else -1              # the centre line must fall on a pixel centre too
    return round((x0 + x1 - wide) / 2), round((y0 + y1 - high) / 2), wide, high, width


def placed_glyph(shape, where, size, anchors):
    """The inked box of a letter shape of a picture of `size` laid over `where`, and the scale of its stroke
    width: moved and scaled with the fitted circle it lies inside, when there is one."""
    sx, sy = (where[2] - where[0]) / size[0], (where[3] - where[1]) / size[1]
    x0, y0, x1, y1 = shape['box']
    box = [where[0] + x0 * sx, where[1] + y0 * sy, where[0] + x1 * sx, where[1] + y1 * sy]
    scale = (sx + sy) / 2
    follow = follow_of(shape, where, sx, sy, anchors) if anchors else None
    if follow:
        cx, cy, grow, fx, fy = follow
        box = [fx + (box[0] - cx) * grow, fy + (box[1] - cy) * grow, fx + (box[2] - cx) * grow, fy + (box[3] - cy) * grow]
        scale *= grow
    return box, scale


def glyph_loops(letter, box, width, fit):
    """Closed loops (one per stroke segment, plus a square at each stroke end and corner) for the letter whose
    INKED box is `box` (pixels) with strokes `width` wide. Fitted: the strokes are a whole number of pixels
    wide, the outer centre lines and the bars lie on pixel centres, and the box is a whole number of pixels."""
    glyph = GLYPHS[letter]
    x0, y0, x1, y1 = box
    if fit:
        left, top, wide, high, width = glyph_fit(letter, box, width)
        x0, y0, x1, y1 = left, top, left + wide, top + high
        if width == 1:
            return pixel_glyph(letter, left, top, max(wide, 3), max(high, 5))
    cx0, cy0, cx1, cy1 = x0 + width / 2, y0 + width / 2, x1 - width / 2, y1 - width / 2

    def place(point):
        x, y = cx0 + point[0] * (cx1 - cx0), cy0 + point[1] * (cy1 - cy0)
        if fit and point[1] in glyph['bars']:
            y = math.floor(y - (width % 2) / 2 + 0.5) + (width % 2) / 2
        return x, y

    loops = []
    half = width / 2
    for stroke in glyph['strokes']:
        points = [place(p) for p in stroke]
        for a, b in zip(points, points[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            if length < 1e-9:
                continue
            nx, ny = -dy / length * half, dx / length * half
            loops.append([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)])
        corners = [points[0], points[-1]] + [q for p, q, r in zip(points, points[1:], points[2:])
                                             if abs((q[0] - p[0]) * (r[1] - q[1]) - (q[1] - p[1]) * (r[0] - q[0])) >
                                             0.5 * math.hypot(q[0] - p[0], q[1] - p[1]) * math.hypot(r[0] - q[0], r[1] - q[1])]
        for x, y in corners:
            loops.append([(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)])
    return [same_way(loop) for loop in loops]


class Guides:
    """The level and upright edges of one placed picture, and where each goes on the pixel grid.

    An edge is a run of outline that is level or upright to within SLOPE; runs on one line are joined, and an
    edge at least MIN pixels long counts. Edges that share part of their run form a group (the two sides of a
    d-pad arm, with its rim between). A group's outermost pair is put a whole number of pixels apart about
    the nearest centre that lands both on pixel boundaries; every other edge goes a whole number of pixels in
    from the outer edge on its side, at least one when it is APART or more from it, so a rim comes out a whole
    pixel wide while a thinner sliver closes up.
    A point on an edge goes onto that edge's boundary. Any other point is moved by the edges it lies beside:
    by a mix between two, fading out over REACH pixels beyond the outermost and over FADE pixels beyond an
    edge's ends."""

    MIN, SLOPE, JOIN, REACH, FADE, APART = 2.0, 0.03, 0.2, 3.0, 3.0, 0.5

    def __init__(self, loops):
        self.lines = []
        for axis in (0, 1):
            found = []
            for loop in loops:
                for a, b in zip(loop, loop[1:] + loop[:1]):
                    along, across = abs(b[1 - axis] - a[1 - axis]), abs(b[axis] - a[axis])
                    if along >= 0.5 and across <= min(self.JOIN, self.SLOPE * along):
                        found.append([(a[axis] + b[axis]) / 2, min(a[1 - axis], b[1 - axis]),
                                      max(a[1 - axis], b[1 - axis]), along])
            self.lines.append(self.settle(self.join(found)))

    def join(self, found):
        """Runs on one line, end to end or overlapping, as one edge: [place, from, to, length]."""
        lines = []
        for place, low, high, along in sorted(found):
            for line in lines:
                if abs(line[0] - place) <= self.JOIN and low <= line[2] + 0.5 and high >= line[1] - 0.5:
                    total = line[3] + along
                    line[0] = (line[0] * line[3] + place * along) / total
                    line[1], line[2], line[3] = min(line[1], low), max(line[2], high), total
                    break
            else:
                lines.append([place, low, high, along])
        return [line for line in lines if line[2] - line[1] >= self.MIN]

    def settle(self, lines):
        """(place, from, to, fitted place) per edge, in order of place."""
        groups = []
        for line in sorted(lines):
            mine = [g for g in groups if any(line[1] <= other[2] and line[2] >= other[1] for other in g)]
            groups = [g for g in groups if not any(g is m for m in mine)] + [[line] + [o for g in mine for o in g]]
        out = []
        for group in groups:
            group.sort()
            first, last = group[0][0], group[-1][0]
            # The group's outermost pair: a whole number of pixels apart, about the nearest centre that puts
            # both on boundaries (so a square stays square and a bar keeps its middle).
            size = max(1, math.floor(last - first + 0.5)) if len(group) > 1 else 0
            middle = (first + last) / 2
            centre = math.floor(middle + 0.5) if size % 2 == 0 else math.floor(middle) + 0.5
            ends = (centre - size / 2, centre + size / 2)
            for place, low, high, _ in group:
                # Every other edge: a whole number of pixels in from the outer edge on its side. What is at
                # least APART wide keeps a whole pixel; a thinner sliver closes up.
                if place - first <= last - place:
                    inset = place - first
                    fitted = ends[0] + (max(1, math.floor(inset + 0.5)) if inset >= self.APART else 0)
                else:
                    inset = last - place
                    fitted = ends[1] - (max(1, math.floor(inset + 0.5)) if inset >= self.APART else 0)
                out.append((place, low, high, int(fitted)))
        return sorted(out)

    def shift(self, axis, place, along):
        near = []
        for at, low, high, fitted in self.lines[axis]:
            beyond = max(low - along, along - high, 0.0)
            if beyond == 0.0 and abs(place - at) <= self.JOIN:
                return fitted - place
            if beyond < self.FADE:
                # Nearly the whole shift just past an edge's end, so a rounded corner does not bulge over it.
                near.append((at, (fitted - at) * (1 - (beyond / self.FADE) ** 2)))
        if not near:
            return 0.0
        if place <= near[0][0]:
            return near[0][1] * max(0.0, 1 - (near[0][0] - place) / self.REACH)
        if place >= near[-1][0]:
            return near[-1][1] * max(0.0, 1 - (place - near[-1][0]) / self.REACH)
        for (a, da), (b, db) in zip(near, near[1:]):
            if a <= place <= b:
                part = (place - a) / (b - a) if b > a else 0.0
                return da * (1 - part) + db * part
        return 0.0

    def move(self, points):
        return [(x + self.shift(0, x, y), y + self.shift(1, y, x)) for x, y in points]


def follow_of(shape, where, sx, sy, anchors):
    """(cx, cy, scale, fitted cx, fitted cy) of the largest fitted circle the shape lies inside, or None."""
    points = [p for loop in shape['loops'] for p in loop['points']]
    if 'glyph' in shape:
        points = [shape['box'][:2], shape['box'][2:]]
    if not points:
        return None
    xs = [where[0] + p[0] * sx for p in points]
    ys = [where[1] + p[1] * sy for p in points]
    mx, my = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    reach = max(max(xs) - min(xs), max(ys) - min(ys)) / 2
    for cx, cy, d, fx, fy, n in anchors:
        if math.hypot(mx - cx, my - cy) <= d / 2 and reach <= 0.65 * d:
            return cx, cy, n / d, fx, fy
    return None


class Fitter:
    """Grid fitting by feature, for one skin at one size.

    The traced circles of every picture, placed in pad pixels, fall into groups that share a centre (a
    button's outline ring, its dark disc, its pressed disc and rim). A group gets one centre on the pixel
    lattice and one diameter parity, the pair that moves edges least; each circle of the group is then drawn
    with the nearest whole diameter of that parity about that centre, so rings are whole pixels wide. The
    other shapes of a picture that lie inside one of its circles (a letter, a cut-off rim) follow that circle's
    shift and scale; a letter in the pad's picture takes the box of its button's own letter. Straight edges
    go to pixel boundaries (`Guides`). Everything else is left where the art puts it."""

    NEAR = 0.6

    def __init__(self, pictures, spec, set_name, height, bold=False):
        self.pictures = pictures
        self.bold = bold        # letters at full strength; else at the opacity of their true stroke width
        k = cs.pixels_per_unit(spec, set_name, height)
        circles = []
        for control in spec['controls']:
            circles += [c[:3] for c in self.circles_of(pictures[control['image']], cs.rect(control, k))]
        self.groups = []
        for cx, cy, d in sorted(circles, key=lambda c: -c[2]):
            for group in self.groups:
                if abs(group['x'] - cx) <= self.NEAR and abs(group['y'] - cy) <= self.NEAR:
                    break
            else:
                best = None
                for parity in (0, 1):
                    n = self.whole(d, parity)
                    centre = [self.lattice(v, parity) for v in (cx, cy)]
                    cost = abs(n - d) / 2 + max(abs(centre[0] - cx), abs(centre[1] - cy))
                    if best is None or cost < best[0]:
                        best = (cost, parity, centre)
                self.groups.append({'x': cx, 'y': cy, 'parity': best[1], 'centre': best[2]})
        # A button's letter is drawn twice: light in the pad's picture, and dark in the button's sprite, which
        # lies over it at part strength while the button is released. Both get the box the sprite's letter is
        # fitted to at its released size, so they cover the same pixels: {letter: (its picture, box)}.
        self.letters = {}
        for control in spec['controls']:
            if control['kind'] != 'button':
                continue
            picture, where = pictures[control['image']], cs.rect(control, k)
            anchors = self.plan(picture, where)[1]
            for shape in picture['shapes']:
                if 'glyph' in shape:
                    box, scale = placed_glyph(shape, where, picture['size'], anchors)
                    left, top, wide, high, _ = glyph_fit(shape['glyph'], box, shape['width'] * scale)
                    self.letters[shape['glyph']] = (picture, (left, top, left + wide, top + high))

    @staticmethod
    def whole(d, parity):
        """The whole number nearest `d` with the given parity, at least 1 or 2."""
        n = 2 * round((d - parity) / 2) + parity
        return max(n, 2 - parity)

    @staticmethod
    def lattice(v, parity):
        """The nearest whole number (even diameters) or half (odd diameters)."""
        return float(round(v)) if parity == 0 else math.floor(v) + 0.5

    @staticmethod
    def circles_of(picture, where):
        """(cx, cy, d, shape index, loop index) in pad pixels for every traced circle of the picture."""
        sx = (where[2] - where[0]) / picture['size'][0]
        sy = (where[3] - where[1]) / picture['size'][1]
        return [(where[0] + loop['circle'][0] * sx, where[1] + loop['circle'][1] * sy, loop['circle'][2] * (sx + sy),
                 i, j) for i, shape in enumerate(picture['shapes']) for j, loop in enumerate(shape['loops'])
                if 'circle' in loop]

    def group_of(self, cx, cy):
        for group in self.groups:
            if abs(group['x'] - cx) <= self.NEAR and abs(group['y'] - cy) <= self.NEAR:
                return group
        return None

    def plan(self, picture, where):
        """For one picture laid over `where`: {(shape, loop): (cx, cy, d)} for its fitted circles, the anchors
        [(cx, cy, d, fitted cx, fitted cy, fitted d)] other shapes may follow, largest first, and the `Guides`
        of the outlines that are no circle and follow none."""
        fitted, anchors = {}, []
        for cx, cy, d, i, j in self.circles_of(picture, where):
            group = self.group_of(cx, cy)
            if group is None:
                continue
            n = self.whole(d, group['parity'])
            fitted[(i, j)] = (*group['centre'], n)
            anchors.append((cx, cy, d, *group['centre'], n))
        anchors.sort(key=lambda a: -a[2])
        sx = (where[2] - where[0]) / picture['size'][0]
        sy = (where[3] - where[1]) / picture['size'][1]
        straight = []
        for i, shape in enumerate(picture['shapes']):
            if 'glyph' in shape:
                continue
            own = any((i, j) in fitted for j in range(len(shape['loops'])))
            if not own and anchors and follow_of(shape, where, sx, sy, anchors):
                continue
            straight += [[(where[0] + x * sx, where[1] + y * sy) for x, y in loop['points']]
                         for j, loop in enumerate(shape['loops']) if 'circle' not in loop]
        return fitted, anchors, Guides(straight)


class VectorPicture:
    """One traced picture, with `crisp_skin.Original`'s interface: `resample(where, box)` gives a Layer.
    `fit` is None (the art's own positions) or a `Fitter`."""

    def __init__(self, traced, fit=None):
        self.size = traced['size']
        self.shapes = traced['shapes']
        self.fit = fit
        self.traced = traced
        self.art = False        # True: mix in sRGB values (the art's own smoothing), for the full-size proof

    def loops_of(self, index, shape, where, plan):
        sx = (where[2] - where[0]) / self.size[0]
        sy = (where[3] - where[1]) / self.size[1]
        fitted, anchors, guides = plan
        loops = []
        follow = None
        if anchors and not any((index, j) in fitted for j in range(len(shape['loops']))):
            # A shape with no fitted circle of its own follows the largest fitted circle it lies inside.
            follow = follow_of(shape, where, sx, sy, anchors)
        if 'glyph' in shape:
            box, scale = placed_glyph(shape, where, self.size, anchors)
            if self.fit is not None:
                # In the pad's picture a letter takes the pixels of its button's own letter, which lies over it.
                own = self.fit.letters.get(shape['glyph'])
                if own and own[0] is not self.traced:
                    box = list(own[1])
            self.weight = 1.0
            if self.fit is not None and not self.fit.bold:
                self.weight = min(1.0, shape['width'] * scale / max(1, round(shape['width'] * scale)))
            return glyph_loops(shape['glyph'], box, shape['width'] * scale, self.fit is not None)
        for j, loop in enumerate(shape['loops']):
            if (index, j) in fitted:
                fx, fy, n = fitted[(index, j)]
                points = [(fx + n / 2 * c, fy + n / 2 * s) for c, s in UNIT_CIRCLE]
                if loop['hole']:
                    points.reverse()
                loops.append(points)
                continue
            if 'circle' in loop:
                cx, cy, r = loop['circle']
                points = [(cx + r * c, cy + r * s) for c, s in UNIT_CIRCLE]
                if loop['hole']:
                    points.reverse()
            else:
                points = loop['points']
            points = [(where[0] + x * sx, where[1] + y * sy) for x, y in points]
            if follow:
                cx, cy, scale, fx, fy = follow
                points = [(fx + (x - cx) * scale, fy + (y - cy) * scale) for x, y in points]
            elif guides and 'circle' not in loop:
                points = guides.move(points)
            loops.append(points)
        return loops

    def sprite(self, where, box):
        """The picture laid over `where`, as the straight-alpha RGBA8 pixels of `box`: the texture.

        Shapes are mixed by coverage in linear light, which is what a picture shrunk to this size shows (or in
        the stored sRGB values when `art` is set). A shape's own colour is its base, which may drift evenly
        with position (`ramp`), then each band [dx, dy, colour] of its `shade` in turn over the share of the
        pixel that the shape's region moved by (dx, dy) picture pixels leaves uncovered."""
        width, height = box[2] - box[0], box[3] - box[1]
        count = width * height
        r, g, b, a = ([0.0] * count for _ in range(4))
        plan = self.fit.plan(self.traced, where) if self.fit else ({}, [], None)
        sx = (where[2] - where[0]) / self.size[0]
        sy = (where[3] - where[1]) / self.size[1]
        tone = (lambda v: v / 255) if self.art else (lambda v: cs.TO_LINEAR[v])
        placed = {}

        def loops_at(index):
            if index not in placed:
                placed[index] = [[(x - box[0], y - box[1]) for x, y in loop]
                                 for loop in self.loops_of(index, self.shapes[index], where, plan)]
            return placed[index]

        for index, shape in enumerate(self.shapes):
            self.weight = 1.0
            loops = loops_at(index)
            weight = self.weight
            cover = coverage(loops, width, height)
            base = [tone(v) for v in shape['colour']]
            opacity = shape.get('alpha', 255) / 255 * weight
            ramp = shape.get('ramp')

            def colour_at(i, colour, flat):
                """`colour` at pixel i: with the shape's drift when it has one."""
                if not ramp:
                    return list(flat)
                x = (i % width + 0.5 + box[0] - where[0]) / sx - ramp['at'][0]
                y = (i // width + 0.5 + box[1] - where[1]) / sy - ramp['at'][1]
                return [tone(max(0, min(255, round(colour[k] + ramp['per_px'][k][0] * x + ramp['per_px'][k][1] * y))))
                        for k in range(3)]

            own = None
            if shape.get('shade') or ramp:
                own = {i: colour_at(i, shape['colour'], base) for i, c in enumerate(cover) if c > 0.0}
            if shape.get('shade'):
                # The region the shade follows: the shape with the shapes painted over it cut out.
                region = list(loops)
                for child in shape.get('over', ()):
                    if 'glyph' in self.shapes[child]:
                        continue
                    region += [loop[::-1] for loop, entry in zip(loops_at(child), self.shapes[child]['loops'])
                               if not entry['hole']]
                inside = coverage(region, width, height) if len(region) > len(loops) else cover
                touched = [i for i, c in enumerate(inside) if c > 0.0 and i in own]
                for dx, dy, tint in shape['shade']:
                    moved = coverage([[(x + dx * sx, y + dy * sy) for x, y in loop] for loop in region], width, height)
                    flat = [tone(v) for v in tint]
                    for i in touched:
                        part = 1.0 - moved[i]
                        if part > 0.0:
                            mine, band = own[i], colour_at(i, tint, flat)
                            for k in range(3):
                                mine[k] += (band[k] - mine[k]) * part
            for i, c in enumerate(cover):
                if c <= 0.0:
                    continue
                colour = own[i] if own else base
                c *= opacity
                keep = 1.0 - c
                r[i] = colour[0] * c + r[i] * keep
                g[i] = colour[1] * c + g[i] * keep
                b[i] = colour[2] * c + b[i] * keep
                a[i] = c + a[i] * keep
        if self.art:
            out = bytearray()
            for pr, pg, pb, pa in zip(r, g, b, a):
                alpha = round(pa * 255)
                if alpha == 0:
                    out += b'\0\0\0\0'
                else:
                    out += bytes(min(255, max(0, round(255 * v / pa))) for v in (pr, pg, pb)) + bytes((alpha,))
            return Image.frombytes('RGBA', (width, height), bytes(out))
        return cs.to_image(cs.Layer(box, [r, g, b, a]))

    def resample(self, where, box):
        return cs.from_image(self.sprite(where, box), box)


def over_backdrop(layer, backdrop):
    """The layer over a flat sRGB backdrop, as an RGB image."""
    back = [cs.TO_LINEAR[v] for v in backdrop]
    out = bytearray()
    for r, g, b, a in zip(*layer.channels):
        for value, under in zip((r, g, b), back):
            out.append(min(255, max(0, round(255 * cs.to_srgb(min(1.0, value + (1 - a) * under))))))
    return Image.frombytes('RGB', layer.size, bytes(out))


def enlarge(image, factor):
    return image.resize((image.width * factor, image.height * factor), Image.NEAREST)


def row_of(images, labels, gap=12, pad=18):
    width = sum(i.width for i in images) + gap * (len(images) - 1)
    sheet = Image.new('RGB', (width, max(i.height for i in images) + pad), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    x = 0
    for image, label in zip(images, labels):
        sheet.paste(image, (x, pad))
        draw.text((x + 2, 2), label, fill=(235, 235, 235))
        x += image.width + gap
    return sheet


def stack(rows, gap=10):
    sheet = Image.new('RGB', (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), (24, 24, 24))
    y = 0
    for row in rows:
        sheet.paste(row, (0, y))
        y += row.height + gap
    return sheet


def premultiplied(layer):
    """The layer as premultiplied sRGB RGBA8 (the form the originals' own smoothing was done in)."""
    out = bytearray()
    for r, g, b, a in zip(*layer.channels):
        if a <= 0:
            out += b'\0\0\0\0'
        else:
            out += bytes(min(255, max(0, round(255 * a * cs.to_srgb(min(1.0, v / a))))) for v in (r, g, b))
            out.append(min(255, round(255 * a)))
    return Image.frombytes('RGBA', layer.size, bytes(out))


SHOWN = 0.231   # docked, P1's HUD part: output pixels per original pixel


def reduced(layer, size):
    """The layer at `size` by area averaging in linear light."""
    from array import array
    planes = [Image.frombytes('F', layer.size, array('f', ch).tobytes()).resize(size, Image.BOX) for ch in layer.channels]
    return cs.Layer((0, 0, *size), [list(plane.get_flattened_data()) for plane in planes])


def proof(vec, originals, out, names):
    """Per picture: the vector drawn at the picture's own size, unfitted, against the original. The numbers are
    taken after both are reduced to the size the art is shown at, in 8-bit sRGB steps over black and white."""
    out.mkdir(parents=True, exist_ok=True)
    pictures = json.loads(Path(vec).read_text())['pictures']
    lines = []
    for name in names or sorted(pictures):
        image = Image.open(Path(originals) / f'{name}.png').convert('RGBA')
        box = (0, 0, *image.size)
        want = cs.from_image(image, box)
        vector = VectorPicture(pictures[name])
        vector.art = True
        got = vector.resample((0.0, 0.0, float(image.width), float(image.height)), box)
        small = (max(1, round(image.width * SHOWN)), max(1, round(image.height * SHOWN)))
        a, b = reduced(got, small), reduced(want, small)
        diffs = []
        for i in range(small[0] * small[1]):
            worst = 0.0
            for backdrop in (0.0, 1.0):
                for c in range(3):
                    x = a.channels[c][i] + (1 - a.channels[3][i]) * backdrop
                    y = b.channels[c][i] + (1 - b.channels[3][i]) * backdrop
                    worst = max(worst, abs(cs.to_srgb(min(1.0, x)) - cs.to_srgb(min(1.0, y))) * 255)
            diffs.append(worst)
        # Shape errors at full size: pixels where one is solid and the other clear (off by over a quarter).
        misplaced = sum(1 for x, y in zip(got.channels[3], want.channels[3]) if abs(x - y) > 0.25)
        lines.append(f'{name}: {image.size[0]} x {image.size[1]}, {len(pictures[name]["shapes"])} shapes; at shown size '
                     f'{small[0]} x {small[1]}: worst {max(diffs):.1f}/255, over 8/255: {sum(1 for d in diffs if d > 8)} of '
                     f'{len(diffs)} px; at full size, opacity off by over a quarter on {misplaced} of {len(want.channels[3])} px')
        print(lines[-1], flush=True)
        factor = 1 if image.width > 600 else 3 if image.width > 150 else 5
        back = (96, 60, 60)
        full = [abs(x - y) for x, y in zip(premultiplied(got).tobytes(), image.convert('RGBa').tobytes())]
        diff = bytes(min(255, 4 * max(full[i:i + 4])) for i in range(0, len(full), 4))
        row_of([enlarge(over_backdrop(want, back), factor), enlarge(over_backdrop(got, back), factor),
                enlarge(Image.frombytes('L', image.size, diff).convert('RGB'), factor),
                enlarge(over_backdrop(b, back), factor * 4), enlarge(over_backdrop(a, back), factor * 4)],
               ['original', 'vector', 'difference x4', 'original at shown size', 'vector at shown size']).save(
            out / f'{name}-proof.png')
    (out / 'PROOF.txt').write_text('\n'.join(lines) + '\n')


def to_straight(image):
    """Premultiplied sRGB RGBA8 back to straight alpha."""
    data = bytearray(image.tobytes())
    for i in range(0, len(data), 4):
        a = data[i + 3]
        if a:
            for k in range(3):
                data[i + k] = min(255, (data[i + k] * 255 + a // 2) // a)
    return Image.frombytes('RGBA', image.size, bytes(data))


def preview(vec, skin, out):
    out.mkdir(parents=True, exist_ok=True)
    pictures = json.loads(Path(vec).read_text())['pictures']
    spec = cs.load_skin(skin)
    back = (58, 78, 104)
    originals = {}
    held = [c['pane'] for c in spec['controls'] if c['control'] in ('A', 'B', 'ZR', 'GcRTrigger', 'DpadDown')]
    for set_name in cs.SET_NAMES:
        for height in cs.HEIGHTS:
            scenes = [('1:1 atlas (0.5.0 candidate)', cs.Scene(spec, set_name, height, originals)),
                      ('vector, not fitted', cs.Scene(spec, set_name, height, {n: VectorPicture(p) for n, p in pictures.items()}))]
            for label, bold in (('vector, grid-fitted, letters at the art\'s weight', False),
                                ('vector, grid-fitted, letters at full strength', True)):
                fitter = Fitter(pictures, spec, set_name, height, bold)
                scenes.append((label, cs.Scene(spec, set_name, height, {n: VectorPicture(p, fitter) for n, p in pictures.items()})))
            box = cs.bounds(*(b for _, _, _, b in scenes[0][1].entries))
            rows = []
            for state in ('released', 'held'):
                images = []
                for _, scene in scenes:
                    look = scene.look(box, sticks=True)
                    if state == 'held':
                        # Each held button: the look with it pressed, laid over the released look in its box.
                        for pane in held:
                            control = next(c for c in spec['controls'] if c['pane'] == pane)
                            part = cs.bounds(cs.rect(control, scene.k, spec['pressed_scale']))
                            patch = scene.look(part, pressed=pane, sticks=True)
                            for channel in range(4):
                                for y in range(part[1], part[3]):
                                    for x in range(part[0], part[2]):
                                        if box[0] <= x < box[2] and box[1] <= y < box[3]:
                                            look.channels[channel][(y - box[1]) * (box[2] - box[0]) + x - box[0]] = \
                                                patch.channels[channel][(y - part[1]) * (part[2] - part[0]) + x - part[0]]
                    images.append(enlarge(over_backdrop(look, back), 4))
                rows.append(row_of(images, [f'{label}; {state}' for label, _ in scenes]))
            path = out / f'{skin}-{set_name}-{height}.png'
            stack(rows).save(path)
            print(path, flush=True)


if __name__ == '__main__':
    if sys.argv[1] == 'proof':
        proof(sys.argv[2], sys.argv[3], Path(sys.argv[4]), sys.argv[5:])
    else:
        preview(sys.argv[2], sys.argv[3], Path(sys.argv[4]))
