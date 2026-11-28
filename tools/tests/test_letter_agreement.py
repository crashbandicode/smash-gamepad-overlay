"""A released button's letter is one letter, not two.

    python3 -m unittest tools.tests.test_letter_agreement

Each of A, B, X and Y is drawn twice in the Switch-style skin: light in the pad's picture, and dark in the
button's sprite, which lies over it at part strength while the button is released. Fitted to the same pixels,
the two give a letter lighter than its disc. Fitted to different pixels, the sprite's letter darkens bare disc
beside the pad's letter. So, in the committed atlases, no pixel in the middle of a released face button may be
darker than the disc itself.
"""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import crisp_skin as cs  # noqa: E402

FACES = ('face_a', 'face_b', 'face_x', 'face_y')
REACH = 0.2                    # half the side of the square looked at, as a share of the button: inside the disc
DARKER = 3                     # of 255


class LetterAgreement(unittest.TestCase):
    def test_no_released_face_button_has_a_pixel_darker_than_its_disc(self):
        dark, looked = [], 0
        for spec, set_name, height in cs.sets():
            if spec['skin'] != 'switch_pro_alt_builtin':
                continue
            stem = cs.file_stem(spec, set_name, height)
            atlas = Image.open(cs.SKINS / f'{stem}.png').convert('RGBA')
            rects = json.loads((cs.SKINS / f'{stem}.atlas.json').read_text())['panes']
            boxes = {name: box for _, name, _, box in cs.geometry(spec, set_name, height)}
            pad = boxes['background']
            for face in FACES:
                box = boxes[face]
                cx = (box[0] + box[2]) // 2 - pad[0] + rects['background'][0]
                cy = (box[1] + box[3]) // 2 - pad[1] + rects['background'][1]
                reach = max(3, round(REACH * (box[2] - box[0])))
                values = [atlas.getpixel((x, y))[0] for y in range(cy - reach, cy + reach + 1)
                          for x in range(cx - reach, cx + reach + 1)]
                disc = Counter(values).most_common(1)[0][0]
                looked += 1
                if min(values) < disc - DARKER:
                    dark.append(f'{stem} {face}: disc {disc}, darkest {min(values)}')
        self.assertEqual(looked, 4 * len(FACES))
        self.assertEqual(dark, [])


if __name__ == '__main__':
    unittest.main()
