"""The textured skins: drawn at their textures' own size, on whole pixels, and the generated files current.

    python3 -m unittest tools.tests.test_crisp_skin

That the art and its sizes are v0.4.0's is `test_faithful_skin`.
"""
import re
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
PANES = 4 * (26 + 29)


def blob_panes():
    """(name, centre, size) of every pane in the committed blob, in layout units."""
    out = []
    for pic in crisp_skin.parse_blob(crisp_skin.BLOB.read_bytes())['pics']:
        out.append((pic[0x0c:0x24].split(b'\0')[0].decode(), struct.unpack_from('<2f', pic, 0x2c),
                    struct.unpack_from('<2f', pic, 0x4c)))
    return out


class CrispSkin(unittest.TestCase):
    def test_five_to_eight_player_pads_have_their_own_native_pixels_at_scale_one(self):
        rows, _ = skin_scale_check.check(ROOT, crisp_skin.BLOB.read_bytes())
        # Both pads are drawn from vectors: a pane carries a clear margin of one pixel a side.
        margin = 2 * crisp_skin.VECTOR_MARGIN
        for skin, sizes in (('switch_pro_alt_builtin', {1080: [270 + margin, 296 + margin],
                                                        720: [180 + margin, 198 + margin]}),
                            ('gamecube_tron_builtin', {1080: [274 + margin, 302 + margin],
                                                       720: [184 + margin, 202 + margin]})):
            for height, expected in sizes.items():
                backgrounds = [r for r in rows if r[0].endswith('_background') and r[1].startswith(skin) and r[2] == height]
                drawn = []
                for _, _, _, size, scale, texels_per_pixel in backgrounds:
                    self.assertEqual(scale, 1)
                    self.assertAlmostEqual(texels_per_pixel[0], 1, places=4)
                    drawn.append(size[0] * scale * height / 1080)
                self.assertEqual(sorted(drawn), expected, f'{skin}: compact and normal backgrounds at {height}p')

    def test_crisp_root_update_does_not_format_heap_strings_from_the_game_hook(self):
        source = (ROOT / 'src' / 'visual.rs').read_text()
        self.assertNotIn('format!(', source)

    def test_every_texture_is_drawn_at_its_own_size(self):
        rows, exact = skin_scale_check.check(ROOT, crisp_skin.BLOB.read_bytes())
        self.assertEqual(len(rows), PANES)
        self.assertTrue(exact, [row for row in rows if any(abs(r - 1) > 1e-4 for r in row[5])])
        self.assertEqual({row[2] for row in rows}, {1080, 720})

    def test_blob_matches_the_committed_atlases(self):
        blob = crisp_skin.parse_blob(crisp_skin.BLOB.read_bytes())
        expected = crisp_skin.sets()
        self.assertEqual(len(blob['images']), len(expected))
        self.assertEqual(blob['names'], ['tex_sgpo_p10', 'tex_sgpo_p72', 'tex_sgpo_g10', 'tex_sgpo_g72',
                                         'tex_sgpo_c10', 'tex_sgpo_c72', 'tex_sgpo_s10', 'tex_sgpo_s72'])
        for image, name, header, (spec, set_name, height) in zip(blob['images'], blob['names'], blob['brtis'], expected):
            self.assertEqual(name, spec['sets'][set_name]['texture'][str(height)])
            atlas = Image.open(SKINS / f'{crisp_skin.file_stem(spec, set_name, height)}.png').convert('RGBA')
            self.assertEqual(image.size, atlas.size, name)
            self.assertEqual(image.tobytes(), atlas.tobytes(), name)
            self.assertEqual(struct.unpack_from('<I', header, 0x1C)[0], crisp_skin.FORMAT_RGBA8_SRGB)
            self.assertEqual(struct.unpack_from('<H', header, 0x16)[0], 1, 'one mip level')

    def test_pane_edges_are_whole_output_pixels(self):
        panes = blob_panes()
        self.assertEqual(len(panes), PANES)
        for name, (x, y), (w, h) in panes:
            unit = 1 if name[5:8].endswith('10') else 1.5
            self.assertIn(name[5:8], ('p10', 'p72', 'g10', 'g72', 'c10', 'c72', 's10', 's72'), name)
            for edge in (x - w / 2, x + w / 2, y - h / 2, y + h / 2):
                self.assertEqual(edge / unit, round(edge / unit), name)

    def test_no_set_has_more_panes_than_the_hud_cache_holds(self):
        limit = int(re.search(r'MAX_RESOLVED_SKIN_ELEMENTS: usize = (\d+);', (ROOT / 'src' / 'visual.rs').read_text())[1])
        for spec, set_name, height in crisp_skin.sets():
            entries = crisp_skin.geometry(spec, set_name, height)
            self.assertLessEqual(len(entries), limit, crisp_skin.file_stem(spec, set_name, height))
            for _, name, _, _ in entries:
                self.assertLessEqual(len(spec['sets'][set_name]['prefix'][str(height)] + name), 23, name)

    def test_a_split_button_has_a_released_and_a_pressed_pane_an_analog_one_a_middle_too(self):
        for spec, set_name, height in crisp_skin.sets():
            roles = {}
            for control, _, role, _ in crisp_skin.geometry(spec, set_name, height):
                roles.setdefault(control['pane'], []).append(role)
            for control in spec['controls']:
                want = {'static': ['static'], 'stick': ['stick'],
                        'button': ['released', 'mid', 'pressed'] if control.get('analog') else
                        ['released', 'pressed'] if control.get('split') else ['pressed']}[control['kind']]
                self.assertEqual(roles[control['pane']], want, control['pane'])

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
