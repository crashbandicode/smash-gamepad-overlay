"""The textured skins look as v0.4.0 drew them: the same art at the same sizes, only resampled offline.

    python3 -m unittest tools.tests.test_faithful_skin

The size test reads committed files only. The look test needs the full-resolution originals
(`SGPO_ORIGINAL_SKINS`), which are not in the repository, and is skipped without them.
"""
import math
import os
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
            if tag[0] in 'pc':      # the vector skin's pane: the same pad plus a clear pixel on every side
                expected = [side + 2 * crisp_skin.VECTOR_MARGIN for side in expected]
            self.assertIn(f'sgpo_{tag}_background', panes, f'{table} for {part} at {height}p')
            drawn = [side * height / 1080 for side in panes[f'sgpo_{tag}_background']]
            self.assertEqual(drawn, expected, f'{tag}: v0.4.0 drew {width * k:.2f} x {rows * k:.2f} pixels')

    @unittest.skipUnless(os.environ.get('SGPO_ORIGINAL_SKINS'), 'needs the full-resolution originals')
    def test_every_state_is_the_original_look(self):
        """Nothing pressed, and each button pressed alone: the sprites as the plugin draws them against the
        original art composed as v0.4.0 composed it. The few steps allowed are 8-bit alpha on faint edges."""
        atlases = crisp_skin.rendered()
        self.assertEqual(len(atlases), len(SETS))
        for (spec, set_name, height, image, rects, errors), kept in zip(atlases, crisp_skin.committed()):
            label = crisp_skin.file_stem(spec, set_name, height)
            self.assertEqual(image.tobytes(), kept[3].tobytes(), f'{label}: the committed atlas is not the originals resampled')
            for state, error in errors.items():
                self.assertLessEqual(error, 8.0, (label, state))


if __name__ == '__main__':
    unittest.main()
