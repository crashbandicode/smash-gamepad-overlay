"""Replace the traced letters A, B, X, Y of the Switch skin by stroke letters.

    vec_glyphs.py <vec.json> <skin json name> <originals folder>

A traced letter is a filled outline of strokes 2.4 px wide; at the size it is shown (6.6 px tall) only a stroke
that knows its centre line can be put on the pixel grid. For each face button's own picture and for the four
letters in the background: the letter's inked box is measured in the ORIGINAL picture (the pixels that are
more ink than ground, in a window round the button's centre), the traced shapes in that box are removed, and
one `glyph` shape takes their place: {glyph, box, width, colour}. The letter forms are in `vec_raster.GLYPHS`
(centre lines in a unit box, read off the art: a light geometric sans).

Stroke width: 2.38 px, measured across the upright stems of Y and B in their own pictures and of Y in the
background (`tools/vec_stem.py`: 2.38, 2.35, 2.38).
"""
import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vec_raster as vr  # noqa: E402

cs = vr.cs
LETTERS = {'face_a': 'A', 'face_b': 'B', 'face_x': 'X', 'face_y': 'Y'}
STROKE = 2.38
REACH = 21


def inked(image, centre):
    """(box, ink colour) of the letter round `centre`: the pixels that are more ink than ground."""
    x0, y0 = round(centre[0]) - REACH, round(centre[1]) - REACH
    window = [[image.getpixel((x, y))[:3] for x in range(x0, x0 + 2 * REACH)] for y in range(y0, y0 + 2 * REACH)]
    ground = Counter(v for row in window for v in row).most_common(1)[0][0]
    ink = max((v for row in window for v in row), key=lambda v: abs(v[0] - ground[0]))
    marks = [(x0 + i, y0 + j) for j, row in enumerate(window) for i, v in enumerate(row)
             if (v[0] - ground[0]) / (ink[0] - ground[0]) >= 0.5]
    xs, ys = [m[0] for m in marks], [m[1] for m in marks]
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1), ink


def replace(picture, letter, box, colour):
    """Swap the traced shapes that lie inside `box` (grown by two pixels) for a glyph."""
    found = []
    for index, shape in enumerate(picture['shapes']):
        if 'glyph' in shape:
            continue
        xs = [p[0] for loop in shape['loops'] for p in loop['points']]
        ys = [p[1] for loop in shape['loops'] for p in loop['points']]
        if min(xs) >= box[0] - 2 and min(ys) >= box[1] - 2 and max(xs) <= box[2] + 2 and max(ys) <= box[3] + 2:
            found.append(index)
    depth = max((picture['shapes'][i]['depth'] for i in found), default=max(s['depth'] for s in picture['shapes']) + 1)
    picture['shapes'] = [s for i, s in enumerate(picture['shapes']) if i not in found]
    picture['shapes'].append({'glyph': letter, 'box': list(box), 'width': STROKE, 'colour': list(colour),
                              'depth': depth, 'area': 0.0, 'loops': []})
    picture['shapes'].sort(key=lambda s: s['depth'])
    return len(found)


def main():
    path = Path(sys.argv[1])
    data = json.loads(path.read_text())
    spec = cs.load_skin(sys.argv[2])
    folder = Path(sys.argv[3])
    pictures = data['pictures']
    background = next(c for c in spec['controls'] if c['kind'] == 'static')
    back = Image.open(folder / f"{background['image']}.png").convert('RGBA')
    for control in spec['controls']:
        letter = LETTERS.get(control['image'])
        if not letter:
            continue
        image = Image.open(folder / f"{control['image']}.png").convert('RGBA')
        box, ink = inked(image, (image.width / 2, image.height / 2))
        gone = replace(pictures[control['image']], letter, box, ink)
        print(f"{control['image']}: {letter} box {box} ink {ink}; {gone} traced shapes replaced")
        cx = (control['centre'][0] - background['centre'][0] + background['size'][0] / 2) * back.width / background['size'][0]
        cy = (background['size'][1] / 2 - (control['centre'][1] - background['centre'][1])) * back.height / background['size'][1]
        box, ink = inked(back, (cx, cy))
        gone = replace(pictures[background['image']], letter, box, ink)
        print(f"background: {letter} box {box} ink {ink}; {gone} traced shapes replaced")
    path.write_text(json.dumps(data, separators=(',', ':')) + '\n')


main()
