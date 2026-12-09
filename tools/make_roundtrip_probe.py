"""Probe what Hevy's Strong import keeps, for the Hevy -> Strong -> Hevy round trip.

  make   write output/rtprobe-01.strong.csv (hand-made workouts, one question each) and
         output/rtprobe-02.strong.csv (every Hevy library name, written as hevy_converter.py writes it)
  check  read the Hevy export taken after importing a probe file and show what came back

Per file: import it in Hevy (Profile > Settings > Export & Import Data), export workouts, save the export
as hevy-export/rtprobe-NN.csv, revert the import (only one import can exist at a time), then

  uv run --no-project python tools/make_roundtrip_probe.py check hevy-export/rtprobe-01.csv hevy-export/rtprobe-02.csv

File 01 holds the risky questions (Set Order letters, RPE); if Hevy rejects it, remove the P1 workout
from PROBES and make again. Workouts are titled "RTPROBE ..." and dated 2021, so they are easy to find.
The set values of file 02 reuse tools/make_map_test.py (one set type per exercise, so Hevy drops nothing).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
from exerciseList import hevy_library, import_name  # noqa: E402
from hevy_format import HevyWorkout, read_export  # noqa: E402
from make_map_test import MAX_CUSTOM, SET_VALUES, group, set_kind  # noqa: E402
from strong_format import unsupported_rows, write_strong_csv  # noqa: E402

OUT_DIR = ROOT / 'output'
NOTE = re.compile(r'^rt: (.+)$', re.M)
# Hevy library exercises that track time or distance only; a reps set is dropped (rtprobe-02, 2026-12-09)
ACTIVITIES = {'Aerobics', 'Climbing', 'Cycling', 'Hiking', 'Running', 'Skating', 'Skiing', 'Snowboarding',
              'Stretching', 'Swimming', 'Walking', 'Yoga'}
LOADED = re.compile(r'\((Barbell|Dumbbell|Kettlebell|Smith Machine|Machine|Cable|Plate|EZ Bar|Trap Bar)')

# Rows: [date (UTC), title, duration, exercise, set order, weight, reps, distance km, seconds, note, workout note, RPE]


def row(date, title, name, order, weight=0.0, reps=0.0, distance=0.0, seconds=0.0, note='', wnote='',
        rpe='', duration='30m'):
    return [date, title, duration, name, order, weight, reps, distance, seconds, note, wnote, rpe]


def probes() -> list[tuple[str, list[list]]]:
    """(question, rows) for each hand-made workout. The question is printed by `check`."""
    d = '2021-05-%02d 12:00:00'
    out = []

    t = 'RTPROBE P1 set types'
    out.append(('Set Order W / D / F: does Hevy keep warm-up, drop and failure sets? '
                '(sent: W W 1 2 D F)',
                [row(d % 1, t, 'Bench Press (Barbell)', o, 60.0, 8, note='P1' if i == 0 else '')
                 for i, o in enumerate(['W', 'W', 1, 2, 'D', 'F'])]))

    t = 'RTPROBE P2 RPE'
    out.append(('RPE column: kept? (sent 6, 7.5, 10 and empty)',
                [row(d % 2, t, 'Squat (Barbell)', i, 100.0, 5, rpe=r)
                 for i, r in enumerate(['6', '7.5', '10', ''], 1)]))

    t = 'RTPROBE P3 number precision'
    out.append(('Decimals: weights 2.25 / 12.125 / 100.5 kg, distances 1.234 / 0.025 / 12.3456 km',
                [row(d % 3, t, 'Bicep Curl (Dumbbell)', i, w, 10) for i, w in enumerate([2.25, 12.125, 100.5], 1)]
                + [row(d % 3, t, 'Running (Treadmill)', i, 0.0, 0.0, km, 600.0)
                   for i, km in enumerate([1.234, 0.025, 12.3456], 1)]))

    t = 'RTPROBE P4 repeated exercise'
    out.append(('Same exercise twice in a row, numbering restarting: one block or two? '
                'Squat 1 2 | Bench | Squat 3 4, then Deadlift 1 2 / 1 2',
                [row(d % 4, t, 'Squat (Barbell)', 1, 80.0, 5, note='first squat block'),
                 row(d % 4, t, 'Squat (Barbell)', 2, 80.0, 5),
                 row(d % 4, t, 'Bench Press (Barbell)', 1, 60.0, 5),
                 row(d % 4, t, 'Squat (Barbell)', 3, 80.0, 5, note='second squat block'),
                 row(d % 4, t, 'Squat (Barbell)', 4, 80.0, 5),
                 row(d % 4, t, 'Deadlift (Barbell)', 1, 100.0, 3, note='deadlift run one'),
                 row(d % 4, t, 'Deadlift (Barbell)', 2, 100.0, 3),
                 row(d % 4, t, 'Deadlift (Barbell)', 1, 100.0, 3, note='deadlift run two'),
                 row(d % 4, t, 'Deadlift (Barbell)', 2, 100.0, 3)]))

    t = 'RTPROBE P5 text'
    out.append(('Text: line breaks, quotes, comma, umlauts, emoji, a literal backslash-n; later-set note',
                [row(d % 5, t, 'Plank', 1, seconds=30.0,
                     note='line one\nline two "quoted", with comma\nä ö ü 💪 C:\\new', wnote='workout\nnote 💪 "x"'),
                 row(d % 5, t, 'Plank', 2, seconds=30.0, note='note on the second set',
                     wnote='workout\nnote 💪 "x"')]))

    t = 'RTPROBE P6 names'
    names = ['Hack Squat', 'Hack Squat (Barbell)', 'Spinning', 'Cycling (Indoor)', 'Wrist Roller',
             'Wrist Roller (Custom)', 'Chest Fly', 'Chest Fly (Machine)']
    rows = []
    for i, n in enumerate(names, 1):
        w, r, dist, s = SET_VALUES[set_kind(n, 'Dumbbells' if 'Roller' not in n else '')]
        rows.append(row(d % 6, t, n, 1, w, r, dist, s, note=f'sent as {n}'))
    out.append(('Names: which exercise do the direct Hevy names and their Strong aliases become?', rows))

    out.append(('Times: a start with seconds (23:59:37, 2 h, crosses midnight) and an exact midnight start',
                [row('2021-05-07 23:59:37', 'RTPROBE P7 times a', 'Plank', 1, seconds=30.0, duration='2h'),
                 row('2021-05-08 00:00:00', 'RTPROBE P7 times b', 'Plank', 1, seconds=30.0, duration='59m')]))

    t = 'RTPROBE P8 custom types'
    out.append(('Custom exercises: tracking type inferred from values; export of weight 0 / empty',
                [row(d % 9, t, 'RT Custom Reps', 1, 0.0, 10),
                 row(d % 9, t, 'RT Custom Timed', 1, 0.0, 0.0, 0.0, 45.0),
                 row(d % 9, t, 'RT Custom Weighted', 1, 20.0, 5),
                 row(d % 9, t, 'RT Custom Cardio', 1, 0.0, 0.0, 0.5, 120.0),
                 row(d % 9, t, 'Pull Up', 1, 10.0, 5, note='bodyweight with weight (weight expected to be lost)')]))
    return out


def library_rows() -> tuple[list[list], int]:
    """Every Hevy library name as hevy_converter.py writes it, with the name traced in the note."""
    entries = []
    for hevy_name in sorted(hevy_library, key=str.lower):
        written, _ = import_name(hevy_name)
        entries.append(('B', hevy_name, written))
    rows = []
    for i, sets in enumerate(group(entries), 1):
        date, title = f'2021-06-{i:02d} 12:00:00', f'RTPROBE names {i:02d}'
        for _, hevy_name, written in sets:
            equipment = 'Dumbbells' if LOADED.search(hevy_name) else ''
            kind = 'cardio' if hevy_name in ACTIVITIES else set_kind(hevy_name, equipment)
            w, r, dist, s = SET_VALUES[kind]
            rows.append(row(date, title, written, 1, w, r, dist, s, note=f'rt: {hevy_name}',
                            wnote='Round-trip probe, names. Revert after export.'))
    return rows, len(entries)


def make(out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for question, probe_rows in probes():
        for r in probe_rows:
            r[10] = r[10] or f'Probe: {question}'
        rows += probe_rows
    path = out_dir / 'rtprobe-01.strong.csv'
    write_strong_csv(path, rows)
    print(f'{path}: {len(rows)} sets in {len({r[1] for r in rows})} workouts')

    rows, n = library_rows()
    unknown = {r[3] for r in rows} - set(hevy_library)
    if len(unknown) > MAX_CUSTOM:
        raise SystemExit(f'{len(unknown)} possibly custom names, limit {MAX_CUSTOM}')
    path = out_dir / 'rtprobe-02.strong.csv'
    write_strong_csv(path, rows)
    print(f'{path}: {len(rows)} sets in {len({r[1] for r in rows})} workouts, {n} library names, '
          f'{len(unknown)} written under a name that is not a Hevy library name; '
          f'rows Hevy would drop: {unsupported_rows(rows)}')
    return 0


# --------------------------------------------------------------------------- check

def show(w: HevyWorkout) -> None:
    print(f'\n{w.title}   start {w.start:%Y-%m-%d %H:%M}  end {w.end:%Y-%m-%d %H:%M}  '
          f'description {w.description!r}')
    for b in w.blocks:
        print(f'  {b.exercise}   notes {b.notes!r}   superset {b.superset_id or "-"}')
        for s in b.sets:
            print(f'      {s.set_type:8} kg {s.weight_kg:g}  reps {s.reps:g}  km {s.distance_km:g}  '
                  f's {s.seconds:g}  rpe {"-" if s.rpe is None else f"{s.rpe:g}"}')


def check(exports: list[str]) -> int:
    workouts = [w for p in exports for w in read_export(p).workouts]
    for question, probe_rows in probes():
        titles = {r[1] for r in probe_rows}
        found = sorted((w for w in workouts if w.title in titles), key=lambda w: w.title)
        print(f'\n=== {question}')
        for w in found:
            show(w)
        if not found:
            print('  (nothing came back for this probe)')
    names = [w for w in workouts if w.title.startswith('RTPROBE names')]
    if names:
        got = {}
        for w in names:
            for b in w.blocks:
                if m := NOTE.search(b.notes):
                    got[m.group(1)] = b.exercise
        result = {'library': [], 'renamed': [], 'custom': [], 'dropped': []}
        for n in hevy_library:
            g = got.get(n)
            if g is None:
                result['dropped'].append(n)
            elif g == n:
                result['library'].append(n)
            elif g in hevy_library:
                result['renamed'].append(f'{n} -> {g}')
            else:
                result['custom'].append(f'{n} -> {g}')
        print(f'\n=== Library names written as hevy_converter.py writes them ({len(hevy_library)} names)')
        for k, v in result.items():
            print(f'  {k:8} {len(v)}')
        for k in ('renamed', 'custom', 'dropped'):
            for text in result[k]:
                print(f'    {k}: {text}')
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest='command', required=True)
    m = sub.add_parser('make', help='write the probe files')
    m.add_argument('--out-dir', type=Path, default=OUT_DIR)
    c = sub.add_parser('check', help='show what came back in the export(s)')
    c.add_argument('exports', nargs='+')
    args = p.parse_args()
    return make(args.out_dir) if args.command == 'make' else check(args.exports)


if __name__ == '__main__':
    sys.exit(main())
