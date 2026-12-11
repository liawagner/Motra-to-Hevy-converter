"""Build exercise_map.csv with a row for every exercise in Motra's library.

Sources (exercise-master-lists/): motra-exercises-list.csv (1,753 Motra names), strong-exercises-list.csv
(Strong's library) and hevy-exercises-list.csv (Hevy's library).

For each Motra name:
  1. A hand-checked row already in exercise_map.csv (note not starting with "auto:") wins and is
     kept as is; auto rows are regenerated.
  2. Otherwise the name is matched against Strong and Hevy, in this order:
       Strong, same movement and equipment                 -> high
       Hevy,   same movement and equipment                 -> hevy    (note: exact)
       Strong, after synonyms (Shoulder Press = Overhead)  -> medium
       Hevy,   after synonyms                              -> hevy    (note: synonym)
       EZ-bar exercise, barbell version in Strong / Hevy   -> medium / hevy
       Strong / Hevy without equipment in the target name  -> medium / hevy (note: equipment not in target)
                                                              (only for barbell, dumbbell, kettlebell, cable,
                                                              machine, plate, smith; props never fall back)
       no match                                            -> custom
                                                              (named in Hevy style: "Dumbbell X" -> "X (Dumbbell)")
  3. A synonym or equipment-fallback match whose muscle groups clearly disagree (Motra vs Strong
     body part / Hevy muscle) becomes `review`. Identical names are trusted.

Run:  uv run --no-project python tools/build_exercise_map.py [--dry-run]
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
from converter import MAP_HEADER  # noqa: E402
from exerciseList import hevy_library, strong_library  # noqa: E402

MOTRA_CSV = ROOT / 'exercise-master-lists' / 'motra-exercises-list.csv'
MAP_CSV = ROOT / 'exercise_map.csv'

# Equipment words, longest first. Value = equipment class used for matching.
EQUIPMENT = [
    ('resistance band', 'band'), ('mini loop band', 'band'), ('mini loop', 'band'), ('loop band', 'band'),
    ('band', 'band'), ('smith machine', 'smith'), ('smith', 'smith'), ('suspension trainer', 'suspension'),
    ('suspension', 'suspension'), ('trx', 'suspension'), ('balance trainer', 'balance trainer'),
    ('stability ball', 'stability ball'), ('medicine ball', 'medicine ball'), ('ez-bar', 'ez bar'),
    ('ez bar', 'ez bar'), ('barbell', 'barbell'), ('dumbbell', 'dumbbell'), ('kettlebell', 'kettlebell'),
    ('cable', 'cable'), ('machine', 'machine'), ('plate loaded', 'plate'), ('machine plates', 'plate'),
    ('plate', 'plate'), ('bodyweight', 'bw'), ('trap bar', 'trap bar'),
]
# Strong / Hevy write "(Assisted)", "(Weighted)" etc.: part of the exercise, not equipment we match on.
NON_EQUIPMENT_PARENS = {'assisted', 'weighted', 'single arm', 'indoor', 'treadmill', 'captain\'s chair'}

# Applied to every name (both sides): spelling only.
SPELLING = [
    (r'\bpush[- ]?ups?\b', 'push up'), (r'\bpull[- ]?ups?\b', 'pull up'), (r'\bchin[- ]?ups?\b', 'chin up'),
    (r'\bsit[- ]?ups?\b', 'sit up'), (r'\bstep[- ]?ups?\b', 'step up'), (r'\bv[- ]?ups?\b', 'v up'),
    (r'\bskull ?crushers?\b', 'skullcrusher'), (r'\bpull ?overs?\b', 'pullover'),
    (r'\bpull ?downs?\b', 'pulldown'), (r'\bbiceps\b', 'bicep'), (r'\btricep\b', 'triceps'),
    (r'\bfly(e)?s\b', 'fly'), (r'\bt-bar\b', 't bar'), (r'-', ' '),
]
# Applied only on the second (synonym) pass: different words, same exercise.
SYNONYMS = [
    (r'\bshoulder press\b', 'overhead press'), (r'\bmilitary press\b', 'overhead press'),
    (r'\boverhead press / overhead press\b', 'overhead press'),
    (r'\bhip abduction\b', 'hip abductor'), (r'\bhip adduction\b', 'hip adductor'),
    (r'\bab crunch\b', 'crunch'), (r'\bcurl\b$', 'bicep curl'), (r'\bbicep bicep curl\b', 'bicep curl'),
    (r'\brdl\b', 'romanian deadlift'), (r'\bsldl\b', 'stiff leg deadlift'),
    (r'\bstiff legged\b', 'stiff leg'), (r'\bfarmers? walk\b', 'farmers walk'),
    (r'\bfarmer\'s walk\b', 'farmers walk'), (r'\balternat(e|ing)\b ', ''),
    (r'^back squat$', 'squat'), (r'\bclose grip bench press\b', 'bench press close grip'),
]


def strip_plural(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith('s') and not word.endswith('ss') else word


def split_equipment(name: str) -> tuple[str | None, str]:
    """('dumbbell', 'lateral raise') from 'Dumbbell Lateral Raise' or 'Lateral Raise (Dumbbell)'."""
    text = name.strip().lower()
    equip = None
    m = re.match(r'^(.*?)\s*\(([^()]*)\)\s*$', text)
    if m and m.group(2) not in NON_EQUIPMENT_PARENS:
        for word, cls in EQUIPMENT:
            if m.group(2) == word:
                equip, text = cls, m.group(1)
                break
    if equip is None:
        for word, cls in EQUIPMENT:
            if text.startswith(word + ' '):
                equip, text = cls, text[len(word) + 1:]
                break
    return equip, text


def movement(text: str, synonyms: bool) -> str:
    for pattern, repl in SPELLING:
        text = re.sub(pattern, repl, text)
    if synonyms:
        for pattern, repl in SYNONYMS:
            text = re.sub(pattern, repl, text)
    text = re.sub(r'[^a-z0-9() ]+', ' ', text)
    return ' '.join(strip_plural(w) for w in text.split())


def keys(name: str, synonyms: bool) -> list[tuple[str | None, str]]:
    equip, text = split_equipment(name)
    mv = movement(text, synonyms)
    if equip in (None, 'bw'):      # bodyweight: target may say "(Bodyweight)" or nothing
        return [(None, mv), ('bw', mv)]
    return [(equip, mv)]


def build_index(names) -> tuple[dict, dict]:
    strict, loose = {}, {}
    for n in names:
        for k in keys(n, False):
            strict.setdefault(k, n)
        for k in keys(n, True):
            loose.setdefault(k, n)
    return strict, loose


def bare_index(names) -> dict:
    """Names that carry no equipment at all ("Power Clean", not "Squat (Bodyweight)"), by movement."""
    return {movement(text, True): n for n in names
            for equip, text in [split_equipment(n)] if equip is None}


STRONG_STRICT, STRONG_LOOSE = build_index(strong_library)
HEVY_STRICT, HEVY_LOOSE = build_index(hevy_library)
STRONG_BARE, HEVY_BARE = bare_index(strong_library), bare_index(hevy_library)
# Equipment that only loads a movement: "Dumbbell Push Press" may fall back to "Push Press".
# Props that change the exercise itself (balance trainer, stability ball, band, ...) never fall back.
LOAD_EQUIPMENT = {'barbell', 'dumbbell', 'kettlebell', 'machine', 'cable', 'plate', 'smith', 'ez bar', 'trap bar'}

# Muscle check: map each app's labels onto a few body regions.
REGION = {
    'quads': 'legs', 'quadriceps': 'legs', 'glutes': 'legs', 'hamstrings': 'legs', 'calves': 'legs',
    'adductors': 'legs', 'abductors': 'legs', 'hip flexors': 'legs', 'tibialis anterior': 'legs', 'legs': 'legs',
    'biceps': 'arms', 'triceps': 'arms', 'forearms': 'arms', 'arms': 'arms',
    'abs': 'core', 'abdominals': 'core', 'obliques': 'core', 'core': 'core',
    'lats': 'back', 'traps': 'back', 'upper back': 'back', 'lower back': 'back', 'back': 'back',
    'shoulders': 'shoulders', 'chest': 'chest',
}
TRAPS_OK = {'back', 'shoulders'}  # traps sit between back and shoulders in every app


def muscles_conflict(motra_muscles: str, target: str) -> bool:
    label = strong_library.get(target) or hevy_library.get(target) or ''
    target_region = REGION.get(label.lower())
    if target_region is None:      # Cardio, Olympic, Full Body, Other, Neck: no opinion
        return False
    regions = set()
    for m in motra_muscles.split(','):
        m = m.strip().lower()
        regions |= TRAPS_OK if m == 'traps' else {REGION.get(m)}
    regions.discard(None)
    return bool(regions) and target_region not in regions


# Unmatched exercises get a custom name in Hevy's style, "Exercise (Equipment)", instead of Motra's
# "Equipment Exercise" (user's decision, 2026-12-11). Prefix -> label, longest prefix first.
# Equipment Hevy has no category for (balls, balance trainer) keeps its name; set it to "Other" in Hevy.
CUSTOM_LABELS = [
    ('Suspension Trainer ', 'Suspension'), ('TRX ', 'Suspension'),
    ('Resistance Band ', 'Band'), ('Mini Loop Band ', 'Mini Band'), ('Band ', 'Band'),
    ('Smith Machine ', 'Smith Machine'), ('Machine ', 'Machine'), ('Cable ', 'Cable'),
    ('Dumbbell ', 'Dumbbell'), ('Barbell ', 'Barbell'), ('Kettlebell ', 'Kettlebell'),
    ('EZ-Bar ', 'EZ Bar'), ('EZ Bar ', 'EZ Bar'), ('Trap Bar ', 'Trap Bar'), ('Plate ', 'Plate'),
    ('Bodyweight ', 'Bodyweight'), ('Balance Trainer ', 'Balance Trainer'),
    ('Stability Ball ', 'Stability Ball'), ('Medicine Ball ', 'Medicine Ball'),
]


def hevy_spelling(name: str) -> str:
    """Hevy writes "Push Up" and "Single Leg" without a hyphen (it keeps "L-Sit", "Iso-Lateral")."""
    name = re.sub(r'\b(Push|Pull|Chin|Sit|Step)-(Ups?|In)\b', r'\1 \2', name)
    return re.sub(r'\b(Single|Double)-(Leg|Arm)\b', r'\1 \2', name)


def match(name: str) -> tuple[str, str, str]:
    """(target, confidence, note) for a Motra name, or ('', 'custom', ...) if nothing matches."""
    for k in keys(name, False):
        if k in STRONG_STRICT:
            return STRONG_STRICT[k], 'high', 'auto: Strong, same name'
    for k in keys(name, False):
        if k in HEVY_STRICT:
            return HEVY_STRICT[k], 'hevy', 'auto: Hevy, same name'
    for k in keys(name, True):
        if k in STRONG_LOOSE:
            return STRONG_LOOSE[k], 'medium', 'auto: Strong, synonym'
    for k in keys(name, True):
        if k in HEVY_LOOSE:
            return HEVY_LOOSE[k], 'hevy', 'auto: Hevy, synonym'
    equip, text = split_equipment(name)
    if equip == 'ez bar':          # same policy as the hand-checked rows: EZ-bar logged as barbell
        k = ('barbell', movement(text, True))
        if k in STRONG_LOOSE:
            return STRONG_LOOSE[k], 'medium', 'auto: Strong, EZ-bar logged as barbell'
        if k in HEVY_LOOSE:
            return HEVY_LOOSE[k], 'hevy', 'auto: Hevy, EZ-bar logged as barbell'
    if equip in LOAD_EQUIPMENT:
        mv = movement(text, True)
        if mv in STRONG_BARE:
            return STRONG_BARE[mv], 'medium', f'auto: Strong, equipment ({equip}) not in target name'
        if mv in HEVY_BARE:
            return HEVY_BARE[mv], 'hevy', f'auto: Hevy, equipment ({equip}) not in target name'
    return custom_name(name), 'custom', 'auto: no Strong or Hevy match; custom name in Hevy style'


def custom_name(name: str) -> str:
    """Hevy-style name for a custom exercise: "Dumbbell Lateral Lunge" -> "Lateral Lunge (Dumbbell)"."""
    for prefix, label in CUSTOM_LABELS:
        if name.startswith(prefix):
            return f'{hevy_spelling(name[len(prefix):])} ({label})'
    return hevy_spelling(name)


def load_existing(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(newline='', encoding='utf-8') as f:
        return {r['motra_name']: {k: (r.get(k) or '').strip() for k in MAP_HEADER} for r in csv.DictReader(f)}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--dry-run', action='store_true', help='print the summary, do not write exercise_map.csv')
    p.add_argument('--show', choices=['high', 'medium', 'hevy', 'review', 'custom'],
                   action='append', help='list the rows of this kind')
    args = p.parse_args()

    with MOTRA_CSV.open(newline='', encoding='utf-8') as f:
        motra = {r['Full Exercise Name']: r for r in csv.DictReader(f)}
    existing = load_existing(MAP_CSV)
    out = {}

    for name, row in motra.items():
        if name in existing and not existing[name]['note'].startswith('auto:'):   # hand-checked row
            out[name] = existing[name]
            continue
        target, conf, note = match(name)
        # Same name = same exercise even if the apps file it under different muscles (Strong puts
        # deadlifts under Back). The check only guards synonym and equipment-fallback matches.
        if target and 'same name' not in note and muscles_conflict(row['Muscle Groups'], target):
            conf, note = 'review', f'{note}; muscle groups differ ({row["Muscle Groups"]} vs ' \
                                   f'{strong_library.get(target) or hevy_library.get(target)})'
        old = existing.get(name, {})   # a regenerated auto row keeps its test result if the target is unchanged
        out[name] = {'motra_name': name, 'target_name': target, 'confidence': conf, 'note': note,
                     'test_result': old.get('test_result', '') if old.get('target_name') == target else ''}
    for name, r in existing.items():   # hand rows for names that are not on Motra's website list
        out.setdefault(name, r)

    rows = sorted(out.values(), key=lambda r: r['motra_name'].lower())
    counts = Counter(r['confidence'] for r in rows)
    print(f'{len(rows)} rows ({len(motra)} Motra library names, '
          f'{len(rows) - len(motra)} hand rows outside it)')
    for conf in ('high', 'medium', 'hevy', 'review', 'custom'):
        print(f'  {conf:<7} {counts.get(conf, 0):>5}')
    hand = sum(not r['note'].startswith('auto:') for r in rows)
    print(f'  hand-checked rows: {hand}')
    for kind in args.show or []:
        print(f'\n-- {kind}')
        for r in rows:
            if r['confidence'] == kind:
                print(f'  {r["motra_name"]}  ->  {r["target_name"] or "-"}   [{r["note"]}]')

    if not args.dry_run:
        with MAP_CSV.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=MAP_HEADER, lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        print(f'\nwrote {MAP_CSV.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
