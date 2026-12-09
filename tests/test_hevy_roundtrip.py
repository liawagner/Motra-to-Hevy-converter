"""Tests for the Hevy -> Strong -> Hevy round trip: hevy_format, hevy_converter, import_name, compare_roundtrip.

The fixture is a small synthetic Hevy export, written the way the phone app writes it.

Run:  uv run --no-project --with openpyxl python -m unittest discover tests
"""

import csv
import sys
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

import compare_roundtrip  # noqa: E402
import hevy_converter  # noqa: E402
import hevy_format  # noqa: E402
from compare_hevy import load_strong  # noqa: E402
from exerciseList import hevy_library, import_name  # noqa: E402
from strong_format import STRONG_HEADER, unsupported_rows, write_strong_csv  # noqa: E402

HEADER = ('title,start_time,end_time,description,exercise_title,superset_id,exercise_notes,set_index,'
          'set_type,weight_kg,reps,distance_km,duration_seconds,rpe')


def q(v: str) -> str:
    return '"' + v.replace('"', '""') + '"'


def line(*, title='Push Day', start='7 Dec 2026, 16:00', end='7 Dec 2026, 17:15',
         desc='Felt good\\nsecond line', ex, sup='', notes='', idx, typ='normal',
         kg='', reps='', km='', sec='', rpe=''):
    return ','.join([q(title), q(start), q(end), q(desc), q(ex), sup, q(notes), str(idx), q(typ),
                     str(kg), str(reps), str(km), str(sec), str(rpe)])


ROWS = [
    dict(ex='Bench Press (Barbell)', notes='Grip wide\\nsecond line', idx=0, typ='warmup', kg=40, reps=10),
    dict(ex='Bench Press (Barbell)', notes='Grip wide\\nsecond line', idx=1, kg=60, reps=8, rpe=8),
    dict(ex='Hack Squat', sup='1', idx=0, kg=100, reps=5),
    dict(ex='Hack Squat', sup='1', idx=1, typ='failure', kg=100, reps=3),
    dict(ex='Hack Squat', idx=0, kg=90, reps=5),                       # numbering restarts: second block
    dict(ex='Spinning', idx=0, km=10, sec=1200),
    dict(ex='Farmers Walk', notes='at the gym', idx=0, kg=20, km=0.05),   # weight + distance: Hevy drops it
    dict(ex='Wrist Roller', idx=0, reps=10),
    dict(ex='My Own Move', idx=0, reps=12),
    dict(title='Pull Day', start='8 Dec 2026, 08:00', end='8 Dec 2026, 08:45', desc='', ex='Pull Up',
         idx=0, reps=8),
]
FIXTURE = [line(**r) for r in ROWS]


def write_fixture(tmp: str, lines=FIXTURE, header=HEADER) -> Path:
    path = Path(tmp) / 'hevy.csv'
    path.write_text(header + '\n' + '\n'.join(lines) + '\n', encoding='utf-8')
    return path


class TestReadExport(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.export = hevy_format.read_export(write_fixture(self.tmp))

    def test_workouts_blocks_sets(self):
        w = self.export.workouts[0]
        self.assertEqual([len(x.sets) for x in w.blocks], [2, 2, 1, 1, 1, 1, 1])
        self.assertEqual(len(self.export.workouts), 2)
        self.assertEqual(w.duration_s, 75 * 60)

    def test_repeated_exercise_is_a_new_block(self):
        names = [b.exercise for b in self.export.workouts[0].blocks]
        self.assertEqual(names[1:3], ['Hack Squat', 'Hack Squat'])

    def test_line_breaks_restored(self):
        w = self.export.workouts[0]
        self.assertEqual(w.description, 'Felt good\nsecond line')
        self.assertEqual(w.blocks[0].notes, 'Grip wide\nsecond line')

    def test_set_values(self):
        s = self.export.workouts[0].blocks[0].sets
        self.assertEqual([x.set_type for x in s], ['warmup', 'normal'])
        self.assertEqual((s[1].weight_kg, s[1].reps, s[1].rpe, s[0].rpe), (60.0, 8.0, 8.0, None))

    def test_pounds_and_miles_are_converted(self):
        header = HEADER.replace('weight_kg', 'weight_lbs').replace('distance_km', 'distance_miles')
        path = write_fixture(self.tmp, [line(ex='Bench Press (Barbell)', idx=0, kg=135, reps=5, km=1)], header)
        export = hevy_format.read_export(path)
        s = export.workouts[0].blocks[0].sets[0]
        self.assertEqual((export.weight_unit, export.distance_unit), ('lbs', 'miles'))
        self.assertEqual((s.weight_kg, s.distance_km), (61.23, 1.609))

    def test_website_date_format(self):
        self.assertEqual(hevy_format.parse_date('Dec 7, 2026, 4:00 PM'), hevy_format.parse_date('7 Dec 2026, 16:00'))

    def test_not_a_hevy_export(self):
        path = Path(self.tmp) / 'x.csv'
        path.write_text('a,b\n1,2\n')
        with self.assertRaises(ValueError):
            hevy_format.read_export(path)


class TestImportName(unittest.TestCase):

    def test_alias_fixes_hack_squat(self):
        self.assertEqual(import_name('Hack Squat'), ('Hack Squat (Barbell)', 'alias'))
        self.assertEqual(import_name('Spinning'), ('Cycling (Indoor)', 'alias'))

    def test_unchanged_names(self):
        self.assertEqual(import_name('Bench Press (Barbell)'), ('Bench Press (Barbell)', ''))
        self.assertEqual(import_name('My Own Move'), ('My Own Move', ''))

    def test_misread_names_become_custom(self):
        self.assertEqual(import_name('Wrist Roller'), ('Wrist Roller (Custom)', 'custom-clash'))
        self.assertEqual(import_name('Chest Fly'), ('Chest Fly (Custom)', 'custom-clash'))  # a custom one

    def test_name_merged_by_hevy_becomes_custom(self):
        # probe 2026-12-09: Hevy imports "Seated Overhead Press (Dumbbell)" as "Shoulder Press (Dumbbell)"
        self.assertEqual(import_name('Seated Overhead Press (Dumbbell)'),
                         ('Seated Overhead Press (Dumbbell) (Custom)', 'custom-clash'))
        self.assertEqual(import_name('Shoulder Press (Dumbbell)')[1], 'alias')

    def test_every_alias_is_a_library_name(self):
        from exerciseList import hevy_import_aliases
        self.assertEqual(set(hevy_import_aliases) - set(hevy_library), set())


class TestConvert(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.export = hevy_format.read_export(write_fixture(self.tmp))
        self.rows, self.report = hevy_converter.convert(self.export, ZoneInfo('Asia/Manila'))

    def col(self, name):
        return [r[STRONG_HEADER.index(name)] for r in self.rows]

    def test_dates_are_utc_and_duration(self):
        self.assertEqual(self.rows[0][0], '2026-12-07 08:00:00')
        self.assertEqual(self.rows[0][2], '1h 15m')
        self.assertEqual(self.col('Date')[-1], '2026-12-08 00:00:00')

    def test_names(self):
        names = self.col('Exercise Name')
        self.assertIn('Hack Squat (Barbell)', names)
        self.assertIn('Cycling (Indoor)', names)
        self.assertIn('Wrist Roller (Custom)', names)
        self.assertNotIn('Hack Squat', names)

    def test_notes_on_first_set_only_with_real_line_breaks(self):
        notes = self.col('Notes')
        self.assertEqual(notes[0], 'Grip wide\nsecond line')
        self.assertEqual(notes[1], '')
        self.assertEqual(self.col('Workout Notes')[0], 'Felt good\nsecond line')

    def test_carry_is_reshaped_and_nothing_hevy_drops_remains(self):
        carry = next(r for r in self.rows if r[3] == 'Farmers Walk')
        self.assertEqual(carry[5:9], [20.0, 1.0, 0.0, 0.0])
        self.assertEqual(carry[9], 'at the gym\nHevy distance per set: 50 m')
        self.assertEqual(unsupported_rows(self.rows), 0)
        self.assertEqual(self.report.reshaped_sets, 1)

    def test_report_counts_losses(self):
        r = self.report
        self.assertEqual(r.set_types, {'warmup': 1, 'failure': 1})
        self.assertEqual(r.superset_blocks, 1)
        self.assertEqual(r.merged_blocks, 1)        # the two Hack Squat blocks
        self.assertEqual(r.rpe_sets, 1)
        self.assertEqual(r.custom_exercises, {'Wrist Roller (Custom)', 'My Own Move'})
        self.assertTrue(any('LOST' in x for x in r.lines()))

    def test_set_type_codes_are_the_default(self):
        self.assertEqual([r[4] for r in self.rows[:2]], ['W', 1])
        self.assertEqual([r[4] for r in self.rows if r[3] == 'Hack Squat (Barbell)'], [1, 'F', 2])
        self.assertIn('kept by Hevy', ' '.join(self.report.lines()))

    def test_without_set_type_codes_every_set_is_numbered(self):
        rows, report = hevy_converter.convert(self.export, None, set_type_codes=False)
        self.assertEqual([r[4] for r in rows[:2]], [1, 2])
        self.assertEqual([r[4] for r in rows if r[3] == 'Hack Squat (Barbell)'], [1, 2, 3])
        self.assertIn('LOST (--no-set-type-codes)', ' '.join(report.lines()))

    def test_rpe(self):
        self.assertEqual(self.col('RPE')[1], '8')
        rows, _ = hevy_converter.convert(self.export, None, keep_rpe=False)
        self.assertEqual({r[11] for r in rows}, {''})

    def test_written_file_reads_back(self):
        path = Path(self.tmp) / 'out.strong.csv'
        write_strong_csv(path, self.rows)
        with path.open(newline='', encoding='utf-8') as f:
            back = list(csv.DictReader(f))
        self.assertEqual(list(back[0]), STRONG_HEADER)
        self.assertEqual(back[0]['Notes'], 'Grip wide\nsecond line')
        self.assertEqual(sum(len(s) for s in load_strong(path).values()), len(self.rows))

    def test_cli_writes_file_and_reports(self):
        out = Path(self.tmp) / 'cli.strong.csv'
        self.assertEqual(hevy_converter.main([str(Path(self.tmp) / 'hevy.csv'), '-o', str(out),
                                              '--timezone', 'Asia/Manila']), 0)
        self.assertTrue(out.is_file())
        self.assertEqual(hevy_converter.main([str(Path(self.tmp) / 'missing.csv')]), 1)


class TestCompareRoundtrip(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.before = hevy_format.read_export(write_fixture(tmp.name)).workouts

    def test_identical(self):
        diffs, matched, offset, renames = compare_roundtrip.compare(self.before, self.before)
        self.assertEqual((dict(diffs), matched, offset.total_seconds()), ({}, 2, 0))

    def test_lost_set_type_rpe_superset_and_rename(self):
        after = hevy_format.read_export(self.write_changed()).workouts
        diffs, matched, offset, renames = compare_roundtrip.compare(self.before, after)
        self.assertEqual(matched, 2)
        self.assertIn('set set_type', diffs)
        self.assertIn('set rpe', diffs)
        self.assertIn('superset', diffs)
        self.assertEqual(renames[('Hack Squat', 'Hack Squat (Machine)')], 2)   # two blocks

    def write_changed(self):
        """The fixture as Hevy might return it: warm-up and failure types, RPE and superset lost,
        Hack Squat imported as the machine version."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        changed = []
        for r in ROWS:
            r = dict(r, typ='normal', rpe='', sup='')
            if r['ex'] == 'Hack Squat':
                r['ex'] = 'Hack Squat (Machine)'
            changed.append(line(**r))
        return write_fixture(tmp.name, changed)


if __name__ == '__main__':
    unittest.main()
