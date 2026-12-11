"""Tests against a real Strong export (workouts-sample.strong.csv).

The sample is a genuine Strong app export (1,903 sets) from
https://github.com/AlexandrosKyriakakis/StrongAppAnalytics (MIT license).

Run:  uv run --no-project --with openpyxl python -m unittest discover tests
"""

import csv
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

import converter  # noqa: E402
from compare_hevy import drop_reason, load_strong  # noqa: E402

SAMPLE = ROOT / 'workouts-sample.strong.csv'
MOTRA = converter.newest_xlsx(ROOT / 'motra-source') if (ROOT / 'motra-source').is_dir() else None
DURATION = re.compile(r'^(\d+h)?( ?\d+m)?$')


def quoted_columns(line: str) -> list[int]:
    """Indexes of the fields that start with a double quote (simple lines without embedded commas)."""
    return [i for i, field in enumerate(line.rstrip('\n').split(',')) if field.startswith('"')]


class TestAgainstRealStrongExport(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with SAMPLE.open(newline='', encoding='utf-8') as f:
            cls.rows = list(csv.DictReader(f))
        cls.first_data_line = SAMPLE.read_text(encoding='utf-8').splitlines()[1]

    def test_header_matches_converter(self):
        self.assertEqual(list(self.rows[0].keys()), converter.STRONG_HEADER)

    def test_real_export_has_no_set_hevy_would_drop(self):
        """The drop rules learned from Hevy must never flag a genuine Strong row."""
        sets = [s for w in load_strong(SAMPLE).values() for s in w]
        self.assertEqual(len(sets), 1903)
        self.assertEqual([s for s in sets if drop_reason(s)], [])

    def test_duration_format_matches_strong(self):
        for d in {r['Duration'] for r in self.rows}:
            self.assertRegex(d, DURATION)
        for seconds in (59, 101, 120, 3600, 3720, 5495, 9403):
            self.assertRegex(converter.format_duration(seconds), DURATION)
        self.assertEqual(converter.format_duration(3600), '1h')
        self.assertEqual(converter.format_duration(5495), '1h 32m')
        self.assertEqual(converter.format_duration(101), '2m')

    def test_date_format_matches_strong(self):
        for r in self.rows[:50]:
            self.assertRegex(r['Date'], r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')
        self.assertRegex(converter.to_utc('2026-04-18 15:30:00', converter.ZoneInfo('Asia/Manila')),
                         r'^2026-04-18 07:30:00$')

    def test_quoting_matches_strong(self):
        row = ['2020-12-30 18:51:52', 'Evening Workout', '2h 38m', 'Snatch (Barbell)', 1,
               40.0, 3.0, 0.0, 0.0, '', '', '']
        self.assertEqual(quoted_columns(converter.format_row(row)), quoted_columns(self.first_data_line))

    def test_written_file_round_trips(self):
        rows = [['2020-01-01 00:00:00', 'A "quoted", title', '5m', 'Plank', 1, 0.0, 0.0, 0.0, 60.0,
                 'line 1\nline 2', 'note', '']]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'x.strong.csv'
            converter.write_strong_csv(path, rows)
            with path.open(newline='', encoding='utf-8') as f:
                back = list(csv.DictReader(f))
        self.assertEqual(list(back[0].keys()), converter.STRONG_HEADER)
        self.assertEqual(back[0]['Workout Name'], 'A "quoted", title')
        self.assertEqual(back[0]['Notes'], 'line 1\nline 2')


class TestSetReshaping(unittest.TestCase):

    def make(self, weight=0.0, reps=0.0, seconds=0.0, distance=0.0):
        return converter.Set(row=1, exercise='X', weight=weight, reps=reps, seconds=seconds,
                             distance_m=distance, rest=0.0, note='')

    def test_reps_and_seconds_drop_seconds(self):
        self.assertEqual(converter.strong_set(self.make(12.8, 16, 59.99))[:4], (12.8, 16, 0.0, 0.0))

    def test_carry_becomes_one_rep_with_distance_note(self):
        weight, reps, distance, seconds, extra = converter.strong_set(self.make(10.0, 0, 0, 50))
        self.assertEqual((weight, reps, distance, seconds), (10.0, 1.0, 0.0, 0.0))
        self.assertEqual(extra, ('distance per set', '50 m'))

    def test_weight_and_time_keep_time(self):
        weight, reps, distance, seconds, extra = converter.strong_set(self.make(1.0, 0, 180))
        self.assertEqual((weight, seconds), (0.0, 180))
        self.assertEqual(extra, ('weight/level per set', '1'))

    def test_negative_weight_written_positive(self):
        self.assertEqual(converter.strong_set(self.make(-25.0, 8))[0], 25.0)

    def test_cardio_unchanged(self):
        self.assertEqual(converter.strong_set(self.make(0, 0, 600, 1200))[:4], (0, 0, 1200, 600))

    def test_stair_steps_estimated_from_time(self):
        s = converter.Set(row=1, exercise='Stair Climber', weight=0.0, reps=0.0, seconds=300.0,
                          distance_m=0.0, rest=0.0, note='')
        w = converter.Workout(index=1, first_row=1, title='T', start='2026-12-01 10:00:00', sets=[s])
        mapping = {'Stair Climber': ('Stair Machine (Steps)', 'hevy')}
        [row] = converter.build_rows(w, mapping, 'km', False, None)
        self.assertEqual((row[3], row[6], row[8]), ('Stair Machine (Steps)', 300.0, 300.0))
        self.assertIn('Steps estimated at 60/min', row[9])
        self.assertEqual(converter.unsupported_rows([row]), 0)


class TestExerciseMap(unittest.TestCase):

    def test_resolution_by_confidence(self):
        mapping = {'A': ('Bench Press (Barbell)', 'high'), 'B': ('Lateral Raise (Dumbbell)', 'medium'),
                   'C': ('Bird Dog', 'hevy'), 'D': ('', 'custom'), 'E': ('Plank', 'review')}
        resolved = {n: converter.resolve_name(n, mapping) for n in 'ABCDEF'}
        self.assertEqual(resolved, {'A': 'Bench Press (Barbell)', 'B': 'Lateral Raise (Dumbbell)',
                                    'C': 'Bird Dog', 'D': 'D', 'E': 'E', 'F': 'F'})

    def test_custom_row_may_name_its_custom_exercise(self):
        mapping = {'Wrist Roller': ('Wrist Roller (Custom)', 'custom')}
        self.assertEqual(converter.resolve_name('Wrist Roller', mapping), 'Wrist Roller (Custom)')
        self.assertEqual(converter.resolve_name('Wrist Roller', converter.strong_names_only(mapping)),
                         'Wrist Roller (Custom)')
        self.assertEqual(converter.check_map_targets({'X': ('Plank', 'custom')}),
                         ["'X' -> 'Plank' is \"custom\" but a library name"])

    def test_strong_names_only_drops_hevy_targets(self):
        mapping = {'A': ('Bench Press (Barbell)', 'high'), 'C': ('Bird Dog', 'hevy')}
        only = converter.strong_names_only(mapping)
        self.assertEqual(converter.resolve_name('A', only), 'Bench Press (Barbell)')
        self.assertEqual(converter.resolve_name('C', only), 'C')

    def test_map_targets_are_in_the_libraries(self):
        mapping = converter.load_map(ROOT / 'exercise_map.csv')
        self.assertEqual(converter.check_map_targets(mapping), [])
        self.assertEqual({c for _, c in mapping.values()} - {'high', 'medium', 'hevy', 'custom', 'review'}, set())

    def test_map_covers_motra_library(self):
        with (ROOT / 'exercise-master-lists' / 'motra-exercises-list.csv').open(newline='', encoding='utf-8') as f:
            motra = {r['Full Exercise Name'] for r in csv.DictReader(f)}
        self.assertEqual(motra - set(converter.load_map(ROOT / 'exercise_map.csv')), set())


@unittest.skipUnless(MOTRA, 'Motra export not present')
class TestFullConversion(unittest.TestCase):

    def test_no_row_hevy_would_drop(self):
        workouts = converter.parse_motra(MOTRA)
        mapping = converter.load_map(ROOT / 'exercise_map.csv')
        rows = [r for w in workouts for r in
                converter.build_rows(w, mapping, 'km', True, converter.ZoneInfo('Asia/Manila'))]
        self.assertGreater(len(rows), 0)
        self.assertEqual(converter.unsupported_rows(rows), 0)


if __name__ == '__main__':
    unittest.main()
