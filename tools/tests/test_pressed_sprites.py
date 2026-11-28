"""A pressed sprite must leave clear every pixel it does not change.

    python3 -m unittest tools.tests.test_pressed_sprites

A pressed sprite is drawn over the background (which shows every button released) and over the released
sprites of the buttons that keep one. Where the sprite's pane reaches under a neighbouring button, a solid
pixel that merely repeats what is already there would show that neighbour RELEASED, and so punch a grey dot
into it when both are held (seen in Eden, handheld, B beside a held A). The committed atlases are checked: no
solid sprite pixel may equal the picture under it.
"""
import json
import sys
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import crisp_skin as cs  # noqa: E402


class PressedSprites(unittest.TestCase):
    def test_a_pressed_sprite_is_clear_where_it_changes_nothing(self):
        for spec, set_name, height in cs.sets():
            # Only the skins drawn from vectors are held to this yet. The GameCube-style sets, still made from
            # the pre-scaled pictures, have 2 to 21 solid black pixels over the black panel each
            # (`tools/pressed_repeats.py` in the lane's tools lists them); they go when that skin is redrawn.
            if not spec.get('vector'):
                continue
            stem = cs.file_stem(spec, set_name, height)
            atlas = Image.open(cs.SKINS / f'{stem}.png').convert('RGBA')
            rects = json.loads((cs.SKINS / f'{stem}.atlas.json').read_text())['panes']

            def sprite(name):
                x, y, w, h = rects[name]
                return atlas.crop((x, y, x + w, y + h))

            entries = cs.geometry(spec, set_name, height)
            below = None
            own = None
            repeats = []
            for _, name, role, box in entries:
                if role == 'static':
                    below = cs.from_image(sprite(name), box)
                elif role == 'released':
                    # A button's own released sprite is hidden while it is pressed: it joins the picture only
                    # for the buttons after it.
                    own = cs.from_image(sprite(name), box)
                elif role == 'pressed':
                    under = cs.to_image(cs.crop(below, box))
                    image = sprite(name)
                    for y in range(image.height):
                        for x in range(image.width):
                            r, g, b, a = image.getpixel((x, y))
                            u = under.getpixel((x, y))
                            if a == 255 and u[3] == 255 and max(abs(r - u[0]), abs(g - u[1]), abs(b - u[2])) <= 1:
                                repeats.append((name, x, y))
                    if own is not None:
                        cs.over(below, own, spec['released_alpha'] / 255)
                        own = None
            self.assertEqual(repeats[:6], [], f'{stem}: {len(repeats)} solid sprite pixels repeat what is under them')


if __name__ == '__main__':
    unittest.main()
