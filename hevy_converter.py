"""Convert a Hevy workout export (CSV) into a Strong-format CSV that Hevy can import again.

A backup you can load into a new Hevy account: export from Hevy, convert, import the result with
Profile > Settings > Export & Import Data > Import Data. Hevy cannot import its own export, so the
file is rewritten in the layout of a Strong export. Some things cannot be carried; the converter
prints what is lost (see README.md, "Back up or move a Hevy account").

  uv run --no-project python hevy_converter.py hevy-export/workout_data.csv --timezone Asia/Manila
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from exerciseList import hevy_library, import_name
from hevy_format import HevyExport, HevyWorkout, read_export
from strong_format import (format_duration, missing_file_message, note_with_extras, reshape_set, to_utc,
                           unsupported_rows, write_strong_csv)

DEFAULT_OUTPUT = 'output/hevy-backup.strong.csv'
MAX_CUSTOM = 300                       # Hevy refuses an import with more custom exercises
# Strong writes W / D / F in Set Order for warm-up, drop and failure sets. Hevy's import honours them
# (probe of 2026-12-09, tools/make_roundtrip_probe.py: W W 1 2 D F came back warmup warmup normal normal
# dropset failure), and keeps RPE values.
SET_TYPE_CODES = {'warmup': 'W', 'dropset': 'D', 'failure': 'F'}


@dataclass
class Report:
    """What the conversion could not carry over, counted."""
    workouts: int = 0
    sets: int = 0
    rows_written: int = 0
    name_changes: dict = field(default_factory=dict)         # hevy name -> (written name, reason)
    custom_exercises: set = field(default_factory=set)       # titles Hevy will create as custom
    set_types: Counter = field(default_factory=Counter)      # non-normal sets
    set_types_kept: bool = False
    rpe_sets: int = 0
    rpe_kept: bool = True
    superset_blocks: int = 0
    merged_blocks: int = 0                                   # adjacent blocks of one exercise
    reshaped_sets: int = 0
    unsupported_rows: int = 0

    def lines(self) -> list[str]:
        out = [f'{self.workouts} workouts, {self.sets} sets written']
        out.append(f'exercise names: {len(self.name_changes)} rewritten so Hevy imports the right exercise'
                   if self.name_changes else 'exercise names: all written unchanged')
        for hevy, (written, reason) in sorted(self.name_changes.items()):
            out.append(f'    {hevy} -> {written}  ({"Strong alias" if reason == "alias" else "name Hevy would misread"})')
        n = len(self.custom_exercises)
        out.append(f'custom exercises Hevy will create (muscle "Other", no equipment): {n} of at most {MAX_CUSTOM}'
                   + ('  ** over the limit, Hevy will refuse the file **' if n > MAX_CUSTOM else ''))
        if self.set_types:
            kinds = ', '.join(f'{k} {v}' for k, v in self.set_types.most_common())
            out.append(f'set types: {kinds} -> ' + ('written as W/D/F in Set Order, kept by Hevy'
                                                   if self.set_types_kept else 'LOST (--no-set-type-codes)'))
        if self.rpe_sets:
            out.append(f'RPE: {self.rpe_sets} sets -> ' + ('written to the RPE column, kept by Hevy'
                                                          if self.rpe_kept else 'LOST (--no-rpe)'))
        if self.superset_blocks:
            out.append(f'supersets: {self.superset_blocks} exercises were in a superset -> LOST (no column)')
        if self.merged_blocks:
            out.append(f'adjacent blocks of one exercise: {self.merged_blocks} will merge into one')
        if self.reshaped_sets:
            out.append(f'{self.reshaped_sets} sets mixed value types Hevy drops; reshaped, value moved to the note')
        if self.unsupported_rows:
            out.append(f'** {self.unsupported_rows} rows have a combination Hevy drops (see strong_format.reshape_set) **')
        out.append('Hevy rounds weights and distances to 0.01 (10 m) in its export, so finer values are not in the file')
        out.append('not in the export, so not carried: custom exercise muscles/equipment/images, routines, '
                   'photos, gym, visibility, body measurements')
        return out


def convert(export: HevyExport, tz: ZoneInfo | None, set_type_codes: bool = True,
            keep_rpe: bool = True) -> tuple[list[list], Report]:
    """Strong rows (see strong_format.STRONG_HEADER) for every workout of the export, and a Report."""
    rep = Report(workouts=len(export.workouts), set_types_kept=set_type_codes, rpe_kept=keep_rpe)
    rows: list[list] = []
    for w in export.workouts:
        rows.extend(workout_rows(w, tz, rep, set_type_codes, keep_rpe))
    rep.rows_written = len(rows)
    rep.sets = len(rows)
    rep.unsupported_rows = unsupported_rows(rows)
    return rows, rep


def workout_rows(w: HevyWorkout, tz: ZoneInfo | None, rep: Report, set_type_codes: bool,
                 keep_rpe: bool) -> list[list]:
    date = to_utc(w.start.strftime('%Y-%m-%d %H:%M:%S'), tz)
    duration = format_duration(w.duration_s)
    order = Counter()
    rows, previous = [], None
    for block in w.blocks:
        name, reason = import_name(block.exercise)
        if reason:
            rep.name_changes[block.exercise] = (name, reason)
        if block.exercise not in hevy_library or reason == 'custom-clash':
            rep.custom_exercises.add(name)
        if block.superset_id:
            rep.superset_blocks += 1
        if previous == name:
            rep.merged_blocks += 1
        previous = name

        reshaped = [reshape_set(s.weight_kg, s.reps, s.distance_km * 1000, s.seconds) for s in block.sets]
        rep.reshaped_sets += sum(1 for *_, extra in reshaped if extra)
        note = note_with_extras(block.notes, [e for *_, e in reshaped if e], 'Hevy')
        for i, (s, (weight, reps, distance_m, seconds, _)) in enumerate(zip(block.sets, reshaped)):
            if s.set_type != 'normal':
                rep.set_types[s.set_type] += 1
            if set_type_codes and s.set_type in SET_TYPE_CODES:
                label = SET_TYPE_CODES[s.set_type]      # as in Strong, lettered sets are not numbered
            else:
                order[name] += 1
                label = order[name]
            rpe = ''
            if s.rpe is not None:
                rep.rpe_sets += 1
                if keep_rpe:
                    rpe = f'{s.rpe:g}'
            rows.append([date, w.title, duration, name, label, weight, reps, round(distance_m / 1000, 6),
                         seconds, note if i == 0 else '', w.description, rpe])
    return rows


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description='Convert a Hevy export CSV to a Strong CSV (for a Hevy import).')
    p.add_argument('input', help='Hevy workout export, e.g. hevy-export/workout_data.csv')
    p.add_argument('-o', '--output', default=DEFAULT_OUTPUT, help=f'output CSV (default: {DEFAULT_OUTPUT})')
    p.add_argument('--timezone', help='time zone the phone was in when exporting, e.g. Asia/Manila '
                                      "(default: this computer's). The export has no time zone; "
                                      'Hevy reads the written dates as UTC.')
    p.add_argument('--no-set-type-codes', action='store_true',
                   help='write every set as a normal set (default: warm-up / drop / failure sets as W / D / F)')
    p.add_argument('--no-rpe', action='store_true', help='leave the RPE column empty')
    args = p.parse_args(argv)

    if err := missing_file_message(args.input, 'Hevy export', '*.csv'):
        print(err, file=sys.stderr)
        return 1
    try:
        export = read_export(args.input)
    except (ValueError, KeyError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1
    if not export.workouts:
        print('No workouts found. Is this a Hevy workout export?', file=sys.stderr)
        return 1
    try:
        tz = ZoneInfo(args.timezone) if args.timezone else None
    except Exception:
        print(f'error: unknown time zone {args.timezone!r} (example: Asia/Manila)', file=sys.stderr)
        return 1
    tz_name = args.timezone or datetime.now().astimezone().strftime('this computer: %Z, UTC%z')

    rows, report = convert(export, tz, not args.no_set_type_codes, not args.no_rpe)
    out = Path(args.output)
    write_strong_csv(out, rows)
    print(f'Wrote {out}')
    print(f'  times: Hevy local time ({tz_name}) written as UTC; seconds are not in the export')
    if export.weight_unit != 'kg' or export.distance_unit != 'km':
        print(f'  units: export in {export.weight_unit}/{export.distance_unit}, converted to kg/km (rounded)')
    for line in report.lines():
        print(f'  {line}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except OSError as e:
        print(f'error: {e.strerror or e}' + (f': {e.filename}' if e.filename else ''), file=sys.stderr)
        sys.exit(1)
