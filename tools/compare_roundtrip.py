"""Compare two Hevy exports: the one you converted (before) and the one taken after importing the result.

Shows everything the round trip Hevy -> Strong CSV -> Hevy changed or lost: workouts, times,
descriptions, exercise names, notes, supersets and every set value (type, weight, reps, distance,
seconds, RPE).

  uv run --no-project python tools/compare_roundtrip.py hevy-export/workout_data.csv hevy-export/roundtrip.csv

-v lists every difference (default: the first 5 per kind).
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
from compare_hevy import detect_offset  # noqa: E402
from hevy_format import HevySet, HevyWorkout, read_export  # noqa: E402

SET_FIELDS = ('set_type', 'weight_kg', 'reps', 'distance_km', 'seconds', 'rpe')
EPS = 1e-6


def same(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) < EPS
    return a == b


def diff_sets(a: HevySet, b: HevySet) -> list[str]:
    return [f for f in SET_FIELDS if not same(getattr(a, f), getattr(b, f))]


def compare(before: list[HevyWorkout], after: list[HevyWorkout]):
    """Return (differences {kind: [text]}, matched workout count, offset, {(name before, name after): n})."""
    b_by = {(w.start, w.title): w for w in before}
    a_by = {(w.start, w.title): w for w in after}
    offset = detect_offset(b_by, a_by)
    diffs: dict[str, list[str]] = defaultdict(list)
    renames: Counter = Counter()
    matched = 0
    seen = set()
    for (start, title), wb in sorted(b_by.items()):
        wa = a_by.get((start + offset, title))
        label = f'{start:%Y-%m-%d %H:%M} {title}'
        if wa is None:
            diffs['workout missing after'].append(label)
            continue
        seen.add((start + offset, title))
        matched += 1
        if wb.duration_s != wa.duration_s:
            diffs['duration'].append(f'{label}: {wb.duration_s // 60} min -> {wa.duration_s // 60} min')
        if wb.description != wa.description:
            diffs['workout description'].append(f'{label}: {wb.description!r} -> {wa.description!r}')
        if len(wb.blocks) != len(wa.blocks):
            diffs['exercise blocks (count)'].append(f'{label}: {len(wb.blocks)} -> {len(wa.blocks)}')
            continue
        for i, (xb, xa) in enumerate(zip(wb.blocks, wa.blocks), 1):
            where = f'{label} / #{i} {xb.exercise}'
            if xb.exercise != xa.exercise:
                diffs['exercise name'].append(f'{where} -> {xa.exercise}')
                renames[(xb.exercise, xa.exercise)] += 1
            if xb.notes != xa.notes:
                diffs['exercise notes'].append(f'{where}: {xb.notes!r} -> {xa.notes!r}')
            if bool(xb.superset_id) != bool(xa.superset_id):
                diffs['superset'].append(f'{where}: superset {xb.superset_id or "-"} -> {xa.superset_id or "-"}')
            if len(xb.sets) != len(xa.sets):
                diffs['sets (count)'].append(f'{where}: {len(xb.sets)} -> {len(xa.sets)}')
                continue
            for n, (sb, sa) in enumerate(zip(xb.sets, xa.sets), 1):
                for f in diff_sets(sb, sa):
                    diffs[f'set {f}'].append(f'{where} set {n}: {getattr(sb, f)} -> {getattr(sa, f)}')
    for key, w in a_by.items():
        if key not in seen:
            diffs['workout only after'].append(f'{key[0]:%Y-%m-%d %H:%M} {key[1]}')
    return diffs, matched, offset, renames


def count_sets(ws: list[HevyWorkout]) -> int:
    return sum(len(b.sets) for w in ws for b in w.blocks)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('before', help='Hevy export that was converted')
    p.add_argument('after', help='Hevy export taken after importing the converted file')
    p.add_argument('-v', '--verbose', action='store_true', help='list every difference')
    args = p.parse_args()

    for label, path in (('before', args.before), ('after', args.after)):
        if not Path(path).is_file():
            print(f'error: {label} export {path} not found', file=sys.stderr)
            return 1
    try:
        before, after = read_export(args.before).workouts, read_export(args.after).workouts
    except ValueError as e:
        print(f'error: {e}', file=sys.stderr)
        return 1

    diffs, matched, offset, renames = compare(before, after)
    print(f'before: {len(before)} workouts, {count_sets(before)} sets, '
          f'{len({b.exercise for w in before for b in w.blocks})} exercises')
    print(f'after:  {len(after)} workouts, {count_sets(after)} sets, '
          f'{len({b.exercise for w in after for b in w.blocks})} exercises')
    print(f'matched by start time and title: {matched} (after = before {offset.total_seconds() / 3600:+g} h)')
    if offset != timedelta(0):
        print('  note: a shift means the time zone used for the conversion differs from the phone\'s')

    if not diffs:
        print('\nNo differences: the round trip kept everything the export contains.')
        return 0
    print('\nDifferences by kind:')
    for kind, items in sorted(diffs.items(), key=lambda kv: -len(kv[1])):
        print(f'  {len(items):5}  {kind}')
    for kind, items in sorted(diffs.items(), key=lambda kv: -len(kv[1])):
        print(f'\n-- {kind} ({len(items)})')
        for text in items if args.verbose else items[:5]:
            print(f'  {text}')
        if not args.verbose and len(items) > 5:
            print(f'  ... {len(items) - 5} more (-v)')
    if renames:
        print('\nExercise names that changed:')
        for (old, new), n in renames.most_common():
            print(f'  {n:4}  {old} -> {new}')
    return 1


if __name__ == '__main__':
    sys.exit(main())
