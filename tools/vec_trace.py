"""Trace a skin's original pictures into flat vector shapes (pure Python + PIL).

    vec_trace.py <originals folder> <out.vec.json> [image name ...]

The art is flat: a few solid colours with smoothed edges. For each picture:

1. palette: clusters of its opaque colours (a cluster's colour is its most common value);
2. a pixel whose value lies between its two neighbours' (across, down or along a diagonal) is an edge shade:
   it is left "unknown" and then takes its nearest known neighbour's colour. Every other pixel (flat areas and
   the ridge of a thin stroke) takes the nearest palette colour. The palette is built from those pixels only;
3. connected regions of one colour; a region's holes are filled unless what they hold is transparent, because
   what sits inside a region is painted later, on top of it;
4. the outline of each filled region: marching squares at one half on a coverage field. A pixel on the
   boundary gets the share its colour has between the colour outside and the region's colour, so the outline
   runs through smoothed pixels where the edge really is (to well under a quarter of a pixel);
5. outlines are thinned to 0.1 px (Douglas-Peucker); an outline that is a circle to 0.35 px is stored as one.

Output: per picture, its size and its shapes in paint order (nesting depth, then area): colour, loops (outer
loops one way round, holes the other), and `circle` where fitted. Units are the picture's own pixels, y down.
"""
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

CLUSTER = int(os.environ.get('VEC_CLUSTER', '5'))   # Chebyshev radius of a palette cluster
MIN_CLUSTER = 12     # pixels a palette colour needs
MIN_REGION = 8       # pixels a region needs; smaller ones join their neighbour
SHADE_REGION = 60    # a thin region smaller than this, in a colour a far larger region has, is an edge shade
TOLERANCE = 0.1      # outline thinning, pixels
CIRCLE = 0.35        # largest distance from a fitted circle, pixels
CUT_WORST, CUT_MEAN = 0.75, 0.15   # the same for a circle its picture cuts off: at most, and on average
UNKNOWN = 255
NONZERO = re.compile(rb'[^\x00]')


def between_mask(premult):
    """255 where a pixel's value lies strictly between its two neighbours' in some direction: an edge shade."""
    r, g, b, a = premult.split()
    s = ImageChops.add(ImageChops.add(r, g, scale=2), ImageChops.add(b, a, scale=2), scale=2)
    w, h = s.size
    padded = Image.new('L', (w + 2, h + 2), 0)
    padded.paste(s, (1, 1))
    out = Image.new('L', (w, h), 0)
    for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
        one = padded.crop((1 + dx, 1 + dy, 1 + dx + w, 1 + dy + h))
        other = padded.crop((1 - dx, 1 - dy, 1 - dx + w, 1 - dy + h))
        low, high = ImageChops.darker(one, other), ImageChops.lighter(one, other)
        span = ImageChops.subtract(high, low)
        margin = span.point(lambda v: max(3, v // 5))
        above = ImageChops.subtract(s, ImageChops.add(low, margin)).point(lambda v: 255 if v else 0)
        below = ImageChops.subtract(ImageChops.subtract(high, margin), s).point(lambda v: 255 if v else 0)
        wide = span.point(lambda v: 255 if v >= 10 else 0)
        out = ImageChops.lighter(out, ImageChops.darker(ImageChops.darker(above, below), wide))
    # A pixel that is neither clear nor solid is the edge of a shape against nothing.
    return ImageChops.lighter(out, a.point(lambda v: 255 if 0 < v < 250 else 0))


def palette_of(image, between):
    """Clusters of the opaque colours of the pixels that are not edge shades; transparent is entry 0."""
    flat = image.copy()
    flat.paste((0, 0, 0, 0), mask=between)
    counts = Counter()
    for n, colour in flat.getcolors(maxcolors=image.width * image.height):
        if colour[3] >= 250:
            counts[colour[:3]] += n
    clusters = []
    for colour, n in counts.most_common():
        for cluster in clusters:
            if max(abs(a - b) for a, b in zip(colour, cluster[0])) <= CLUSTER:
                cluster[1] += n
                break
        else:
            clusters.append([colour, n])
    clusters = [c for c in sorted(clusters, key=lambda c: -c[1]) if c[1] >= MIN_CLUSTER][:40]
    kept = []
    for colour, n in clusters:
        # A small colour on the line between two larger ones is the ridge of a stroke too thin to reach its
        # own colour, not a colour of the art.
        mixed = False
        for (a, na), (b, nb) in ((x, y) for i, x in enumerate(clusters) for y in clusters[i + 1:]):
            if n * 4 >= min(na, nb):
                continue
            span = [q - p for p, q in zip(a, b)]
            length = sum(s * s for s in span)
            if length < 400:
                continue
            share = sum((c - p) * s for c, p, s in zip(colour, a, span)) / length
            if 0.12 < share < 0.88 and max(abs(c - (p + share * s)) for c, p, s in zip(colour, a, span)) <= 6:
                mixed = True
                break
        if not mixed:
            kept.append(colour)
    return [(0, 0, 0, 0)] + [(*c, 255) for c in kept]


def labels_of(premult, palette, between):
    """Nearest palette index per pixel (bytearray); UNKNOWN on edge shades."""
    w, h = premult.size
    bands = premult.split()
    best = Image.new('L', (w, h), 255)
    label = Image.new('L', (w, h), UNKNOWN)
    for index, colour in enumerate(palette):
        distance = None
        for band, value in zip(bands, colour):
            d = ImageChops.difference(band, Image.new('L', (w, h), value))
            distance = d if distance is None else ImageChops.lighter(distance, d)
        closer = ImageChops.subtract(best, distance).point(lambda v: 255 if v else 0)
        label.paste(index, mask=closer)
        best = ImageChops.darker(best, distance)
    label.paste(UNKNOWN, mask=between)
    return bytearray(label.tobytes())


def settle(label, pixels, palette, w, h, reach=6):
    """Give every unknown pixel a colour. An edge shade is a mix of the colours on its two sides: along each of
    the four axes, walk out both ways (up to `reach` pixels) to the first known pixels; the axis with the
    shortest walk gives the pair, and the pixel takes the nearer of the two. Uses only what was known before
    the call, so the result does not depend on scan order. What is left takes a known neighbour's colour."""
    known = bytes(label)
    for i, v in enumerate(known):
        if v != UNKNOWN:
            continue
        x, y = i % w, i // w
        best = None
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            ends = []
            for sign in (1, -1):
                for step in range(1, reach + 1):
                    xx, yy = x + sign * step * dx, y + sign * step * dy
                    if not (0 <= xx < w and 0 <= yy < h):
                        ends.append((step, 0))          # beyond the picture there is nothing
                        break
                    found = known[yy * w + xx]
                    if found != UNKNOWN:
                        ends.append((step, found))
                        break
            if len(ends) == 2 and (best is None or ends[0][0] + ends[1][0] < best[0]):
                best = (ends[0][0] + ends[1][0], ends[0][1], ends[1][1])
        if best:
            at = 4 * i
            label[i] = min(best[1:], key=lambda v: sum(abs(pixels[at + k] - palette[v][k]) for k in range(4)))
    for _ in range(64):
        unknown = [i for i, v in enumerate(label) if v == UNKNOWN]
        if not unknown:
            return
        updates = []
        for i in unknown:
            x, y = i % w, i // w
            near = {label[j] for j in ((i - 1) if x else i, (i + 1) if x + 1 < w else i, (i - w) if y else i,
                                       (i + w) if y + 1 < h else i)} - {UNKNOWN}
            if near:
                at = 4 * i
                updates.append((i, min(near, key=lambda v: sum(abs(pixels[at + k] - palette[v][k]) for k in range(4)))))
        if not updates:
            for i in unknown:
                label[i] = 0
            return
        for i, v in updates:
            label[i] = v


def regions_of(label, w, h):
    """Connected regions (8-neighbour, so a thin diagonal stroke stays whole) of equal label: a list of
    (label, runs) with runs (y, x0, x1)."""
    parent = []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    runs, previous = [], []
    for y in range(h):
        row = label[y * w:(y + 1) * w]
        current, x = [], 0
        while x < w:
            v, x0 = row[x], x
            x += 1
            while x < w and row[x] == v:
                x += 1
            parent.append(len(parent))
            current.append((x0, x, v, len(runs)))
            runs.append((y, x0, x, v))
        i = j = 0
        while i < len(previous) and j < len(current):
            a, b = previous[i], current[j]
            if a[2] == b[2] and a[0] <= b[1] and b[0] <= a[1]:
                ra, rb = find(a[3]), find(b[3])
                if ra != rb:
                    parent[rb] = ra
            if a[1] < b[1]:
                i += 1
            else:
                j += 1
        previous = current
    groups = {}
    for index, (y, x0, x1, v) in enumerate(runs):
        groups.setdefault(find(index), (v, []))[1].append((y, x0, x1))
    return list(groups.values())


def flood_outside(mask, w, h):
    """Mark with 2 every 0 cell of `mask` (bytearray, 1 = region) reachable from the border (4-neighbour)."""
    stack = [i for i in range(w) if not mask[i]] + [(h - 1) * w + i for i in range(w) if not mask[(h - 1) * w + i]]
    stack += [y * w for y in range(h) if not mask[y * w]] + [y * w + w - 1 for y in range(h) if not mask[y * w + w - 1]]
    while stack:
        i = stack.pop()
        if mask[i]:
            continue
        mask[i] = 2
        x = i % w
        if x and not mask[i - 1]:
            stack.append(i - 1)
        if x + 1 < w and not mask[i + 1]:
            stack.append(i + 1)
        if i >= w and not mask[i - w]:
            stack.append(i - w)
        if i + w < len(mask) and not mask[i + w]:
            stack.append(i + w)


class Region:
    def __init__(self, index, runs, label, pixels, palette, w, h):
        self.index = index
        self.area = sum(x1 - x0 for _, x0, x1 in runs)
        # The region's own colour: the commonest value of its solid pixels (the palette entry when it has none).
        own = Counter()
        for y, x0, x1 in runs:
            row = pixels[4 * (y * w + x0):4 * (y * w + x1)]
            own.update(tuple(row[i:i + 3]) for i in range(0, len(row), 4) if row[i + 3] == 255)
        self.colour = own.most_common(1)[0][0] if own else palette[index][:3]
        self.runs = runs
        self.sample = (runs[0][1], runs[0][0])
        x0 = min(r[1] for r in runs) - 2
        y0 = min(r[0] for r in runs) - 2
        x1 = max(r[2] for r in runs) + 2
        y1 = max(r[0] for r in runs) + 3
        self.box = (x0, y0, x1, y1)
        self.w, self.h = x1 - x0, y1 - y0
        mask = bytearray(self.w * self.h)
        for y, a, b in runs:
            at = (y - y0) * self.w + a - x0
            mask[at:at + b - a] = b'\x01' * (b - a)
        flood_outside(mask, self.w, self.h)
        # What the region encloses is painted later, on top of it, so it is filled (4); a transparent pixel
        # inside stays open (2).
        for i, v in enumerate(mask):
            if not v:
                mask[i] = 2 if label[(i // self.w + y0) * w + i % self.w + x0] == 0 else 4
        self.encloses = bytes(0 if v == 2 else 255 for v in mask)
        # Beside an open pixel the fill stops one pixel short, under the shape that is painted over it there.
        rw = self.w
        back = [i for i, v in enumerate(mask) if v == 4 and any(
            mask[j] == 2 for j in (i - rw - 1, i - rw, i - rw + 1, i - 1, i + 1, i + rw - 1, i + rw, i + rw + 1)
            if 0 <= j < len(mask))]
        for i in back:
            mask[i] = 2
        self.filled = bytes(0 if v == 2 else 255 for v in mask)
        self.own = mask

    def holds(self, x, y):
        x0, y0, x1, y1 = self.box
        return x0 <= x < x1 and y0 <= y < y1 and self.encloses[(y - y0) * self.w + x - x0] != 0


LINEAR = [(v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4) for v in range(256)]
SHARE_IN_LINEAR_LIGHT = os.environ.get('VEC_SHARE', 'srgb') == 'linear'


def light(premultiplied):
    """A premultiplied sRGB RGBA value as the four numbers a share is measured in."""
    r, g, b, a = premultiplied
    if not SHARE_IN_LINEAR_LIGHT:
        return (r, g, b, a)
    if a == 0:
        return (0.0, 0.0, 0.0, 0.0)
    k = a / 255
    return tuple(255 * k * LINEAR[min(255, round(v * 255 / a))] for v in (r, g, b)) + (float(a),)


def coverage(region, label, pixels, palette, w, h):
    """The region's filled mask as 0..255, with boundary pixels placed between the outside and inside colours."""
    rw, rh = region.w, region.h
    x0, y0 = region.box[:2]
    field = bytearray(region.filled)
    image = Image.frombytes('L', (rw, rh), region.filled)
    zone = ImageChops.subtract(image.filter(ImageFilter.MaxFilter(3)), image.filter(ImageFilter.MinFilter(3)))
    inside = palette[region.index]
    places = [m.start() for m in NONZERO.finditer(zone.tobytes())]
    for i in places:
        cx, cy = i % rw, i // rw
        gx, gy = cx + x0, cy + y0
        if not (0 <= gx < w and 0 <= gy < h):
            continue
        if region.filled[i] and region.own[i] != 1:
            continue                                   # an inner region's pixel: stays covered
        votes = Counter()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < rw and 0 <= ny < rh and not region.filled[ny * rw + nx]:
                    px, py = nx + x0, ny + y0
                    votes[label[py * w + px] if 0 <= px < w and 0 <= py < h else 0] += 2 if (dx, dy) == (0, 0) else 1
        if not votes:
            continue
        outside = palette[votes.most_common(1)[0][0]]
        if sum((a - b) ** 2 for a, b in zip(inside, outside)) < 40:
            continue
        at = 4 * (gy * w + gx)
        if outside[3] == 0:
            field[i] = pixels[at + 3]                    # against nothing, the share is the opacity
            continue
        if pixels[at + 3] < 250:
            continue                                     # see-through beside a solid colour: a third shape's edge
        here = light(pixels[at:at + 4])
        low, high = light(outside), light(inside)
        span = [a - b for a, b in zip(high, low)]
        share = sum((v - b) * s for v, b, s in zip(here, low, span)) / sum(s * s for s in span)
        field[i] = max(0, min(255, round(255 * share)))
    return field, places


def outlines(field, places, rw, rh):
    """Closed loops where `field` crosses one half: marching squares over the cells that touch a boundary pixel."""
    level = 127.5
    cells = set()
    for i in places:
        x, y = i % rw, i // rw
        for cx, cy in ((x - 1, y - 1), (x, y - 1), (x - 1, y), (x, y)):
            if 0 <= cx < rw - 1 and 0 <= cy < rh - 1:
                cells.add((cx, cy))
    points, links = {}, {}

    def cross(key, ax, ay, bx, by):
        if key not in points:
            fa, fb = field[ay * rw + ax], field[by * rw + bx]
            t = (level - fa) / (fb - fa)
            points[key] = (ax + 0.5 + t * (bx - ax), ay + 0.5 + t * (by - ay))
        return key

    for x, y in cells:
        a, b = field[y * rw + x] > level, field[y * rw + x + 1] > level
        d, c = field[(y + 1) * rw + x] > level, field[(y + 1) * rw + x + 1] > level
        case = a | b << 1 | c << 2 | d << 3
        if case in (0, 15):
            continue
        top = lambda: cross(('h', x, y), x, y, x + 1, y)                    # noqa: E731
        bottom = lambda: cross(('h', x, y + 1), x, y + 1, x + 1, y + 1)     # noqa: E731
        left = lambda: cross(('v', x, y), x, y, x, y + 1)                   # noqa: E731
        right = lambda: cross(('v', x + 1, y), x + 1, y, x + 1, y + 1)      # noqa: E731
        if case in (5, 10):
            middle = (field[y * rw + x] + field[y * rw + x + 1] + field[(y + 1) * rw + x]
                      + field[(y + 1) * rw + x + 1]) / 4 > level
            around_b_d = (case == 5) == middle
            pairs = [(top, right), (left, bottom)] if around_b_d else [(left, top), (right, bottom)]
        else:
            pairs = [{1: (left, top), 2: (top, right), 3: (left, right), 4: (right, bottom), 6: (top, bottom),
                      7: (left, bottom), 8: (left, bottom), 9: (top, bottom), 11: (right, bottom),
                      12: (left, right), 13: (top, right), 14: (left, top)}[case]]
        for p, q in pairs:
            p, q = p(), q()
            links.setdefault(p, []).append(q)
            links.setdefault(q, []).append(p)
    loops, seen = [], set()
    for start in links:
        if start in seen or len(links[start]) != 2:
            continue
        loop, previous, here = [], None, start
        while here not in seen:
            seen.add(here)
            loop.append(points[here])
            following = [n for n in links[here] if n != previous]
            if not following or len(links[here]) != 2:
                break
            previous, here = here, following[0]
        if len(loop) >= 3:
            loops.append(loop)
    return loops


def area_of(loop):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1])) / 2


def within(point, loop):
    x, y = point
    inside = False
    for (ax, ay), (bx, by) in zip(loop, loop[1:] + loop[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            inside = not inside
    return inside


def thin(loop, tolerance=TOLERANCE):
    """Douglas-Peucker on a closed loop."""
    if len(loop) < 5:
        return loop
    far = max(range(len(loop)), key=lambda i: (loop[i][0] - loop[0][0]) ** 2 + (loop[i][1] - loop[0][1]) ** 2)
    keep = {0, far}
    stack = [(0, far), (far, len(loop))]
    while stack:
        a, b = stack.pop()
        ax, ay = loop[a]
        bx, by = loop[b % len(loop)]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy) or 1e-9
        worst, at = 0.0, None
        for i in range(a + 1, b):
            px, py = loop[i]
            d = abs((px - ax) * dy - (py - ay) * dx) / norm if norm > 1e-6 else math.hypot(px - ax, py - ay)
            if d > worst:
                worst, at = d, i
        if at is not None and worst > tolerance:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [loop[i] for i in sorted(keep)]


def circle_of(loop, size=None):
    """(cx, cy, r) when the loop is a circle to CIRCLE pixels, else None (algebraic least squares). Points on
    the picture's border are left out: a shape cut off by its picture is still the circle it was drawn as.
    Such a shape is flattened a little where it is cut, so one that reaches the border is also taken as a
    circle when it is within CUT_MEAN pixels of it on average and CUT_WORST at most."""
    if size:
        inner = [p for p in loop if 0.75 < p[0] < size[0] - 0.75 and 0.75 < p[1] < size[1] - 0.75]
        if len(inner) * 2 < len(loop):
            return None
        loop = inner
    n = len(loop)
    if n < 12:
        return None
    mx = sum(p[0] for p in loop) / n
    my = sum(p[1] for p in loop) / n
    suu = suv = svv = suuu = svvv = suvv = svuu = 0.0
    for x, y in loop:
        u, v = x - mx, y - my
        suu += u * u
        suv += u * v
        svv += v * v
        suuu += u * u * u
        svvv += v * v * v
        suvv += u * v * v
        svuu += v * u * u
    det = suu * svv - suv * suv
    if abs(det) < 1e-9:
        return None
    uc = (svv * (suuu + suvv) - suv * (svvv + svuu)) / (2 * det)
    vc = (suu * (svvv + svuu) - suv * (suuu + suvv)) / (2 * det)
    r = math.sqrt(uc * uc + vc * vc + (suu + svv) / n)
    cx, cy = mx + uc, my + vc
    if r < 2:
        return None
    off = [abs(math.hypot(x - cx, y - cy) - r) for x, y in loop]
    cut = size and (cx - r < 1.5 or cy - r < 1.5 or cx + r > size[0] - 1.5 or cy + r > size[1] - 1.5)
    if max(off) > CIRCLE and not (cut and max(off) <= CUT_WORST and sum(off) / n <= CUT_MEAN):
        return None
    return cx, cy, r


SHADE = os.environ.get('VEC_SHADE', '0') == '1'
STEPS = (2, 3, 4, 5, 7, 9, 12, 16)      # band limits: diagonal steps from a boundary, picture pixels


def shade_of(region, pixels, w):
    """(base colour, bands, ramp) for a region lit from the upper left; no bands and no ramp when it is flat
    to 3 levels.

    For every solid pixel that is not on the region's boundary: `ul` and `lr`, the diagonal steps to where the
    region ends toward the upper left and toward the lower right. The pixels far from both ends give the base:
    a colour that may change evenly with position (`ramp`: {at: [x, y], per_px: [[gx, gy] per channel]}), its
    value at `at` being the base colour. With that drift taken out, a pixel nearer the lower-right end belongs
    to a dark band by `lr`, the others to a light band by `ul`; a band's colour is the middle colour of its
    pixels. A band is [dx, dy, colour]: the part of the shape not covered by the shape moved by (dx, dy).
    Largest shift first, as they are painted."""
    cells = set()
    for y, x0, x1 in region.runs:
        cells.update((x, y) for x in range(x0, x1))
    lr, ul = {}, {}
    for x, y in sorted(cells, key=lambda c: (-c[1], -c[0])):          # bottom row first
        lr[(x, y)] = lr.get((x + 1, y + 1), -1) + 1
    for x, y in sorted(cells, key=lambda c: (c[1], c[0])):            # top row first
        ul[(x, y)] = ul.get((x - 1, y - 1), -1) + 1
    inner = []
    for x, y in cells:
        at = 4 * (y * w + x)
        if pixels[at + 3] == 255 and all(n in cells for n in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))):
            inner.append((ul[(x, y)], lr[(x, y)], tuple(pixels[at:at + 3]), x, y))
    flat = (list(region.colour), [], None)
    if len(inner) < 40:
        return flat

    def middle(values):
        return sorted(values)[len(values) // 2]

    depths = sorted(min(u, l) for u, l, _, _, _ in inner)
    deep = max(2, min(depths[len(depths) * 4 // 5], STEPS[-1]))
    far = [(c, x, y) for u, l, c, x, y in inner if min(u, l) >= deep]
    if len(far) < 6:
        return flat
    # The even drift: least squares of each channel on position, about the far pixels' centre.
    mx = sum(x for _, x, _ in far) / len(far)
    my = sum(y for _, _, y in far) / len(far)
    sxx = sum((x - mx) ** 2 for _, x, _ in far)
    syy = sum((y - my) ** 2 for _, _, y in far)
    sxy = sum((x - mx) * (y - my) for _, x, y in far)
    det = sxx * syy - sxy * sxy
    slopes = [[0.0, 0.0] for _ in range(3)]
    if det > 1e-6 * max(1.0, sxx * syy) and len(far) >= 200:
        for k in range(3):
            mean = sum(c[k] for c, _, _ in far) / len(far)
            sxc = sum((x - mx) * (c[k] - mean) for c, x, _ in far)
            syc = sum((y - my) * (c[k] - mean) for c, _, y in far)
            slopes[k] = [(sxc * syy - syc * sxy) / det, (syc * sxx - sxc * sxy) / det]
        xs = [x for _, x, _ in far]
        ys = [y for _, _, y in far]
        span = max(abs(g[0]) * (max(xs) - min(xs)) + abs(g[1]) * (max(ys) - min(ys)) for g in slopes)
        if span <= 3:
            slopes = [[0.0, 0.0] for _ in range(3)]
    drift = any(g[0] or g[1] for g in slopes)

    def level(c, x, y, k):
        return c[k] - slopes[k][0] * (x - mx) - slopes[k][1] * (y - my)

    def colour_of(group):
        return [max(0, min(255, round(middle([level(c, x, y, k) for c, x, y in group])))) for k in range(3)]

    base = colour_of(far)
    bands = []
    for sign in (-1, 1):
        side, low = [], 0
        for high in STEPS:
            if low >= deep:
                break
            if sign < 0:
                group = [(c, x, y) for u, l, c, x, y in inner if l < u and low <= l < high]
            else:
                group = [(c, x, y) for u, l, c, x, y in inner if u <= l and low <= u < high]
            if len(group) >= 6:
                side.append([sign * high, sign * high, colour_of(group)])
            low = high
        while side and max(abs(x - y) for x, y in zip(side[-1][2], base)) <= 3:
            side.pop()
        bands += side
    bands.sort(key=lambda band: -abs(band[0]))
    ramp = {'at': [round(mx, 2), round(my, 2)], 'per_px': [[round(g[0], 5), round(g[1], 5)] for g in slopes]} if drift else None
    return base, bands, ramp


def thin_region(runs):
    """Whether no pixel of the region has all eight neighbours in it (it is at most two pixels wide)."""
    cells = {(x, y) for y, a, b in runs for x in range(a, b)}
    return not any(all((x + dx, y + dy) in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)) for x, y in cells)


def trace(path):
    image = Image.open(path).convert('RGBA')
    w, h = image.size
    premult = image.convert('RGBa')
    between = between_mask(premult)
    palette = palette_of(image, between)
    pixels = premult.tobytes()
    label = labels_of(premult, palette, between)
    settle(label, pixels, palette, w, h)
    for _ in range(2):                                  # small regions join a neighbour
        found = regions_of(label, w, h)
        largest = Counter()
        for v, runs in found:
            largest[v] = max(largest[v], sum(b - a for _, a, b in runs))
        small = []
        for v, runs in found:
            area = sum(b - a for _, a, b in runs)
            if area < MIN_REGION or (v and area < SHADE_REGION and largest[v] >= 10 * area and thin_region(runs)):
                small.append(runs)
        if not small:
            break
        for runs in small:
            for y, a, b in runs:
                label[y * w + a:y * w + b] = bytes([UNKNOWN]) * (b - a)
        settle(label, pixels, palette, w, h)
    regions = [Region(v, runs, label, pixels, palette, w, h) for v, runs in regions_of(label, w, h) if v]
    shapes = []
    for region in regions:
        depth = sum(1 for other in regions if other is not region and other.holds(*region.sample))
        field, places = coverage(region, label, pixels, palette, w, h)
        x0, y0 = region.box[:2]
        loops = [[(x + x0, y + y0) for x, y in loop] for loop in outlines(field, places, region.w, region.h)]
        loops = [loop for loop in loops if abs(area_of(loop)) >= 1.0]
        if not loops:
            continue
        out = []
        for loop in loops:
            hole = sum(1 for other in loops if other is not loop and within(loop[0], other)) % 2 == 1
            if (area_of(loop) < 0) != hole:
                loop = loop[::-1]
            entry = {'hole': hole}
            circle = circle_of(loop, (w, h))
            if circle:
                entry['circle'] = [round(v, 3) for v in circle]
            entry['points'] = [[round(x, 2), round(y, 2)] for x, y in thin(loop)]
            out.append(entry)
        shape = {'colour': list(region.colour), 'depth': depth,
                 'area': round(sum(area_of([tuple(p) for p in e['points']]) for e in out), 1), 'loops': out}
        if SHADE:
            base, bands, ramp = shade_of(region, pixels, w)
            if bands or ramp:
                shape['colour'] = base
            if bands:
                shape['shade'] = bands
            if ramp:
                shape['ramp'] = ramp
        shapes.append((shape, region))
    shapes.sort(key=lambda pair: (pair[0]['depth'], -abs(pair[0]['area'])))
    for shape, region in shapes:
        if 'shade' in shape:
            # The shapes painted straight over this one inside it: their outlines are this region's holes.
            over = [j for j, (other, inner) in enumerate(shapes)
                    if other['depth'] == shape['depth'] + 1 and region.holds(*inner.sample)]
            if over:
                shape['over'] = over
    shapes = [shape for shape, _ in shapes]
    return {'size': [w, h], 'palette': ['#%02x%02x%02x' % c[:3] for c in palette[1:]], 'shapes': shapes}


def main():
    folder, out = Path(sys.argv[1]), Path(sys.argv[2])
    names = sys.argv[3:] or sorted(p.stem for p in folder.glob('*.png'))
    result = json.loads(out.read_text()) if out.exists() else {'unit': 'picture pixels, y down', 'pictures': {}}
    for name in names:
        traced = trace(folder / f'{name}.png')
        result['pictures'][name] = traced
        points = sum(len(l['points']) for s in traced['shapes'] for l in s['loops'])
        circles = sum(1 for s in traced['shapes'] for l in s['loops'] if 'circle' in l)
        print(f"{name}: {traced['size']} palette {len(traced['palette'])} shapes {len(traced['shapes'])} "
              f"loops {sum(len(s['loops']) for s in traced['shapes'])} circles {circles} points {points}", flush=True)
    out.write_text(json.dumps(result, separators=(',', ':')) + '\n')


if __name__ == '__main__':
    main()
