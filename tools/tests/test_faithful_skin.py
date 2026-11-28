"""The textured skins are the size v0.4.0 drew them at.

    python3 -m unittest tools.tests.test_faithful_skin

Reads committed files only. How close the vector art is to the original pictures is not tested here:
`tools/vec_raster.py proof` measures it against the full-resolution originals, which are not in the repository.
"""
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))

import crisp_skin  # noqa: E402
import skin_scale_check  # noqa: E402

FIXTURE = ROOT / 'tools' / 'tests' / 'fixtures' / 'skin_pre_0_5.rs'
PLACEMENT = ROOT / 'crates' / 'sgpo-ui-cache-metadata' / 'src' / 'placement.rs'
# pane prefix tag: (v0.4.0 table, HUD part, output height)
SETS = {
    'p10': ('SWITCH_PRO_ALT', 'P1Parts', 1080), 'p72': ('SWITCH_PRO_ALT', 'P1Parts', 720),
    'c10': ('SWITCH_PRO_ALT', 'P1AltParts', 1080), 'c72': ('SWITCH_PRO_ALT', 'P1AltParts', 720),
    'g10': ('GAMECUBE_TRON', 'P1Parts', 1080), 'g72': ('GAMECUBE_TRON', 'P1Parts', 720),
    's10': ('GAMECUBE_TRON', 'P1AltParts', 1080), 's72': ('GAMECUBE_TRON', 'P1AltParts', 720),
}


def v040_background(table):
    """The v0.4.0 skin's root scale and its background's size in the skin's own units."""
    text = FIXTURE.read_text()
    root = float(re.search(rf'const {table}_ROOT_SCALE: f32 = ([0-9.]+);', text)[1])
    body = re.search(rf'const {table}_ELEMENTS: \[SkinElement; \d+\] = \[\s*image_static\((.*?)\),', text, re.S)[1]
    numbers = [float(n) for n in re.findall(r'-?\d+\.\d+', body)]
    return root, numbers[2:4]


def parts_scale(part):
    text = PLACEMENT.read_text()
    return float(re.search(rf'\(HudPart::{part}, false\) => at\([^,]+,[^,]+,\s*([0-9.]+)\)', text)[1])


class FaithfulSkin(unittest.TestCase):
    def test_each_pad_is_the_size_v0_4_0_drew_it_at(self):
        panes = {name: size for name, size, _, _ in skin_scale_check.read_blob(crisp_skin.BLOB.read_bytes())}
        for tag, (table, part, height) in SETS.items():
            root, (width, rows) = v040_background(table)
            k = parts_scale(part) * root * height / 1080
            # The whole pixels that hold what v0.4.0 drew, centred on the skin root.
            expected = [2 * math.ceil(side * k / 2 - 1e-9) for side in (width, rows)]
            # A vector skin's pane: the same pad plus a clear pixel on every side.
            expected = [side + 2 * crisp_skin.VECTOR_MARGIN for side in expected]
            self.assertIn(f'sgpo_{tag}_background', panes, f'{table} for {part} at {height}p')
            drawn = [side * height / 1080 for side in panes[f'sgpo_{tag}_background']]
            self.assertEqual(drawn, expected, f'{tag}: v0.4.0 drew {width * k:.2f} x {rows * k:.2f} pixels')


if __name__ == '__main__':
    unittest.main()
