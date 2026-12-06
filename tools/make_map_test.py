"""Write test imports that contain every exercise in exercise_map.csv, split into batches Hevy accepts.

Hevy refuses an import with more than 300 custom exercises, so the test is split into files
output/maptest-01.strong.csv, -02, ... with at most MAX_CUSTOM names each that Hevy may not know.
A name counts as "may not know" unless it is in the Hevy library CSV or in hevy_renames (Strong
names Hevy is known to recognise). The count is cautious: Strong names Hevy has not been seen to
accept count too.

Each Motra exercise is written once with the name the converter writes by default (variant B:
Strong name, else Hevy name, else Motra name). Rows marked "hevy" whose Hevy name differs from the Motra
name are also written a second time with the Motra name, as the converter writes them with --strong-names-only (variant A), so one import
answers "does the Hevy name avoid a custom exercise?" for each of them.

  batch 01   every mapped row (Strong and Hevy names), both variants of the "hevy" rows, the
             "review" rows, then custom rows up to MAX_CUSTOM. This batch carries the real test.
  batch 02+  the remaining custom rows (Motra names). These only confirm that Hevy does not
             recognise them; skip them if the clutter is not worth it.

Per batch: import it into Hevy, export, save the export as hevy-export/maptest-NN.csv, revert the
import (see README, "Testing the exercise map"). tools/compare_map_test.py then reads the exports.

Workouts are titled "MAPTEST nn-mm" (batch-workout) and dated 2021, one month per batch. Each set's
note is "motra: <Motra name>" (variant B) or "motra-A: <Motra name>" (variant A), which traces an
exported row back to its Motra exercise even when Hevy renames it. No name appears twice in a workout.

Set types (one per exercise, never mixed, so Hevy drops nothing):
  cardio  60 s                    treadmill, bike, rower, elliptical, stair climber, jump rope, ...
  hold    30 s                    planks, holds, stretches, poses, hangs, wall sit, foam roller
  carry   10 kg x 1 rep           farmer's walk, suitcase carry (as the converter writes carries)
  loaded  10 kg x 10 reps         Motra equipment includes a weight: dumbbells, barbell, kettlebell, ...
  reps    10 reps                 everything else: bodyweight, bands, suspension trainer, balls

Run:  uv run --no-project --with openpyxl python tools/make_map_test.py
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from converter import load_map, resolve_name, strong_names_only, unsupported_rows, write_strong_csv  # noqa: E402
from exerciseList import hevy_library, hevy_renames  # noqa: E402

MOTRA_CSV = ROOT / 'exercise-master-lists' / 'motra-exercises-list.csv'
MAP_CSV = ROOT / 'exercise_map.csv'
OUT_DIR = ROOT / 'output'
OUT_GLOB = 'maptest-*.strong.csv'
MAX_CUSTOM = 250          # Hevy's limit is 300; keep a margin
PER_WORKOUT = 50
NOTE_PREFIX = {'B': 'motra: ', 'A': 'motra-A: '}
HEVY_KNOWN = set(hevy_library) | set(hevy_renames)

CARDIO = re.compile(r'\b(assault bike|elliptical|jump rope|rowing machine|spinning|stair climber|treadmill|'
                    r'battle ropes?|arm ergometer)\b', re.I)
HOLD = re.compile(r'(plank|hold|stretch|pose|hang|wall sit|bench)$|foam roller', re.I)
CARRY = re.compile(r"\b(farmer'?s walk|carry|bear hug walk)\b", re.I)
LOADED_EQUIPMENT = ('Dumbbells', 'Barbell', 'Kettlebell', 'Plates', 'EZ Bar', 'Smith Machine', 'Medicine Ball',
                    'Trap Bar', 'Sandbag', 'Sled', 'Cable Machine', 'Machine')


def set_kind(name: str, equipment: str) -> str:
    if CARDIO.search(name):
        return 'cardio'
    if CARRY.search(name):
        return 'carry'
    if HOLD.search(name):
        return 'hold'
    if any(e in equipment for e in LOADED_EQUIPMENT) or name.startswith('Machine '):
        return 'loaded'
    return 'reps'


# kind -> (weight, reps, distance, seconds)
SET_VALUES = {'cardio': (0.0, 0.0, 0.0, 60.0), 'hold': (0.0, 0.0, 0.0, 30.0), 'carry': (10.0, 1.0, 0.0, 0.0),
              'loaded': (10.0, 10.0, 0.0, 0.0), 'reps': (0.0, 10.0, 0.0, 0.0)}


def group(entries: list[tuple[str, str, str]]) -> list[list[tuple[str, str, str]]]:
    """Workouts of up to PER_WORKOUT (variant, motra, written) entries, no written name twice in one."""
    workouts: list[tuple[list, set]] = []
    for e in entries:
        for sets, used in workouts:
            if len(sets) < PER_WORKOUT and e[2] not in used:
                break
        else:
            sets, used = [], set()
            workouts.append((sets, used))
        sets.append(e)
        used.add(e[2])
    return [w[0] for w in workouts]


def make_batches(mapping: dict) -> list[list[tuple[str, str, str]]]:
    """Lists of (variant, motra name, written name), each with at most MAX_CUSTOM unknown names."""
    only_strong = strong_names_only(mapping)
    names = sorted(mapping, key=str.lower)
    first, rest = [], []
    for n in names:
        written = resolve_name(n, mapping)
        conf = mapping[n][1]
        entry = ('B', n, written)
        if conf == 'custom':
            rest.append(entry)
        else:
            first.append(entry)
            if conf == 'hevy' and resolve_name(n, only_strong) != written:
                first.append(('A', n, resolve_name(n, only_strong)))

    def unknown(entries):
        return {w for _, _, w in entries if w not in HEVY_KNOWN}

    room = MAX_CUSTOM - len(unknown(first))
    if room < 0:
        raise SystemExit(f'batch 01 alone has {len(unknown(first))} unknown names (limit {MAX_CUSTOM})')
    batches = [first + rest[:room]]
    rest = rest[room:]
    if rest:
        count = -(-len(rest) // MAX_CUSTOM)            # even split over the fewest batches
        size = -(-len(rest) // count)
        batches += [rest[i:i + size] for i in range(0, len(rest), size)]
    for b in batches:
        assert len(unknown(b)) <= MAX_CUSTOM
    return batches


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--map', type=Path, default=MAP_CSV, help='map to test (default exercise_map.csv)')
    p.add_argument('--out-dir', type=Path, default=OUT_DIR, help='where to write the batches (default output/)')
    args = p.parse_args()
    out_dir = args.out_dir
    with MOTRA_CSV.open(newline='', encoding='utf-8') as f:
        equipment = {r['Full Exercise Name']: r['Equipment'] for r in csv.DictReader(f)}
    mapping = load_map(args.map)
    batches = make_batches(mapping)

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob(OUT_GLOB):
        old.unlink()
    for old in out_dir.glob('maptest-[AB].strong.csv'):     # files of the earlier, unbatched test
        old.unlink()

    kinds = Counter()
    for b, entries in enumerate(batches, 1):
        rows = []
        workouts = group(entries)
        for i, sets in enumerate(workouts, 1):
            date = f'2021-{b:02d}-{i:02d} 12:00:00'
            title = f'MAPTEST {b:02d}-{i:02d}'
            wnote = f'Exercise map test, batch {b:02d} of {len(batches):02d}. Revert after export.'
            for variant, n, written in sets:
                kind = set_kind(n, equipment.get(n, ''))
                if variant == 'B':
                    kinds[kind] += 1
                weight, reps, distance, seconds = SET_VALUES[kind]
                rows.append([date, title, '30m', written, 1, weight, reps, distance, seconds,
                             NOTE_PREFIX[variant] + n, wnote, ''])
        path = out_dir / f'maptest-{b:02d}.strong.csv'
        write_strong_csv(path, rows)
        unknown = {w for _, _, w in entries if w not in HEVY_KNOWN}
        print(f'{path}: {len(rows)} sets in {len(workouts)} workouts, '
              f'{len({w for _, _, w in entries})} distinct names, {len(unknown)} possibly custom in Hevy; '
              f'rows Hevy would drop: {unsupported_rows(rows)}')
    total = sum(len(b) for b in batches)
    print(f'{len(batches)} batches, {total} sets ({len(mapping)} Motra exercises + '
          f'{total - len(mapping)} variant-A duplicates of "hevy" rows)')
    print('set types: ' + ', '.join(f'{k} {v}' for k, v in kinds.most_common()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
