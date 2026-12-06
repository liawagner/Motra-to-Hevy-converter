"""Compare Hevy exports of the exercise-map test imports (tools/make_map_test.py) with what was sent.

Every MAPTEST set carries the note "motra: <Motra name>" (variant B, the converter's default names)
or "motra-A: <Motra name>" (variant A, --strong-names-only, written only for rows marked "hevy"),
so each exported exercise is traced back to its Motra exercise, even when Hevy renamed it.
Each one is classified:

  library   Hevy kept the name we sent, and it is in Hevy's library
  renamed   Hevy replaced the name we sent with a different library name (recorded as renamed:<name>)
  custom    the exported name is not in Hevy's library: Hevy made (or reused) a custom exercise
  dropped   the set is missing from the export

and the set's values are checked: "weight lost", "reps lost" or "time lost" are added when Hevy kept
the exercise but not the value we sent (for example a weighted set on a bodyweight exercise).

  uv run --no-project python tools/compare_map_test.py \\
      --before hevy-export/before.csv hevy-export/maptest-*.csv

Pass the Hevy export taken after each batch import (one per output/maptest-NN.strong.csv). Batches
without an export are reported as "not tested", not as dropped.

--update writes the B results into the test_result column of exercise_map.csv and the import_tested
column of hevy-exercises-list-annotated.csv. Without it, nothing is written.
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
sys.path.insert(0, str(ROOT / 'tools'))
from compare_hevy import num  # noqa: E402
from converter import load_map, resolve_name  # noqa: E402
from exerciseList import hevy_library  # noqa: E402

MAP_CSV = ROOT / 'exercise_map.csv'
ANNOTATED_CSV = ROOT / 'hevy-exercises-list-annotated.csv'
SENT_GLOB = 'maptest-[0-9]*.strong.csv'
NOTE = re.compile(r'motra(-A)?:\s*(.+?)\s*$', re.M)


def key(m: re.Match) -> tuple[str, str]:
    """(variant, Motra name) from a note match."""
    return ('A' if m.group(1) else 'B'), m.group(2)


def load_sent(path: Path) -> dict[tuple[str, str], dict]:
    """{(variant, motra name): {'name', 'weight', 'reps', 'seconds'}} from a maptest file."""
    with path.open(newline='', encoding='utf-8') as f:
        out = {}
        for r in csv.DictReader(f):
            m = NOTE.search(r['Notes'])
            if m:
                out[key(m)] = {'name': r['Exercise Name'], 'weight': num(r['Weight']),
                                   'reps': num(r['Reps']), 'seconds': num(r['Seconds'])}
        return out


def load_export(path: Path) -> tuple[dict[tuple[str, str], dict], set[str]]:
    """({(variant, motra name): exported set} for MAPTEST workouts, {every exercise title in the export})."""
    with path.open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    titles = {r['exercise_title'] for r in rows}
    found = {}
    for r in rows:
        if not r['title'].startswith('MAPTEST'):
            continue
        m = NOTE.search(r.get('exercise_notes') or '')
        if m:
            found[key(m)] = {'name': r['exercise_title'], 'weight': num(r['weight_kg']),
                                 'reps': num(r['reps']), 'seconds': num(r['duration_seconds'])}
    return found, titles


def classify(sent: dict, got: dict | None) -> str:
    if got is None:
        return 'dropped'
    if got['name'] not in hevy_library:
        result = 'custom'
    elif got['name'] == sent['name']:
        result = 'library'
    else:
        result = f'renamed:{got["name"]}'
    lost = [label for key, label in (('weight', 'weight lost'), ('reps', 'reps lost'), ('seconds', 'time lost'))
            if sent[key] and not got[key]]
    return '; '.join([result] + lost)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('exports', nargs='+', help='Hevy exports taken after importing the maptest batches')
    p.add_argument('--sent', type=Path, default=ROOT / 'output',
                   help='folder with the maptest-NN.strong.csv files that were imported (default output/)')
    p.add_argument('--before', help='Hevy export before the tests (to tell new custom exercises from old ones)')
    p.add_argument('--update', action='store_true', help='write the results to exercise_map.csv and '
                                                         'hevy-exercises-list-annotated.csv')
    p.add_argument('--show', choices=['custom', 'renamed', 'dropped', 'lost', 'gained', 'worse'], action='append',
                   help='list these rows (gained = custom with the Motra name, recognised with the Hevy name)')
    args = p.parse_args()

    for path in args.exports + ([args.before] if args.before else []):
        if not Path(path).is_file():
            print(f'error: {path} not found', file=sys.stderr)
            return 1
    sent_files = sorted(args.sent.glob(SENT_GLOB))
    if not sent_files:
        print(f'error: no maptest-NN.strong.csv files in {args.sent} (run tools/make_map_test.py)', file=sys.stderr)
        return 1

    old_custom = set()
    if args.before:
        _, titles = load_export(Path(args.before))
        old_custom = {t for t in titles if t not in hevy_library}

    sent_by_file = {f.name: load_sent(f) for f in sent_files}
    sent = {k: v for s in sent_by_file.values() for k, v in s.items()}
    got = {}
    for export in args.exports:
        found, _ = load_export(Path(export))
        got.update(found)
    tested = {f for f, s in sent_by_file.items() if set(s) & set(got)}
    for f in sorted(sent_by_file):
        n = len(sent_by_file[f])
        hit = len(set(sent_by_file[f]) & set(got))
        print(f'{f}: {n} sets sent, ' + (f'{hit} found in the exports' if f in tested else 'not tested'))
    unknown = set(got) - set(sent)
    if unknown:
        print(f'{len(unknown)} exported sets with a note that matches no sent set')

    results = {k: classify(s, got.get(k)) for f in tested for k, s in sent_by_file[f].items()}
    counts = Counter(r.split(';')[0].split(':')[0] for r in results.values())
    lost = sum('lost' in r for r in results.values())
    print('\nall tested sets: ' + ', '.join(f'{k} {counts.get(k, 0)}'
                                           for k in ('library', 'renamed', 'custom', 'dropped'))
          + f'; sets with a value lost: {lost}')
    if args.before:
        new_custom = {g['name'] for g in got.values() if g['name'] not in hevy_library} - old_custom
        print(f'custom exercises not in the before-export: {len(new_custom)}')

    b = {n: r for (v, n), r in results.items() if v == 'B'}
    a = {n: r for (v, n), r in results.items() if v == 'A'}
    gained = sorted(n for n in a if a[n].startswith('custom') and not b.get(n, 'custom').startswith(('custom', 'dropped')))
    worse = sorted(n for n in a if b.get(n, '').startswith('custom') and not a[n].startswith(('custom', 'dropped')))
    print(f'\n"hevy" rows tested both ways: {len(a)}. Recognised only with the Hevy name: {len(gained)}; '
          f'only with the Motra name: {len(worse)}')

    for kind in args.show or []:
        rows = {'gained': gained, 'worse': worse}.get(kind)
        if rows is None:
            rows = sorted(n for n, r in b.items() if (kind == 'lost' and 'lost' in r) or r.startswith(kind))
        print(f'\n-- {kind} ({len(rows)})')
        for n in rows:
            print(f'  {n}: {b.get(n, "")}' + (f'   (Motra name: {a[n]})' if n in a and a[n] != b.get(n) else ''))

    renames = sorted({(sent[('B', n)]['name'], r.split(';')[0].split(':', 1)[1])
                      for n, r in b.items() if r.startswith('renamed:')})
    if renames:
        print(f'\nHevy renamed {len(renames)} names on import (candidates for hevy_renames in exerciseList.py):')
        for sent_name, hevy_name in renames:
            print(f'  {sent_name!r}: {hevy_name!r},')

    if args.update:
        with MAP_CSV.open(newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            header, rows = reader.fieldnames, list(reader)
        # Only where the map still writes the name that was tested; a changed row needs a new test.
        mapping = load_map(MAP_CSV)
        stale = 0
        for r in rows:
            n = r['motra_name']
            if n not in b:
                continue
            if resolve_name(n, mapping) == sent[('B', n)]['name']:
                r['test_result'] = b[n]
            else:
                stale += 1
        with MAP_CSV.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=header, lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        recognised = {sent[('B', n)]['name'] for n, r in b.items() if r.startswith('library')}
        with ANNOTATED_CSV.open(newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            header, rows = reader.fieldnames, list(reader)
        for r in rows:
            if r['hevy_name'] in recognised:
                r['import_tested'] = 'library (maptest)'
        with ANNOTATED_CSV.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=header, lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        print(f'\nwrote test_result to {MAP_CSV.name} and import_tested to {ANNOTATED_CSV.name}; '
              f'{stale} rows skipped because the map now writes a different name')
    return 0


if __name__ == '__main__':
    sys.exit(main())
