"""Compare the committed GameCube trigger pixels with the original art, not a second vector render."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import crisp_skin as cs


@unittest.skipUnless(os.environ.get('SGPO_ORIGINAL_SKINS'), 'requires the original source images')
class TriggerArt(unittest.TestCase):
    def test_half_squeeze_and_full_squeeze_control(self):
        images = cs.parse_blob(cs.BLOB.read_bytes())['images']
        cases = 0
        for (spec, size, height, _, rects), image in zip(cs.committed(), images, strict=True):
            if spec['skin'] != 'gamecube_tron_builtin':
                continue
            # Passing the original PNG source cache explicitly bypasses the vector fitter.
            reference = cs.Scene(spec, size, height, source={})
            for active in (c for c in spec['controls'] if c.get('analog')):
                box = cs.bounds(cs.rect(active, reference.k), cs.rect(active, reference.k, 1.05))
                for count, shown in ((16384, 'mid'), (32767, 'pressed')):
                    cases += 1
                    with self.subTest(size=size, height=height, trigger=active['control'], count=count):
                        travel = count / 32767
                        alpha = int(70 + 185 * travel) / 255
                        want, got = cs.blank(box), cs.blank(box)
                        for control in spec['controls']:
                            if control == active:
                                cs.over(want, reference.layer(active, 1 + 0.05 * travel), alpha)
                            else:
                                cs.over(want, reference.layer(control), 70 / 255 if control['kind'] == 'button' else 1)
                        for control, name, role, at in reference.entries:
                            if role in ('released', 'mid', 'pressed'):
                                if role != (shown if control == active else 'released'):
                                    continue
                            x, y, w, h = rects[name]
                            layer = cs.from_image(image.crop((x, y, x + w, y + h)), at)
                            cs.over(got, layer, alpha if control == active else 70 / 255 if role == 'released' else 1)
                        self.assertLessEqual(cs.difference(got, want), 8.0)
        self.assertEqual(cases, 16)
