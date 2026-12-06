"""Reference lists of Strong and Hevy exercise names used by exercise_map.csv.

strong_exercises is Strong's built-in library, read from exercise-master-lists/strong-exercises-list.csv
(OCR of the Strong app's exercise picker, 2026-12-06; columns name, body_part).
Map rows with confidence "high" or "medium" must target one of these names.

strong_extra_exercises_old is the hand-made list that predates the library CSV. Nothing
reads it any more; it is kept for reference only and can be deleted.
"""

import csv
from pathlib import Path

STRONG_LIBRARY_CSV = Path(__file__).parent / 'exercise-master-lists' / 'strong-exercises-list.csv'


def load_strong_library(path=STRONG_LIBRARY_CSV):
    """Return {exercise name: body part} from the Strong library CSV."""
    with open(path, newline='', encoding='utf-8') as f:
        return {r['name']: r['body_part'] for r in csv.DictReader(f)}


strong_library = load_strong_library()
strong_exercises = list(strong_library)

strong_extra_exercises_old = ['Cable Crunch', 'Concentration Curl (Dumbbell)', 'Deadlift (Dumbbell)', 'Elliptical Machine', 'Glute Kickback (Machine)', 'Goblet Squat (Kettlebell)', 'Hack Squat', 'Incline Curl (Dumbbell)', 'Lateral Raise (Cable)', 'Lateral Raise (Machine)', 'Lunge (Bodyweight)', 'Lying Leg Curl (Machine)', 'Overhead Press (Barbell)', 'Overhead Press (Smith Machine)', 'Preacher Curl (Dumbbell)', 'Preacher Curl (Machine)', 'Rowing (Machine)', 'Seated Calf Raise (Machine)', 'Shrug (Dumbbell)', 'Squat (Dumbbell)', 'Torso Rotation (Machine)', 'Triceps Extension (Cable)', 'Walking']

# Hevy's built-in library, read from exercise-master-lists/hevy-exercises-list.csv
# (OCR of the Hevy app's exercise picker, 2026-12-06; custom exercises excluded).
# Map rows with confidence "hevy" must target one of these names.
HEVY_LIBRARY_CSV = Path(__file__).parent / 'exercise-master-lists' / 'hevy-exercises-list.csv'


def load_hevy_library(path=HEVY_LIBRARY_CSV):
    """Return {exercise name: primary muscle} from the Hevy library CSV."""
    with open(path, newline='', encoding='utf-8') as f:
        return {r['hevy_name']: r['hevy_muscle'] for r in csv.DictReader(f)}


hevy_library = load_hevy_library()
hevy_exercises = list(hevy_library)

# The hand-made list that predates the library CSV (all of these are in it). Reference only.
hevy_exercises_old = ['Bicep Curl (Suspension)', 'Chest Fly (Suspension)', 'Dumbbell Step Up', 'Front Raise (Suspension)', 'Glute Bridge', 'Jack Knife (Suspension)', 'Low Row (Suspension)', 'Reverse Plank', 'Squat (Suspension)', 'Triceps Dip (Assisted)', 'Triceps Extension (Suspension)']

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


def list_strong_exercises(strong_filename):
    """Print the distinct exercise names of a Strong CSV export."""
    with open(strong_filename, newline='', encoding='utf-8') as strong_csv:
        names = sorted({row['Exercise Name'] for row in csv.DictReader(strong_csv)})
    print(names)
    return names


def list_motra_exercises(motra_filename):
    """Print the distinct exercise names of a Motra .xlsx export."""
    from converter import parse_motra
    names = sorted({s.exercise for w in parse_motra(motra_filename) for s in w.sets}, key=str.lower)
    print(names)
    return names
