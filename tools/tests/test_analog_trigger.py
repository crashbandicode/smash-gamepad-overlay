"""A half-pressed analog trigger is drawn at about the size v0.4.0 drew it.

    python3 -m unittest tools.tests.test_analog_trigger

v0.4.0 drew a GameCube trigger at travel t (0 to 1) as its image at opacity 70 + 185 t of 255 and at 1 + 0.05 t
of its size. A sprite is one size, so the element tables give each analog trigger three sprites: the released
one (`_u`, size 1), a middle one (`_m`, size 1.025) and the pressed one (size 1.05), each shown over its own
part of the travel. This reads the generated `src/skin_crisp.rs` and checks, for every travel at which the
trigger counts as pressed, that exactly one of its sprites is shown and that its size is within a quarter of
the whole growth of v0.4.0's size at that travel.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / 'src' / 'skin_crisp.rs'
SPEC = json.loads((ROOT / 'assets' / 'skins' / 'gamecube.json').read_text())
PRESSED_FROM = 3201 / 32767       # `VISUAL_TRIGGER_ACTIVE_THRESHOLD` in src/config.rs: pressed above 3200 counts
ROW = re.compile(r'^\s+(crisp_\w+)\(ControlId::(Gc[LR]Trigger), b"(\w+?)\\0", (.*)\),$')


def trigger_sprites():
    """{(table, control): [(size factor, shown from, shown below)]} for a pressed trigger."""
    grow = SPEC['pressed_scale'] - 1
    out, table = {}, None
    for line in TABLE.read_text().splitlines():
        head = re.match(r'pub\(crate\) const (\w+):', line)
        if head:
            table = head.group(1)
        row = ROW.match(line)
        if not row:
            continue
        builder, control, pane, rest = row.groups()
        numbers = [float(v) for v in re.findall(r'-?\d+(?:\.\d+)?', rest)]
        factor = 1.0 if pane.endswith('_u') else 1 + grow / 2 if pane.endswith('_m') else 1 + grow
        if builder == 'crisp_released':
            continue                                    # hidden while pressed
        if builder == 'crisp_pressed':
            window = (0.0, 2.0)
        elif builder == 'crisp_travel_released':
            window = (0.0, numbers[-1])
        elif builder == 'crisp_travel':
            window = (numbers[-2], numbers[-1])
        else:
            raise AssertionError(f'{table}: unexpected builder {builder} for {control}')
        out.setdefault((table, control), []).append((factor, *window))
    return out


class AnalogTrigger(unittest.TestCase):
    def test_every_gamecube_table_has_both_triggers(self):
        found = trigger_sprites()
        tables = sorted({table for table, _ in found})
        self.assertEqual(len(tables), 4, tables)
        for table in tables:
            for control in ('GcLTrigger', 'GcRTrigger'):
                self.assertIn((table, control), found)

    def test_a_pressed_trigger_shows_one_sprite_of_about_the_size_v0_4_0_drew(self):
        grow = SPEC['pressed_scale'] - 1
        for (table, control), sprites in trigger_sprites().items():
            worst = (0.0, None)
            for count in range(3201, 32768, 37):
                travel = count / 32767
                shown = [factor for factor, low, high in sprites if low <= travel < high]
                self.assertEqual(len(shown), 1, f'{table} {control}: {len(shown)} sprites shown at travel {travel:.3f}')
                off = abs(shown[0] - (1 + grow * travel))
                if off > worst[0]:
                    worst = (off, travel)
            self.assertLessEqual(worst[0], grow / 4 + 1e-9,
                                 f'{table} {control}: at travel {worst[1]:.3f} the sprite is {worst[0]:.4f} of its '
                                 f'size off v0.4.0\'s, more than a quarter of the growth ({grow / 4:.4f})')
        self.assertGreater(PRESSED_FROM, 0)


if __name__ == '__main__':
    unittest.main()
