"""Reconcile a Strong CSV (what was imported) with a Hevy CSV export (what Hevy kept).

Explains every missing set by a known rule, lists anything unexplained, and shows which
exercise name Hevy turned each written name into (library renames such as
"Cycling (Indoor)" -> "Spinning").

Run:  uv run --no-project python tools/compare_hevy.py output/motra-converted-to-hevy.strong.csv "hevy-export/hevy-export-2026-12-05(01).csv"
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

STRONG_DATE = '%Y-%m-%d %H:%M:%S'
HEVY_DATE = '%d %b %Y, %H:%M'


def num(v) -> float:
    return float(v) if v not in (None, '') else 0.0


def drop_reason(s: dict) -> str | None:
    """Rules learned from the 2026-12 imports (diagnostic + full). None = Hevy keeps the set."""
    if s['reps'] > 0 and s['seconds'] > 0:
        return 'reps + seconds'
    if s['distance'] > 0 and s['weight'] != 0:
        return 'weight + distance (carry)'
    if s['seconds'] > 0 and s['weight'] != 0:
        return 'weight + seconds, no reps'
    return None


def expected_in_hevy(s: dict) -> tuple:
    """The (weight, reps, seconds) Hevy stores for a kept set. Negative weight on a
    custom exercise is kept as reps only (weight lost)."""
    return (max(s['weight'], 0.0), s['reps'], s['seconds'])


def load_strong(path):
    workouts = {}
    with open(path, newline='', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            start = datetime.strptime(r['Date'], STRONG_DATE).replace(second=0)
            w = workouts.setdefault((start, r['Workout Name']), [])
            w.append({'name': r['Exercise Name'], 'weight': num(r['Weight']), 'reps': num(r['Reps']),
                      'distance': num(r['Distance']), 'seconds': num(r['Seconds'])})
    return workouts


def load_hevy(path):
    """Return {(start, title): [(exercise_title, [sets...]), ...]} in Hevy's exercise order."""
    workouts = defaultdict(list)
    with open(path, newline='', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            key = (datetime.strptime(r['start_time'], HEVY_DATE), r['title'])
            exercises = workouts[key]
            idx = int(r['set_index'])
            if not exercises or exercises[-1][0] != r['exercise_title'] or idx == 0:
                exercises.append((r['exercise_title'], []))
            exercises[-1][1].append({'weight': num(r['weight_kg']), 'reps': num(r['reps']),
                                     'seconds': num(r['duration_seconds'])})
    return dict(workouts)


def detect_offset(strong, hevy) -> timedelta:
    """Most common start-time difference between same-titled workouts (Hevy shows local time)."""
    diffs = Counter()
    by_title = defaultdict(list)
    for start, title in hevy:
        by_title[title].append(start)
    for start, title in strong:
        for h in by_title.get(title, []):
            d = h - start
            if abs(d) <= timedelta(hours=14):
                diffs[d] += 1
    return diffs.most_common(1)[0][0] if diffs else timedelta(0)


def group_kept(sets):
    """Group kept sets into runs of the same exercise. Hevy keeps a repeated exercise
    (A, B, A) as separate blocks, and drops a block whose sets were all dropped."""
    groups = []
    for s in sets:
        if drop_reason(s) is None:
            if groups and groups[-1][0] == s['name']:
                groups[-1][1].append(s)
            else:
                groups.append((s['name'], [s]))
    return groups


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('strong_csv')
    p.add_argument('hevy_export')
    p.add_argument('-v', '--verbose', action='store_true', help='list every dropped set')
    args = p.parse_args()

    for label, path in (('Strong CSV', args.strong_csv), ('Hevy export', args.hevy_export)):
        if not Path(path).is_file():
            what = 'is a folder, not a file' if Path(path).is_dir() else 'not found'
            print(f'error: {label} {path} {what}', file=sys.stderr)
            return 1

    strong, hevy = load_strong(args.strong_csv), load_hevy(args.hevy_export)
    offset = detect_offset(strong, hevy)
    print(f'Strong CSV: {len(strong)} workouts, {sum(map(len, strong.values()))} sets')
    print(f'Hevy export: {len(hevy)} workouts, '
          f'{sum(len(s) for ex in hevy.values() for _, s in ex)} sets')
    print(f'Hevy start time = Strong Date {offset.total_seconds() / 3600:+g} h')

    reasons, unexplained, names = Counter(), [], defaultdict(Counter)
    matched_hevy = set()
    for (start, title), sets in sorted(strong.items()):
        for s in sets:
            if s['weight'] < 0 and not drop_reason(s):
                reasons['kept, negative weight lost'] += 1
            if r := drop_reason(s):
                reasons[r] += 1
                if args.verbose:
                    print(f'  dropped ({r}): {start:%Y-%m-%d %H:%M} {title} / {s["name"]}')
        key = (start + offset, title)
        expected = group_kept(sets)
        if key not in hevy:
            if expected:
                unexplained.append(f'{start} {title}: missing in Hevy, {len(expected)} exercises expected')
            else:
                reasons['workout empty after drops'] += 1
            continue
        matched_hevy.add(key)
        got = hevy[key]
        if len(got) != len(expected):
            unexplained.append(f'{start} {title}: {len(expected)} exercises expected, Hevy has {len(got)}')
            continue
        for (name, exp_sets), (h_title, h_sets) in zip(expected, got):
            names[name][h_title] += 1
            pairs = [expected_in_hevy(e) for e in exp_sets]
            hpairs = [(h['weight'], h['reps'], h['seconds']) for h in h_sets]
            if pairs != hpairs:
                unexplained.append(f'{start} {title} / {name}: sets differ {pairs} vs Hevy {hpairs}')

    extra = [k for k in hevy if k not in matched_hevy]
    print('\nDropped sets by cause:')
    for r, n in reasons.most_common():
        print(f'  {n:5}  {r}')
    print(f'\nUnexplained differences: {len(unexplained)}')
    for u in unexplained:
        print(f'  {u}')
    print(f'Hevy workouts not in the Strong CSV: {len(extra)}')
    for start, title in extra:
        print(f'  {start} {title}')
    print('\nNames Hevy changed on import (written -> Hevy):')
    for name in sorted(names):
        for h_title, n in names[name].items():
            if h_title != name:
                print(f'  {name} -> {h_title}  ({n} workouts)')


if __name__ == '__main__':
    sys.exit(main())
