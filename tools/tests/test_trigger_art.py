"""How far the shipped skins are from the original art, held to recorded figures.

    python3 -m unittest tools.tests.test_trigger_art
    python3 tools/tests/test_trigger_art.py record      (writes the figures; only after an accepted change)

The textured skins are redrawn from traced vectors on the pixel grid, so they differ from the original
pictures by design (docs/TECHNICAL.md, "Textured skins"). These tests read the ORIGINAL pictures, not a second
vector render, measure that departure for every view, and fail when a view is further from the art than the
figure recorded for it in `fixtures/art_departure.json`. They do not fail on the accepted departure itself.

Views, per set:
  pad, unfitted   the traced vectors drawn without grid fitting: what the trace alone loses
  pad, fitted     the pad with nothing pressed, composed from the embedded blob as the plugin draws it:
                  what ships
  triggers        each GameCube trigger at half and at full squeeze, composed from the embedded blob at the
                  runtime opacity over the rest of the pad
Each is compared with the original pictures resampled into the rectangles v0.4.0 drew them in, over black and
over white. A figure is the largest difference in 8-bit steps and, for the pad, the number of pixels more than
8 steps off.

The originals are not in the repository; without `SGPO_ORIGINAL_SKINS` the tests are skipped.
"""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import crisp_skin as cs  # noqa: E402

BASELINE = Path(__file__).resolve().parent / 'fixtures' / 'art_departure.json'
OVER = 8          # steps of 255 beyond which a pad pixel counts as off


def pixel_differences(got, want):
    """Per pixel, the largest difference between two layers of one box in 8-bit sRGB steps, over black and white."""
    out = []
    for index in range(len(want.channels[3])):
        worst = 0.0
        for backdrop in (0.0, 1.0):
            for c in range(3):
                a = got.channels[c][index] + (1 - got.channels[3][index]) * backdrop
                b = want.channels[c][index] + (1 - want.channels[3][index]) * backdrop
                worst = max(worst, abs(cs.to_srgb(min(1.0, a)) - cs.to_srgb(min(1.0, b))) * 255)
        out.append(worst)
    return out


def figure(got, want):
    differences = pixel_differences(got, want)
    return {'worst': round(max(differences), 2), 'over': sum(1 for d in differences if d > OVER), 'pixels': len(differences)}


def sets_with_blob_images():
    images = cs.parse_blob(cs.BLOB.read_bytes())['images']
    return zip(cs.committed(), images, strict=True)


def pad_departures():
    """{set: {'unfitted': figure, 'fitted': figure}} for the pad with nothing pressed."""
    import vec_raster
    out = {}
    for (spec, size, height, _, rects), image in sets_with_blob_images():
        # Passing a source cache explicitly bypasses the vector fitter: empty, the original PNGs are read.
        reference = cs.Scene(spec, size, height, source={})
        unfitted = cs.Scene(spec, size, height, {n: vec_raster.VectorPicture(p) for n, p in spec['vector'].items()})
        name, box = next((name, box) for _, name, role, box in reference.entries if role == 'static')
        want = reference.look(box)
        # What ships, as the plugin draws it with nothing pressed: the pad's pane, then the released pane of
        # every button that has one of its own, at the released opacity. Stick caps are in neither picture.
        shipped = cs.blank(box)
        for _, pane, role, at in reference.entries:
            if role in ('static', 'released'):
                x, y, w, h = rects[pane]
                layer = cs.from_image(image.crop((x, y, x + w, y + h)), at)
                cs.over(shipped, layer, 1 if role == 'static' else spec['released_alpha'] / 255)
        out[cs.file_stem(spec, size, height)] = {'unfitted': figure(unfitted.look(box), want),
                                                 'fitted': figure(shipped, want)}
    return out


def trigger_departures():
    """{'<set> <trigger> <raw count>': largest difference} for each GameCube trigger at half and full squeeze."""
    out = {}
    for (spec, size, height, _, rects), image in sets_with_blob_images():
        if spec['skin'] != 'gamecube_tron_builtin':
            continue
        reference = cs.Scene(spec, size, height, source={})
        for active in (c for c in spec['controls'] if c.get('analog')):
            box = cs.bounds(cs.rect(active, reference.k), cs.rect(active, reference.k, 1.05))
            for count, shown in ((16384, 'mid'), (32767, 'pressed')):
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
                out[f"{cs.file_stem(spec, size, height)} {active['control']} {count}"] = cs.difference(got, want)
    return out


@unittest.skipUnless(os.environ.get('SGPO_ORIGINAL_SKINS'), 'requires the original source images')
class ArtDeparture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recorded = json.loads(BASELINE.read_text())

    def test_no_pad_view_is_further_from_the_original_art_than_recorded(self):
        measured = pad_departures()
        self.assertEqual(sorted(measured), sorted(self.recorded['pads']))
        for stem, views in measured.items():
            for view, got in views.items():
                with self.subTest(set=stem, view=view):
                    was = self.recorded['pads'][stem][view]
                    self.assertEqual(got['pixels'], was['pixels'])
                    self.assertLessEqual(got['over'], was['over'], f'more pixels over {OVER}/255 than recorded')
                    self.assertLessEqual(got['worst'], was['worst'], 'a worse pixel than recorded')

    def test_half_squeeze_and_full_squeeze_control(self):
        measured = trigger_departures()
        self.assertEqual(len(measured), 16)
        self.assertEqual(sorted(measured), sorted(self.recorded['triggers']))
        for case, got in measured.items():
            with self.subTest(case=case):
                self.assertLessEqual(got, self.recorded['triggers'][case], 'further from the original art than recorded')


if __name__ == '__main__':
    if sys.argv[1:] == ['record']:
        BASELINE.write_text(json.dumps({
            'note': 'Departure of the vector skins from the original art, per view; see tools/tests/test_trigger_art.py '
                    'and docs/TECHNICAL.md. Recorded for the accepted vector design of v0.5.0.',
            'over': OVER,
            'pads': pad_departures(),
            'triggers': trigger_departures(),
        }, indent=1) + '\n')
        print(f'recorded {BASELINE}')
    else:
        unittest.main()
