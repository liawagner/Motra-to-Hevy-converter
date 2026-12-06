"""Write output/diagnostic.strong.csv: small synthetic workouts, one hypothesis each, for a test import into Hevy.

All workouts are dated January 2020 and titled "DIAG Tn ..." so they are easy to find and revert.
Each workout's Workout Notes state what is tested and what is expected.

Run:  uv run --no-project python tools/make_diagnostic.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from converter import write_strong_csv  # noqa: E402

# (test id, date, title, duration, workout note, [(exercise, weight, reps, distance, seconds, set note), ...])
TESTS = [
    ('T1', '2020-01-01 12:00:00', 'reps + seconds (current output)', '10m',
     'Weight/reps set with Seconds 59.9 as Motra exports it. Expect: set dropped (control).',
     [('Lateral Raise (Dumbbell)', 5.0, 10.0, 0, 59.9, 'T1 set 1 seconds 59.9'),
      ('Lateral Raise (Dumbbell)', 5.0, 10.0, 0, 60.0, 'T1 set 2 seconds 60')]),
    ('T2', '2020-01-02 12:00:00', 'reps, seconds 0 (proposed fix)', '10m',
     'Same sets with Seconds 0 and Motra set time moved to the set note. Expect: both sets kept.',
     [('Lateral Raise (Dumbbell)', 5.0, 10.0, 0, 0.0, 'Motra set time 59.9 s'),
      ('Lateral Raise (Dumbbell)', 5.0, 10.0, 0, 0.0, 'Motra set time 60 s')]),
    ('T3', '2020-01-03 12:00:00', 'carry, distance 0.05 (km), reps 0', '10m',
     "Dumbbell Farmer's Walk 10 kg, Distance 0.05, Reps 0 (current output). Is it kept, and as 50 m?",
     [("Dumbbell Farmer's Walk", 10.0, 0.0, 0.05, 0.0, 'T3 distance 0.05')]),
    ('T4', '2020-01-04 12:00:00', 'carry, distance 50 (m), reps 0', '10m',
     "Dumbbell Farmer's Walk 10 kg, Distance 50, Reps 0. Is it kept, and as 50 m or 50 km?",
     [("Dumbbell Farmer's Walk", 10.0, 0.0, 50.0, 0.0, 'T4 distance 50')]),
    ('T5', '2020-01-05 12:00:00', 'carry, distance 0.05, reps 1', '10m',
     'Same as T3 but Reps 1. Does reps 0 cause the drop?',
     [("Dumbbell Farmer's Walk", 10.0, 1.0, 0.05, 0.0, 'T5 reps 1')]),
    ('T6', '2020-01-06 12:00:00', 'carry, distance 0.05 + seconds 30', '10m',
     'Same as T3 plus Seconds 30 (a real Strong distance row also has seconds).',
     [("Dumbbell Farmer's Walk", 10.0, 0.0, 0.05, 30.0, 'T6 distance + seconds')]),
    ('T7', '2020-01-07 12:00:00', 'assisted dip, +25 / -25', '10m',
     'Triceps Dip (Assisted) set 1 weight +25, set 2 weight -25. Which keeps the assist weight?',
     [('Triceps Dip (Assisted)', 25.0, 8.0, 0, 0.0, 'T7 weight +25'),
      ('Triceps Dip (Assisted)', -25.0, 8.0, 0, 0.0, 'T7 weight -25')]),
    ('T8', '2020-01-08 12:00:00', 'Hevy library names', '10m',
     'Names verified in the Hevy library. Expect: library matches, not custom exercises.',
     [('Low Row (Suspension)', 0.0, 10.0, 0, 0.0, 'T8'),
      ('Squat (Suspension)', 0.0, 10.0, 0, 0.0, 'T8'),
      ('Farmers Walk', 10.0, 0.0, 0.05, 0.0, 'T8'),
      ('Suitcase Carry (Dumbbell)', 10.0, 0.0, 0.05, 0.0, 'T8'),
      ('Reverse Plank', 0.0, 0.0, 0, 30.0, 'T8'),
      ('Dumbbell Step Up', 10.0, 10.0, 0, 0.0, 'T8'),
      ('Glute Bridge', 0.0, 12.0, 0, 0.0, 'T8')]),
    ('T9a', '2020-01-09 12:00:00', 'time as local 12:00', '10m',
     'Date written as Manila local time 12:00 (current output). Displayed time?',
     [('Lateral Raise (Dumbbell)', 5.0, 10.0, 0, 0.0, 'T9a')]),
    ('T9b', '2020-01-10 04:00:00', 'time as UTC 04:00 (= 12:00 Manila)', '10m',
     'Date converted to UTC. Expect: displayed as 12:00 in Manila.',
     [('Lateral Raise (Dumbbell)', 5.0, 10.0, 0, 0.0, 'T9b')]),
    ('T10a', '2020-01-11 12:00:00', 'duration 1h 5m', '1h 5m',
     'Duration "1h 5m". Expect: end time 13:05 local.',
     [('Lateral Raise (Dumbbell)', 5.0, 10.0, 0, 0.0, 'T10a')]),
    ('T10b', '2020-01-12 12:00:00', 'duration 65m', '65m',
     'Duration "65m". Expect: end time 13:05 local.',
     [('Lateral Raise (Dumbbell)', 5.0, 10.0, 0, 0.0, 'T10b')]),
]


def build_rows():
    rows = []
    for tid, date, title, duration, wnote, sets in TESTS:
        order = {}
        for name, weight, reps, distance, seconds, note in sets:
            order[name] = order.get(name, 0) + 1
            rows.append([date, f'DIAG {tid} {title}', duration, name, order[name],
                         weight, reps, distance, seconds, note, f'DIAG {tid}: {wnote}', ''])
    return rows


if __name__ == '__main__':
    out = Path(__file__).resolve().parent.parent / 'output' / 'diagnostic.strong.csv'
    rows = build_rows()
    write_strong_csv(out, rows)
    print(f'Wrote {out}: {len(TESTS)} workouts, {len(rows)} sets')
