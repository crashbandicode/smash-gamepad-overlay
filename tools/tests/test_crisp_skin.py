"""The textured skins: drawn at their textures' own size, on the pixel grid, readable, and generated files current.

    python3 -m unittest tools.tests.test_crisp_skin
"""
import json
import struct
import sys
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))

import crisp_skin  # noqa: E402
import skin_scale_check  # noqa: E402

SKINS = ROOT / 'assets' / 'skins'
# What v0.4.0 drew, in layout units: 1280 x 965 at 0.55 x 0.42 and 883 x 307 at 0.55 x 0.62.
OLD_DRAW_SIZE = {'switch_pro': (295.68, 222.92), 'gamecube': (301.10, 104.69)}


def luminance(pixel):
    def linear(value):
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    return 0.2126 * linear(pixel[0]) + 0.7152 * linear(pixel[1]) + 0.0722 * linear(pixel[2])


def contrast(a, b):
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


def sprite(name, height, pane):
    """A pane's pixels from the committed atlas, and its control."""
    spec = crisp_skin.load_skin(name)
    atlas = Image.open(SKINS / f'{name}-{height}.png').convert('RGBA')
    rects = json.loads((SKINS / f'{name}-{height}.atlas.json').read_text())['panes']
    x, y, w, h = rects[pane]
    return atlas.crop((x, y, x + w, y + h)), next(c for c in spec['controls'] if c['pane'] == pane)


def under(name, height, pane):
    """The part of the released pad a pane covers."""
    background, _ = sprite(name, height, 'background')
    _, control = sprite(name, height, pane)
    x, y, w, h = (crisp_skin.scaled(v, height) for v in control['box'])
    return background.crop((x, y, x + w, y + h))


class CrispSkin(unittest.TestCase):
    def test_five_to_eight_player_switch_pad_has_its_own_native_pixels_at_scale_one(self):
        rows, _ = skin_scale_check.check(ROOT, crisp_skin.BLOB.read_bytes())
        for height, expected in ((1080, [269, 294]), (720, [179, 196])):
            backgrounds = [r for r in rows if r[0].endswith('_background')
                           and r[1].startswith('switch_pro_alt_builtin') and r[2] == height]
            drawn = []
            for _, _, _, size, scale, texels_per_pixel in backgrounds:
                self.assertEqual(scale, 1)
                self.assertAlmostEqual(texels_per_pixel[0], 1, places=5)
                drawn.append(size[0] * scale * height / 1080)
            self.assertEqual(sorted(drawn), expected, f'compact and normal backgrounds at {height}p')

    def test_crisp_root_update_does_not_format_heap_strings_from_the_game_hook(self):
        source = (ROOT / 'src' / 'visual.rs').read_text()
        self.assertNotIn('format!(', source)

    def test_every_texture_is_drawn_at_its_own_size(self):
        rows, exact = skin_scale_check.check(ROOT, crisp_skin.BLOB.read_bytes())
        self.assertEqual(len(rows), 2 * (21 + 15 + 21))
        self.assertTrue(exact, [row for row in rows if any(abs(r - 1) > 1e-6 for r in row[5])])
        self.assertEqual({row[2] for row in rows}, {1080, 720})

    def test_boxes_are_on_the_three_unit_grid(self):
        for name in crisp_skin.SKIN_FILES:
            spec = crisp_skin.load_skin(name)
            width, height = spec['canvas']
            self.assertEqual((width % 6, height % 6), (0, 0), name)
            for control in spec['controls']:
                self.assertTrue(all(v % 3 == 0 for v in control['box']), (name, control['pane']))
                for output in (1080, 720):
                    for value in control['box']:
                        self.assertEqual(value * output % 1080, 0, (name, control['pane'], output))

    def test_canvas_matches_the_old_draw_size(self):
        for name, old in OLD_DRAW_SIZE.items():
            canvas = crisp_skin.load_skin(name)['canvas']
            for new, was in zip(canvas, old):
                self.assertLessEqual(abs(new - was), 4, (name, canvas, old))

    def test_blob_matches_the_committed_atlases(self):
        blob = crisp_skin.parse_blob(crisp_skin.BLOB.read_bytes())
        expected = [(spec, height) for spec, height in crisp_skin.sets()]
        self.assertEqual(len(blob['images']), len(expected))
        for image, name, header, (spec, height) in zip(blob['images'], blob['names'], blob['brtis'], expected):
            self.assertEqual(name, spec['texture'][str(height)])
            atlas = Image.open(SKINS / f"{spec['file']}-{height}.png").convert('RGBA')
            self.assertEqual(image.size, atlas.size, name)
            self.assertEqual(image.tobytes(), atlas.tobytes(), name)
            self.assertEqual(struct.unpack_from('<I', header, 0x1C)[0], crisp_skin.FORMAT_RGBA8_SRGB)
            self.assertEqual(struct.unpack_from('<H', header, 0x16)[0], 1, 'one mip level')

    def test_compact_pane_edges_are_whole_output_pixels(self):
        blob = crisp_skin.parse_blob(crisp_skin.BLOB.read_bytes())
        count = 0
        for pic in blob['pics']:
            name = pic[0x0c:0x24].split(b'\0')[0]
            if not name.startswith((b'sgpo_c10_', b'sgpo_c72_')):
                continue
            unit = 1 if name.startswith(b'sgpo_c10_') else 1.5
            x, y = struct.unpack_from('<2f', pic, 0x2c)
            w, h = struct.unpack_from('<2f', pic, 0x4c)
            for edge in (x - w / 2, x + w / 2, y - h / 2, y + h / 2):
                self.assertEqual(edge / unit, round(edge / unit), name)
            count += 1
        self.assertEqual(count, 42)

    def test_generated_files_are_current(self):
        self.assertEqual(crisp_skin.check(), [])

    def test_swizzle_round_trips(self):
        for size in ((1, 1), (17, 9), (64, 64), (200, 124), (296, 366)):
            image = Image.new('RGBA', size)
            image.putdata([((x * 7 + y) % 256, (y * 5) % 256, (x + y * 3) % 256, (x * y) % 256)
                           for y in range(size[1]) for x in range(size[0])])
            data, log2 = crisp_skin.swizzle_rgba8(image)
            pitch = (size[0] * 4 + 63) // 64 * 64
            rows = size[1] + -size[1] % (8 << log2)
            self.assertEqual(len(data), pitch * rows, size)
            self.assertEqual(crisp_skin.deswizzle_rgba8(data, size[0], size[1], log2).tobytes(), image.tobytes())
        # The two sizes the installer's own BC7 textures have (blocks, 16 bytes each): 64x64 and 1280x968 pixels.
        self.assertEqual(crisp_skin.block_height_log2(16), 1)
        self.assertEqual(crisp_skin.block_height_log2(242), 4)

    def test_every_control_has_a_released_and_a_pressed_look(self):
        for name in crisp_skin.SKIN_FILES:
            spec = crisp_skin.load_skin(name)
            for height in (1080, 720):
                for control in spec['controls'][1:]:
                    lit = sprite(name, height, control['pane'])[0].tobytes()
                    below = under(name, height, control['pane']).tobytes()
                    pixels = [(lit[i:i + 4], below[i:i + 3]) for i in range(0, len(lit), 4)]
                    shown = [(a, b) for a, b in pixels if a[3] >= 250]
                    self.assertGreaterEqual(len(shown), 12, (name, height, control['pane']))
                    difference = sum(abs(a[c] - b[c]) for a, b in shown for c in range(3)) / (3 * len(shown))
                    self.assertGreaterEqual(difference, 24, (name, height, control['pane'], difference))

    def test_glyph_contrast(self):
        for height in (1080, 720):
            for pane in ('face_a', 'face_b', 'face_x', 'face_y'):
                for label, image in (('released', under('switch_pro', height, pane)),
                                     ('pressed', sprite('switch_pro', height, pane)[0])):
                    width, rows = image.size
                    # The disc's inner part: the fill and the glyph, away from the rim.
                    values = sorted(luminance(image.getpixel((x, y)))
                                    for y in range(rows) for x in range(width)
                                    if (x + 0.5 - width / 2) ** 2 + (y + 0.5 - rows / 2) ** 2 <= (width * 0.33) ** 2)
                    fill = values[len(values) // 8] if label == 'released' else values[-len(values) // 8]
                    glyph = values[-1] if label == 'released' else values[0]
                    self.assertGreaterEqual(contrast(fill, glyph), 4.5, (height, pane, label))
                    # A glyph, not a speck: a tenth of the inner disc is nearer the glyph than the fill.
                    near = sum(1 for v in values if abs(v - glyph) < abs(v - fill))
                    self.assertGreaterEqual(near, len(values) // 10, (height, pane, label))

    def test_provenance_lists_every_asset(self):
        text = (SKINS / 'PROVENANCE.md').read_text()
        for path in sorted(SKINS.iterdir()):
            if path.name != 'PROVENANCE.md':
                self.assertIn(f'`{path.name}`', text)

    def test_hook_modules_add_no_lock_or_allocation(self):
        source = (ROOT / 'src' / 'output.rs').read_text()
        for word in ('Mutex', 'RwLock', 'Vec', 'Box', 'String', 'format!'):
            self.assertNotIn(word, source)


if __name__ == '__main__':
    unittest.main()
