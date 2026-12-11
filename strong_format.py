"""Writing a Strong-format CSV: the layout, time and number formats, and the rules for sets Hevy would drop.

Shared by converter.py (Motra -> Strong) and hevy_converter.py (Hevy export -> Strong). Nothing here
knows about Motra or about Hevy exports.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

STRONG_HEADER = ['Date', 'Workout Name', 'Duration', 'Exercise Name', 'Set Order', 'Weight',
                 'Reps', 'Distance', 'Seconds', 'Notes', 'Workout Notes', 'RPE']


# --------------------------------------------------------------------------- formats

def format_duration(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    h, m = divmod(minutes, 60)
    if h and m:
        return f'{h}h {m}m'
    return f'{h}h' if h else f'{m}m'


def format_number(value: float) -> str:
    return repr(float(value))


def to_utc(local_start: str, tz: ZoneInfo | None) -> str:
    """Hevy reads the Strong Date as UTC (diagnostic T9, 2026-12-05). The sources write local time.

    local_start is 'YYYY-MM-DD HH:MM:SS'. tz None means this computer's time zone."""
    dt = datetime.strptime(local_start, '%Y-%m-%d %H:%M:%S')
    dt = dt.replace(tzinfo=tz) if tz else dt.astimezone()  # naive -> system local time zone
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def quote(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def format_row(row: list) -> str:
    """Match the quoting of a real Strong export: text quoted, date/duration/numbers bare."""
    date, title, duration, name, order, weight, reps, distance, seconds, note, wnotes, rpe = row
    return ','.join([
        date, quote(title), duration, quote(name), str(order), format_number(weight),
        format_number(reps), format_number(distance) if distance else '0', format_number(seconds),
        quote(note), quote(wnotes), str(rpe),
    ])


def write_strong_csv(path: Path, rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as f:
        f.write(','.join(STRONG_HEADER) + '\n')
        for row in rows:
            f.write(format_row(row) + '\n')


# --------------------------------------------------------------------------- sets Hevy drops

# Hevy exercises that track steps + time where the source logs time only. The step
# count is estimated from the time (steps per minute) and written to the Reps column.
ESTIMATED_STEPS_PER_MIN = {'Stair Machine (Steps)': 60}


def estimate_steps(name: str, reps: float, seconds: float) -> float:
    """Steps for a time-only set of a steps exercise (see ESTIMATED_STEPS_PER_MIN), else reps unchanged."""
    spm = ESTIMATED_STEPS_PER_MIN.get(name)
    if spm and reps == 0 and seconds > 0:
        return float(round(seconds / 60 * spm))
    return reps

def reshape_set(weight: float, reps: float, distance_m: float, seconds: float
                ) -> tuple[float, float, float, float, tuple[str, str] | None]:
    """Reshape a set into one Strong can express: one exercise type per set.

    Returns (weight, reps, distance_m, seconds, extra) where extra is (label, value)
    for data moved into the exercise note. Rules come from the Hevy imports of 2026-12:
    - reps + seconds: Hevy drops the set. The set duration is dropped.
    - weight + distance (carries): Hevy drops the set. Written as weight x 1 rep, distance in the note.
    - weight + seconds, no reps (Arm Ergometer level): Hevy drops the set. Time kept, level in the note.
    - negative weight (machine assistance): written positive, as Hevy's assisted exercises expect.
    """
    distance = distance_m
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


def note_with_extras(first_note: str, extras: list[tuple[str, str]], source: str) -> str:
    """Append the data reshape_set moved out of a set to the exercise note, e.g.
    "Motra distance per set: 110 m, 60 m". Hevy keeps one note per exercise: the first set's."""
    if not extras:
        return first_note
    label = extras[0][0]
    return '\n'.join(filter(None, [first_note, f'{source} {label}: ' + ', '.join(v for _, v in extras)]))


def unsupported_rows(rows: list[list]) -> int:
    """Rows a real Strong export never contains (and Hevy drops). Should be 0."""
    bad = 0
    for _, _, _, name, _, weight, reps, distance, seconds, *_ in rows:
        if (reps > 0 and seconds > 0 and name not in ESTIMATED_STEPS_PER_MIN) or (distance > 0 and weight != 0) or \
                (seconds > 0 and weight != 0 and reps == 0) or weight < 0:
            bad += 1
    return bad


# --------------------------------------------------------------------------- files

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
