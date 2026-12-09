"""The Strong and Hevy exercise libraries, and what Hevy's import does with some names.

strong_library: Strong's built-in library {name: body part}, read from
exercise-master-lists/strong-exercises-list.csv (OCR of the Strong app's exercise picker,
2026-12-06). Map rows with confidence "high" or "medium" must target one of these names.

hevy_library: Hevy's built-in library {name: primary muscle}, read from
exercise-master-lists/hevy-exercises-list.csv (OCR of the Hevy app, 2026-12-06; custom
exercises excluded). Map rows with confidence "hevy" must target one of these names.
"""

import csv
from pathlib import Path

STRONG_LIBRARY_CSV = Path(__file__).parent / 'exercise-master-lists' / 'strong-exercises-list.csv'


def load_strong_library(path=STRONG_LIBRARY_CSV):
    """Return {exercise name: body part} from the Strong library CSV."""
    with open(path, newline='', encoding='utf-8') as f:
        return {r['name']: r['body_part'] for r in csv.DictReader(f)}


strong_library = load_strong_library()


HEVY_LIBRARY_CSV = Path(__file__).parent / 'exercise-master-lists' / 'hevy-exercises-list.csv'


def load_hevy_library(path=HEVY_LIBRARY_CSV):
    """Return {exercise name: primary muscle} from the Hevy library CSV."""
    with open(path, newline='', encoding='utf-8') as f:
        return {r['hevy_name']: r['hevy_muscle'] for r in csv.DictReader(f)}


hevy_library = load_hevy_library()


# Strong names Hevy recognised and renamed to its own on import (verified: Hevy export of the
# 2026-12-01 import, compared with tools/compare_hevy.py, and the map test of 2026-12-06,
# tools/compare_map_test.py). Strong name -> Hevy name.
hevy_renames = {
    'Back Extension': 'Back Extension (Hyperextension)',
    'Bent Over One Arm Row (Dumbbell)': 'Dumbbell Row',
    'Bulgarian Split Squat': 'Bulgarian Split Squat (Dumbbell)',
    'Chest Fly': 'Chest Fly (Machine)',
    'Clean (Barbell)': 'Clean',
    'Clean and Jerk (Barbell)': 'Clean and Jerk',
    'Concentration Curl (Dumbbell)': 'Concentration Curl',
    'Cycling (Indoor)': 'Spinning',
    'Elliptical Machine': 'Elliptical Trainer',
    'Face Pull (Cable)': 'Face Pull',
    'Front Raise (Plate)': 'Plate Front Raise',
    'Front Squat (Barbell)': 'Front Squat',
    'Goblet Squat (Kettlebell)': 'Kettlebell Goblet Squat',
    'Hack Squat': 'Hack Squat (Machine)',
    'Hack Squat (Barbell)': 'Hack Squat',
    'Hang Clean (Barbell)': 'Hang Clean',
    'Hang Snatch (Barbell)': 'Hang Snatch',
    'Hip Abductor (Machine)': 'Hip Abduction (Machine)',
    'Hip Adductor (Machine)': 'Hip Adduction (Machine)',
    'Incline Curl (Dumbbell)': 'Seated Incline Curl (Dumbbell)',
    'Incline Row (Dumbbell)': 'Chest Supported Incline Row (Dumbbell)',
    'Inverted Row (Bodyweight)': 'Inverted Row',
    'Jump Shrug (Barbell)': 'Jump Shrug',
    'Leg Press': 'Leg Press (Machine)',
    'Lunge (Bodyweight)': 'Lunge',
    'Overhead Squat (Barbell)': 'Overhead Squat',
    'Power Snatch (Barbell)': 'Power Snatch',
    'Rack Pull (Barbell)': 'Rack Pull',
    'Reverse Fly (Machine)': 'Rear Delt Reverse Fly (Machine)',
    'Rowing (Machine)': 'Rowing Machine',
    'Running (Treadmill)': 'Treadmill',
    'Russian Twist': 'Russian Twist (Bodyweight)',
    'Seated Calf Raise (Machine)': 'Seated Calf Raise',
    'Seated Overhead Press (Dumbbell)': 'Shoulder Press (Dumbbell)',   # round-trip probe 2026-12-09
    'Seated Row (Cable)': 'Seated Cable Row - V Grip (Cable)',
    'Shoulder Press (Machine)': 'Seated Shoulder Press (Machine)',
    'Snatch (Barbell)': 'Snatch',
    'Split Jerk (Barbell)': 'Split Jerk',
    'Step-up': 'Step Up',
    'Stiff Leg Deadlift (Barbell)': 'Straight Leg Deadlift',
    'Sumo Deadlift (Barbell)': 'Sumo Deadlift',
    'Toes To Bar': 'Toes to Bar',
    'Torso Rotation (Machine)': 'Torso Rotation',
    'Trap Bar Deadlift': 'Deadlift (Trap bar)',
    'Triceps Pushdown (Cable - Straight Bar)': 'Triceps Pushdown',
    'Zercher Squat (Barbell)': 'Zercher Squat',
}


# Renames that depend on the set: with a weight, Hevy picks its weighted variant (map test 2026-12-06).
hevy_weighted_renames = {'Crunch': 'Crunch (Weighted)', 'Push Up': 'Push Up (Weighted)', 'Sit Up': 'Sit Up (Weighted)'}

# Hevy's import maps these names to the wrong exercise (map test 2026-12-06). The map writes them
# under a custom name instead.
hevy_wrong_renames = {'Wrist Roller': 'Zercher Squat'}



# Writing a Hevy export back through Hevy's Strong import (hevy_converter.py).
# hevy name -> the Strong name Hevy renames to it. Writing the Strong name is the verified way to get
# that exercise: writing the Hevy name itself fails for "Hack Squat" (Hevy's barbell exercise), which the
# import turns into "Hack Squat (Machine)".
hevy_import_aliases = {hevy: strong for strong, hevy in hevy_renames.items()}


def import_name(hevy_name: str) -> tuple[str, str]:
    """(name to write, reason) so that Hevy's Strong import gives back the exercise named hevy_name.

    reason is '' when the name is written unchanged, 'alias' when the Strong name that Hevy renames
    to it is written, 'custom-clash' when Hevy would misread the name (Wrist Roller, Seated Overhead Press
    (Dumbbell), or a custom exercise named like a Strong exercise): it then gets a " (Custom)" suffix and becomes a custom
    exercise, as exercise_map.csv does for Wrist Roller."""
    if hevy_name in hevy_import_aliases:
        return hevy_import_aliases[hevy_name], 'alias'
    # A name Hevy always misreads cannot be written even for its own library exercise. A Hevy name that is
    # also a Strong name Hevy renames (and has no alias above) is merged into the other exercise.
    if hevy_name in hevy_wrong_renames or hevy_name in hevy_renames or (
            hevy_name not in hevy_library and hevy_name in hevy_weighted_renames):
        return f'{hevy_name} (Custom)', 'custom-clash'
    return hevy_name, ''
