# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1"]
# ///
"""Convert a Motra workout export (.xlsx) into a Strong-format CSV.

The Strong CSV can be imported into Hevy (and other apps that read Strong
exports). See README.md for the full workflow.
"""

from __future__ import annotations

import argparse
import csv
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from exerciseList import hevy_exercises, strong_exercises

STRONG_HEADER = ['Date', 'Workout Name', 'Duration', 'Exercise Name', 'Set Order', 'Weight',
                 'Reps', 'Distance', 'Seconds', 'Notes', 'Workout Notes', 'RPE']
MAP_HEADER = ['motra_name', 'target_name', 'confidence', 'note', 'test_result']
# Confidence values whose target_name is written to the CSV. custom / review keep the Motra name.
STRONG_TARGETS = ('high', 'medium')
MAPPED = STRONG_TARGETS + ('hevy',)
LEGACY_CONFIDENCE = {'keep': 'custom', 'outside-list': 'medium'}
SET_HEADER_FIRST = ('Exercise', 'Weight (kgs)')
DEFAULT_OUTPUT = 'output/motra-converted-to-hevy.strong.csv'
DEFAULT_MAP = 'exercise_map.csv'


# --------------------------------------------------------------------------- parsing

@dataclass
class Set:
    row: int
    exercise: str
    weight: float
    reps: float
    seconds: float
    distance_m: float
    rest: float
    note: str


@dataclass
class Workout:
    index: int
    first_row: int
    title: str
    start: str = ''
    last_row: int = 0
    meta: dict = field(default_factory=dict)
    hr_zones: list = field(default_factory=list)
    sets: list = field(default_factory=list)

    @property
    def duration_s(self) -> int:
        return int(to_float(self.meta.get('Total Duration (seconds)')))


def to_float(value) -> float:
    if value is None or (isinstance(value, str) and value.strip() in ('', 'N/A')):
        return 0.0
    return float(value)


def is_blank(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == '')


def text(value) -> str:
    return '' if value is None else str(value).strip()


def parse_motra(path: str | Path) -> list[Workout]:
    """Parse the stacked per-workout blocks of a Motra export, keyed on labels."""
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=False, data_only=True)
    ws = wb.worksheets[0]
    workouts: list[Workout] = []
    current: Workout | None = None
    in_sets = False
    zone_header: list | None = None
    prev_a = None

    for row_no, row in enumerate(ws.iter_rows(values_only=True), start=1):
        row = list(row) + [None] * (9 - len(row))
        a = row[0]

        if a == 'Workout Start':
            if current is not None and not current.last_row:
                current.last_row = row_no - 2
            current = Workout(index=len(workouts) + 1, first_row=row_no - 1,
                              title=text(prev_a), start=text(row[1]))
            workouts.append(current)
            in_sets = False
            zone_header = None
        elif current is None:
            pass
        elif in_sets:
            if is_blank(a):
                in_sets = False
                current.last_row = row_no
            else:
                current.sets.append(Set(
                    row=row_no, exercise=text(a), weight=to_float(row[1]), reps=to_float(row[2]),
                    seconds=to_float(row[3]), distance_m=to_float(row[4]), rest=to_float(row[5]),
                    note=text(row[8])))
                current.last_row = row_no
        elif (a, row[1]) == SET_HEADER_FIRST:
            in_sets = True
        elif a == 'Zone 1':
            zone_header = [text(v) for v in row if not is_blank(v)]
        elif zone_header is not None:
            current.hr_zones = list(zip(zone_header, [text(v) for v in row[:len(zone_header)]]))
            zone_header = None
        elif not is_blank(a) and row[1] is not None:
            current.meta[text(a)] = row[1]
        prev_a = a

    return workouts


# --------------------------------------------------------------------------- selection

def parse_ranges(spec: str) -> list[tuple[int, int]]:
    ranges = []
    for part in spec.split(','):
        part = part.strip()
        if not part:
            continue
        lo, _, hi = part.partition('-')
        lo_i = int(lo)
        hi_i = int(hi) if hi else lo_i
        if hi_i < lo_i:
            raise ValueError(f'invalid range "{part}"')
        ranges.append((lo_i, hi_i))
    if not ranges:
        raise ValueError('empty --rows value')
    return ranges


def select_workouts(workouts: list[Workout], ranges: list[tuple[int, int]] | None) -> list[Workout]:
    """Keep every workout whose row span overlaps one of the ranges (whole workouts only)."""
    if not ranges:
        return workouts
    return [w for w in workouts if any(lo <= w.last_row and hi >= w.first_row for lo, hi in ranges)]


# --------------------------------------------------------------------------- exercise map

def load_map(path: str | Path) -> dict[str, tuple[str, str]]:
    """Return {motra_name: (target_name, confidence)}. Missing file -> empty map.

    Older maps name the column strong_name and use the labels keep / outside-list; both are read.
    """
    path = Path(path)
    if not path.exists():
        return {}
    with path.open(newline='', encoding='utf-8') as f:
        mapping = {}
        for r in csv.DictReader(f):
            if not r.get('motra_name'):
                continue
            target = (r.get('target_name') if 'target_name' in r else r.get('strong_name')) or ''
            conf = (r.get('confidence') or '').strip()
            mapping[r['motra_name']] = (target.strip(), LEGACY_CONFIDENCE.get(conf, conf))
        return mapping


def strong_names_only(mapping: dict) -> dict:
    """The map with every `hevy` row turned into `custom`: only Strong names are written."""
    return {m: (('', 'custom') if conf == 'hevy' else (t, conf)) for m, (t, conf) in mapping.items()}


def resolve_name(motra_name: str, mapping: dict) -> str:
    """The name to write: the map's target for high / medium / hevy rows, else the Motra name.

    A custom row may name its own custom exercise in target_name, for a Motra name that Hevy's
    import would otherwise misread (Hevy turns "Wrist Roller" into Zercher Squat)."""
    target, confidence = mapping.get(motra_name, ('', ''))
    return target if target and confidence in MAPPED + ('custom',) else motra_name


def check_map_targets(mapping: dict) -> list[str]:
    """Flag targets whose confidence does not match the reference lists in exerciseList.py."""
    issues = []
    for motra, (target, conf) in mapping.items():
        if conf in STRONG_TARGETS and target not in strong_exercises:
            issues.append(f'{motra!r} -> {target!r} is "{conf}" but not in strong_exercises')
        if conf == 'hevy' and target not in hevy_exercises:
            issues.append(f'{motra!r} -> {target!r} is "hevy" but not in hevy_exercises')
        if conf == 'custom' and target and (target in strong_exercises or target in hevy_exercises):
            issues.append(f'{motra!r} -> {target!r} is "custom" but a library name')
    return issues


def write_map(path: Path, names: list[str], existing: dict) -> tuple[int, int]:
    """Write the map: keep existing rows (with notes), append new names for review."""
    old_rows = []
    if path.exists():
        with path.open(newline='', encoding='utf-8') as f:
            old_rows = list(csv.DictReader(f))
    known = {r['motra_name'] for r in old_rows}
    for r in old_rows:   # older maps: strong_name column, keep / outside-list labels
        if 'target_name' not in r:
            r['target_name'] = r.pop('strong_name', '')
        r['confidence'] = LEGACY_CONFIDENCE.get(r.get('confidence', ''), r.get('confidence', ''))
    new_rows = [{'motra_name': n, 'target_name': '', 'confidence': 'review',
                 'note': 'new name: fill in target_name or set confidence to custom'}
                for n in names if n not in known]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=MAP_HEADER, lineterminator='\n')
        w.writeheader()
        w.writerows({k: r.get(k, '') for k in MAP_HEADER} for r in old_rows + new_rows)
    return len(old_rows), len(new_rows)


# --------------------------------------------------------------------------- Strong rows

def format_duration(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    h, m = divmod(minutes, 60)
    if h and m:
        return f'{h}h {m}m'
    return f'{h}h' if h else f'{m}m'


def format_number(value: float) -> str:
    return repr(float(value))


def workout_notes(w: Workout) -> str:
    parts = []
    effort = w.meta.get('Effort')
    if effort is not None and text(effort) not in ('', 'N/A'):
        parts.append(f'Effort {text(effort)}/10')
    calories = w.meta.get('Burned Calories')
    if calories is not None and text(calories) not in ('', 'N/A'):
        parts.append(f'{text(calories)} kcal')
    tvl = w.meta.get('Total TVL (kgs)')
    if tvl is not None and text(tvl) != '':
        parts.append(f'TVL {text(tvl)} kg')
    if w.hr_zones:
        zones = ', '.join(f'{z.replace("Zone ", "Z")} {v}' for z, v in w.hr_zones)
        parts.append(f'HR {zones}')
    return ('Motra: ' + ' · '.join(parts)) if parts else ''


def to_utc(local_start: str, tz: ZoneInfo | None) -> str:
    """Hevy reads the Strong Date as UTC (diagnostic T9, 2026-12-05). Motra writes local time."""
    dt = datetime.strptime(local_start, '%Y-%m-%d %H:%M:%S')
    dt = dt.replace(tzinfo=tz) if tz else dt.astimezone()  # naive -> system local time zone
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def strong_set(s: Set) -> tuple[float, float, float, float, tuple[str, str] | None]:
    """Reshape a Motra set into one Strong can express: one exercise type per set.

    Returns (weight, reps, distance_m, seconds, extra) where extra is (label, value)
    for data moved into the exercise note. Rules come from the Hevy imports of 2026-12:
    - reps + seconds: Hevy drops the set. Motra's set duration is dropped (it stays in the .xlsx).
    - weight + distance (carries): Hevy drops the set. Written as weight x 1 rep, distance in the note.
    - weight + seconds, no reps (Arm Ergometer level): Hevy drops the set. Time kept, level in the note.
    - negative weight (Motra's machine assistance): written positive, as Hevy's assisted exercises expect.
    """
    weight, reps, distance, seconds = s.weight, s.reps, s.distance_m, s.seconds
    extra = None
    if reps > 0:
        seconds = 0.0
    if distance > 0 and weight != 0:
        extra = ('distance per set', f'{distance:g} m')
        reps, distance, seconds = (reps or 1.0), 0.0, 0.0
    elif seconds > 0 and weight != 0 and reps == 0:
        extra = ('weight/level per set', f'{weight:g}')
        weight = 0.0
    return abs(weight), reps, distance, seconds, extra


def exercise_runs(sets: list[Set]) -> list[list[Set]]:
    """Consecutive sets of the same exercise. Hevy shows each run as one exercise block."""
    runs: list[list[Set]] = []
    for s in sets:
        if runs and runs[-1][0].exercise == s.exercise:
            runs[-1].append(s)
        else:
            runs.append([s])
    return runs


def build_rows(w: Workout, mapping: dict, distance_unit: str, include_workout_notes: bool,
               tz: ZoneInfo | None) -> list[list]:
    date = to_utc(w.start, tz)
    duration = format_duration(w.duration_s)
    notes = workout_notes(w) if include_workout_notes else ''
    order = Counter()
    rows = []
    for run in exercise_runs(w.sets):
        reshaped = [strong_set(s) for s in run]
        # Hevy keeps one note per exercise block: the first set's. Motra puts its notes there too.
        extras = [e for *_, e in reshaped if e]
        first_note = run[0].note
        if extras:
            label = extras[0][0]
            first_note = '\n'.join(filter(None, [first_note, f'Motra {label}: ' + ', '.join(v for _, v in extras)]))
        for i, (s, (weight, reps, distance, seconds, _)) in enumerate(zip(run, reshaped)):
            name = resolve_name(s.exercise, mapping)
            order[name] += 1
            distance = distance / 1000 if distance_unit == 'km' else distance
            rows.append([date, w.title, duration, name, order[name], weight, reps,
                         distance, seconds, first_note if i == 0 else s.note, notes, ''])
    return rows


def unsupported_rows(rows: list[list]) -> int:
    """Rows a real Strong export never contains (and Hevy drops). Should be 0."""
    bad = 0
    for _, _, _, _, _, weight, reps, distance, seconds, *_ in rows:
        if (reps > 0 and seconds > 0) or (distance > 0 and weight != 0) or \
                (seconds > 0 and weight != 0 and reps == 0) or weight < 0:
            bad += 1
    return bad


def quote(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def format_row(row: list) -> str:
    """Match the quoting of a real Strong export: text quoted, date/duration/numbers bare."""
    date, title, duration, name, order, weight, reps, distance, seconds, note, wnotes, rpe = row
    return ','.join([
        date, quote(title), duration, quote(name), str(order), format_number(weight),
        format_number(reps), format_number(distance) if distance else '0', format_number(seconds),
        quote(note), quote(wnotes), rpe,
    ])


def write_strong_csv(path: Path, rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as f:
        f.write(','.join(STRONG_HEADER) + '\n')
        for row in rows:
            f.write(format_row(row) + '\n')


# --------------------------------------------------------------------------- reports

def print_workout_list(workouts: list[Workout]) -> None:
    print(f'{"#":>4}  {"rows":>11}  {"start":19}  {"sets":>4}  {"dur":>7}  title')
    for w in workouts:
        span = f'{w.first_row}-{w.last_row}'
        print(f'{w.index:>4}  {span:>11}  {w.start:19}  {len(w.sets):>4}  '
              f'{format_duration(w.duration_s):>7}  {w.title}')
    print(f'\n{len(workouts)} workouts, {sum(len(w.sets) for w in workouts)} sets')


def print_exercise_list(workouts: list[Workout], mapping: dict) -> None:
    counts = Counter(s.exercise for w in workouts for s in w.sets)
    width = max(len(n) for n in counts)
    for name in sorted(counts, key=str.lower):
        target, conf = mapping.get(name, ('', 'UNMAPPED'))
        shown = resolve_name(name, mapping)
        arrow = f'-> {shown}' if shown != name else '(kept)'
        print(f'{name:<{width}}  {counts[name]:>4}  {conf or "?":<12}  {arrow}')
    print(f'\n{len(counts)} distinct exercise names')


def validate(workouts: list[Workout], rows_written: int, mapping: dict, keep_names: bool,
             verbose: bool) -> list[str]:
    warnings = []
    tvl_diffs = []
    for w in workouts:
        expected = int(to_float(w.meta.get('Total Sets')))
        if expected != len(w.sets):
            warnings.append(f'workout #{w.index} (row {w.first_row}): {len(w.sets)} sets, '
                            f'Motra says Total Sets = {expected}')
        tvl = to_float(w.meta.get('Total TVL (kgs)'))
        volume = sum(s.weight * s.reps for s in w.sets)
        if abs(volume - tvl) > 0.5:
            tvl_diffs.append(f'workout #{w.index} (row {w.first_row}): weight x reps = {volume:g} kg, '
                             f'Motra TVL = {tvl:g} kg')
    empty = [w for w in workouts if not w.sets]
    if empty:
        print(f'  skipped {len(empty)} workouts with no sets (rows '
              + ', '.join(str(w.first_row) for w in empty) + ')')
    print(f'  set counts: {len(workouts) - len([x for x in warnings if "Total Sets" in x])}'
          f' of {len(workouts)} workouts match Motra\'s Total Sets')
    # Motra's TVL counts dumbbell exercises per hand and handles assisted (negative) weight its own
    # way, so a difference here is expected and does not mean data was lost.
    print(f'  volume (info only): {len(workouts) - len(tvl_diffs)} of {len(workouts)} workouts equal '
          f'Motra TVL; Motra counts dumbbells per hand' + ('' if verbose else ' (--verbose for details)'))
    if verbose:
        for d in tvl_diffs:
            print(f'    {d}')
    names = {s.exercise for w in workouts for s in w.sets}
    if keep_names:
        print('  exercise names: all kept as Motra names (--keep-motra-names)')
    else:
        kinds = Counter('strong' if mapping.get(n, ('', ''))[1] in STRONG_TARGETS
                        else 'hevy' if mapping.get(n, ('', ''))[1] == 'hevy' and resolve_name(n, mapping) != n
                        else 'kept' for n in names)
        print(f'  exercise names: {kinds["strong"]} Strong names, {kinds["hevy"]} Hevy names, '
              f'{kinds["kept"]} kept as Motra names (custom in Hevy)')
    print(f'  {len(workouts) - len(empty)} workouts, {rows_written} sets written')
    return warnings


# --------------------------------------------------------------------------- CLI

def missing_file_message(path: str | Path, what: str, pattern: str = '*') -> str | None:
    """Return a readable error if path is not an existing file, listing likely alternatives."""
    path = Path(path)
    if path.is_file():
        return None
    if path.is_dir():
        return f'error: {what} {path} is a folder, not a file'
    msg = f'error: {what} not found: {path}'
    folder = path.parent
    if not folder.is_dir():
        return msg + f'\n  (the folder {folder}/ does not exist either)'
    candidates = sorted(f.name for f in folder.glob(pattern) if f.is_file() and not f.name.startswith('~$'))
    if candidates:
        msg += f'\n  files in {folder}/:\n' + '\n'.join(f'    {c}' for c in candidates)
    else:
        msg += f'\n  (no {pattern} files in {folder}/)'
    return msg


def newest_xlsx(folder: Path) -> Path | None:
    """Most recently modified .xlsx in folder (Excel lock files ~$... skipped), or None."""
    files = [f for f in folder.glob('*.xlsx') if f.is_file() and not f.name.startswith('~$')]
    return max(files, key=lambda f: f.stat().st_mtime, default=None)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description='Convert a Motra .xlsx export to a Strong CSV (for Hevy import).')
    p.add_argument('input', help='Motra export, e.g. motra-source/Motra_Workouts_Export_2026-12-01.xlsx, '
                                 'or a folder to use its newest .xlsx')
    p.add_argument('-o', '--output', default=DEFAULT_OUTPUT, help=f'output CSV (default: {DEFAULT_OUTPUT})')
    p.add_argument('--rows', help='Excel row ranges to convert, e.g. "1-38,2756-2800". '
                                  'Every workout touching a range is converted whole.')
    p.add_argument('--list', action='store_true', help='list workouts with their row spans and exit')
    p.add_argument('--list-exercises', action='store_true', help='list Motra exercise names and their mapping, then exit')
    p.add_argument('--map', default=DEFAULT_MAP, help=f'exercise name map (default: {DEFAULT_MAP})')
    p.add_argument('--init-map', action='store_true',
                   help='write the exercise map from the workbook names and exit (needs --force if the map exists; '
                        'existing rows are kept, new names are added for review)')
    p.add_argument('--force', action='store_true', help='allow --init-map to rewrite an existing map')
    p.add_argument('--keep-motra-names', action='store_true', help='ignore the map, keep Motra exercise names')
    p.add_argument('--strong-names-only', action='store_true',
                   help='write Motra names instead of Hevy names for "hevy" rows (only Strong names are mapped)')
    p.add_argument('--strict', action='store_true', help='fail if an exercise name is missing from the map')
    p.add_argument('--distance-unit', choices=['km', 'm'], default='km', help='unit for the Distance column (default: km)')
    p.add_argument('--no-workout-notes', action='store_true', help='leave Workout Notes empty')
    p.add_argument('--timezone', help='time zone of the Motra times, e.g. Asia/Manila '
                                      '(default: this computer\'s time zone). Dates are written in UTC.')
    p.add_argument('-v', '--verbose', action='store_true', help='list per-workout volume differences')
    args = p.parse_args(argv)

    if Path(args.input).is_dir():
        newest = newest_xlsx(Path(args.input))
        if newest is None:
            print(f'error: no .xlsx files in {Path(args.input)}/', file=sys.stderr)
            return 1
        print(f'Using newest export in {Path(args.input)}/: {newest.name}', file=sys.stderr)
        args.input = str(newest)
    if err := missing_file_message(args.input, 'Motra export', '*.xlsx'):
        print(err, file=sys.stderr)
        return 1
    from openpyxl.utils.exceptions import InvalidFileException
    try:
        workouts = parse_motra(args.input)
    except (zipfile.BadZipFile, InvalidFileException) as e:
        print(f'error: cannot read {args.input} as an Excel .xlsx file ({e})', file=sys.stderr)
        return 1
    if not workouts:
        print('No workouts found. Is this a Motra export?', file=sys.stderr)
        return 1

    if args.rows:
        try:
            ranges = parse_ranges(args.rows)
        except ValueError as e:
            p.error(f'--rows: {e}')
        workouts = select_workouts(workouts, ranges)
        if not workouts:
            print(f'No workouts overlap rows {args.rows}. Use --list to see row spans.', file=sys.stderr)
            return 1

    if Path(args.map).is_dir():
        print(f'error: exercise map {args.map} is a folder, not a file', file=sys.stderr)
        return 1
    mapping = {} if args.keep_motra_names else load_map(args.map)
    if args.strong_names_only:
        mapping = strong_names_only(mapping)

    if args.list:
        print_workout_list(workouts)
        return 0
    if args.list_exercises:
        print_exercise_list(workouts, mapping)
        return 0
    if args.init_map:
        map_path = Path(args.map)
        if map_path.exists() and not args.force:
            print(f'{map_path} exists. Use --force to add new names to it (existing rows are kept).', file=sys.stderr)
            return 1
        names = sorted({s.exercise for w in workouts for s in w.sets}, key=str.lower)
        kept, added = write_map(map_path, names, mapping)
        print(f'{map_path}: kept {kept} rows, added {added} new names for review')
        return 0

    if not args.keep_motra_names:
        if not Path(args.map).exists():
            print(f'warning: {args.map} not found, keeping all Motra names', file=sys.stderr)
        for issue in check_map_targets(mapping):
            print(f'warning: map: {issue}', file=sys.stderr)
        unmapped = sorted({s.exercise for w in workouts for s in w.sets} - set(mapping))
        if unmapped and mapping:
            print(f'warning: {len(unmapped)} exercise names not in {args.map} (kept as is): '
                  + '; '.join(unmapped), file=sys.stderr)
            if args.strict:
                return 1
        review = sorted(n for n in {s.exercise for w in workouts for s in w.sets}
                        if mapping.get(n, ('', ''))[1] == 'review')
        if review:
            print(f'warning: {len(review)} exercise names marked "review" in {args.map} (kept as is): '
                  + '; '.join(review), file=sys.stderr)

    tz = ZoneInfo(args.timezone) if args.timezone else None
    tz_name = args.timezone or datetime.now().astimezone().strftime('this computer: %Z, UTC%z')
    rows = [r for w in workouts
            for r in build_rows(w, mapping, args.distance_unit, not args.no_workout_notes, tz)]
    out = Path(args.output)
    write_strong_csv(out, rows)
    print(f'Wrote {out}')
    print(f'  times: Motra local time ({tz_name}) written as UTC')
    if bad := unsupported_rows(rows):
        print(f'  warning: {bad} rows have a combination Hevy drops (see strong_set)')
    for warning in validate(workouts, len(rows), mapping, args.keep_motra_names, args.verbose):
        print(f'  warning: {warning}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except OSError as e:  # last resort for file problems (permissions, full disk, ...)
        print(f'error: {e.strerror or e}' + (f': {e.filename}' if e.filename else ''), file=sys.stderr)
        sys.exit(1)
