"""Straight edges of the vector skins lie on pixel boundaries.

    python3 -m unittest tools.tests.test_straight_edges

Reads the committed atlases. Across a straight-sided sprite, the first pixel that is not clear must already be
the edge at full strength; a paler or see-through pixel there means the edge fell between two pixels.

- Switch-style: the pressed capture button (a square with a light rim) along its middle row and column, and
  the four pressed d-pad arms across their straight-sided half. These sprites are drawn over the dark pad, so
  an edge between pixels shows as a pixel darker than the rim.
- GameCube-style: the released trigger bars down their middle column, top and bottom: fully opaque.
"""
import json
import sys
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import crisp_skin as cs  # noqa: E402

RIM = 232       # the rims are 237 and 239; the pad under them is 41 to 52


def ends(pixels):
    """The first and the last pixel of a line that are not clear."""
    seen = [p for p in pixels if p[3]]
    return seen[0], seen[-1]


class StraightEdges(unittest.TestCase):
    def lines(self, spec, set_name, height, wanted):
        """{label: pixels along the line} for each (pane, 'row' or 'column', place from 0 to 1)."""
        stem = cs.file_stem(spec, set_name, height)
        atlas = Image.open(cs.SKINS / f'{stem}.png').convert('RGBA')
        rects = json.loads((cs.SKINS / f'{stem}.atlas.json').read_text())['panes']
        out = {}
        for pane, way, place in wanted:
            x, y, w, h = rects[pane]
            if way == 'row':
                row = y + min(h - 1, int(h * place))
                out[f'{stem} {pane} row {row - y}'] = [atlas.getpixel((x + i, row)) for i in range(w)]
            else:
                column = x + min(w - 1, int(w * place))
                out[f'{stem} {pane} column {column - x}'] = [atlas.getpixel((column, y + i)) for i in range(h)]
        return out

    def test_switch_capture_and_dpad_rims_start_at_full_strength(self):
        wanted = [('capture', 'row', 0.5), ('capture', 'column', 0.5),
                  ('dpad_up', 'row', 0.3), ('dpad_down', 'row', 0.7),
                  ('dpad_left', 'column', 0.5), ('dpad_right', 'column', 0.5)]
        soft, checked = [], 0
        for spec, set_name, height in cs.sets():
            if spec['skin'] != 'switch_pro_alt_builtin':
                continue
            for label, pixels in self.lines(spec, set_name, height, wanted).items():
                checked += 1
                for which, pixel in zip(('first', 'last'), ends(pixels)):
                    if pixel[3] != 255 or pixel[0] < RIM:
                        soft.append(f'{label}: {which} pixel {pixel}')
        self.assertEqual(checked, 4 * len(wanted))
        self.assertEqual(soft, [], f'{len(soft)} edges between pixels')

    def test_gamecube_trigger_bars_are_whole_pixels_tall(self):
        wanted = [('gc_l_trigger_u', 'column', 0.5), ('gc_r_trigger_u', 'column', 0.5)]
        soft, checked = [], 0
        for spec, set_name, height in cs.sets():
            if spec['skin'] != 'gamecube_tron_builtin':
                continue
            for label, pixels in self.lines(spec, set_name, height, wanted).items():
                checked += 1
                for which, pixel in zip(('top', 'bottom'), ends(pixels)):
                    if pixel[3] != 255:
                        soft.append(f'{label}: {which} pixel {pixel}')
        self.assertEqual(checked, 4 * len(wanted))
        self.assertEqual(soft, [], f'{len(soft)} edges between pixels')


if __name__ == '__main__':
    unittest.main()
