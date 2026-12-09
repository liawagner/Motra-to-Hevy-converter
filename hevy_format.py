"""Reading a Hevy workout export (the CSV from Profile > Settings > Export & Import Data).

One row per set. Columns: title, start_time, end_time, description, exercise_title, superset_id,
exercise_notes, set_index, set_type, weight_kg, reps, distance_km, duration_seconds, rpe.

What the two exports look like (checked against real files, December 2026):
- phone app:  "7 Dec 2026, 16:00", line breaks inside notes written as a literal backslash-n
- website:    "Dec 7, 2026, 4:00 PM", real line breaks inside notes
- times are local time without a time zone, to the minute
- an account set to pounds or miles gets weight_lbs / distance_miles columns (read here, not yet seen)
- notes are repeated on every set row of an exercise; a block starts where set_index restarts

Shared by hevy_converter.py, tools/compare_hevy.py and tools/compare_roundtrip.py.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

DATE_FORMATS = ('%d %b %Y, %H:%M', '%b %d, %Y, %I:%M %p')
LB_TO_KG = 0.45359237
MILE_TO_KM = 1.609344


@dataclass
class HevySet:
    set_type: str
    weight_kg: float
    reps: float
    distance_km: float
    seconds: float
    rpe: float | None


@dataclass
class HevyBlock:
    """Consecutive sets of one exercise: what Hevy shows as one exercise card."""
    exercise: str
    notes: str
    superset_id: str
    sets: list[HevySet] = field(default_factory=list)


@dataclass
class HevyWorkout:
    title: str
    start: datetime
    end: datetime
    description: str
    blocks: list[HevyBlock] = field(default_factory=list)

    @property
    def duration_s(self) -> int:
        return int((self.end - self.start).total_seconds())


@dataclass
class HevyExport:
    workouts: list[HevyWorkout]
    weight_unit: str      # 'kg' or 'lbs' as found in the file; values are converted to kg
    distance_unit: str    # 'km' or 'miles' as found in the file; values are converted to km


def parse_date(value: str) -> datetime:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    raise ValueError(f'unknown Hevy date format: {value!r}')


def unescape(value: str) -> str:
    """The app writes a line break inside a note as backslash + n. A real line break stays one."""
    return value.replace('\\n', '\n')


def number(value: str | None) -> float:
    return float(value) if value not in (None, '') else 0.0


def read_export(path: str | Path) -> HevyExport:
    with open(path, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        weight_col = next((c for c in ('weight_kg', 'weight_lbs') if c in header), None)
        distance_col = next((c for c in ('distance_km', 'distance_miles') if c in header), None)
        if 'exercise_title' not in header or 'start_time' not in header or not weight_col:
            raise ValueError(f'{path} is not a Hevy workout export (columns: {", ".join(header)})')
        w_scale = LB_TO_KG if weight_col == 'weight_lbs' else 1.0
        d_scale = MILE_TO_KM if distance_col == 'distance_miles' else 1.0

        workouts: dict[tuple[str, str], HevyWorkout] = {}
        for r in reader:
            key = (r['start_time'], r['title'])
            w = workouts.get(key)
            if w is None:
                w = workouts[key] = HevyWorkout(r['title'], parse_date(r['start_time']),
                                                parse_date(r['end_time']), unescape(r['description']))
            last = w.blocks[-1] if w.blocks else None
            # A new block starts when the exercise changes or the set numbering restarts.
            if last is None or last.exercise != r['exercise_title'] or int(r['set_index']) == 0:
                last = HevyBlock(r['exercise_title'], unescape(r['exercise_notes']), r.get('superset_id') or '')
                w.blocks.append(last)
            weight = number(r[weight_col]) * w_scale
            distance = number(r.get(distance_col)) * d_scale if distance_col else 0.0
            last.sets.append(HevySet(
                r.get('set_type') or 'normal',
                round(weight, 2) if w_scale != 1.0 else weight,
                number(r['reps']),
                round(distance, 3) if d_scale != 1.0 else distance,
                number(r['duration_seconds']),
                float(r['rpe']) if r.get('rpe') else None))
    return HevyExport(list(workouts.values()), weight_col.split('_')[1], (distance_col or 'distance_km').split('_')[1])
