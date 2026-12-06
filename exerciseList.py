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

# Hevy library names. Map rows with confidence "hevy" must target one of these.
# Sources: Hevy app (equipment filter "Suspension"), Hevy exercise search, and the
# diagnostic import of 2026-12-05 (T7, T8: imported as library exercises, not custom).
hevy_exercises = ['Bicep Curl (Suspension)', 'Chest Fly (Suspension)', 'Dumbbell Step Up', 'Front Raise (Suspension)', 'Glute Bridge', 'Jack Knife (Suspension)', 'Low Row (Suspension)', 'Reverse Plank', 'Squat (Suspension)', 'Triceps Dip (Assisted)', 'Triceps Extension (Suspension)']

# Strong names Hevy recognised and renamed to its own on import (verified: Hevy export of the
# 2026-12-01 import, compared with tools/compare_hevy.py). Strong name -> Hevy name.
hevy_renames = {
    'Bent Over One Arm Row (Dumbbell)': 'Dumbbell Row',
    'Chest Fly': 'Chest Fly (Machine)',
    'Concentration Curl (Dumbbell)': 'Concentration Curl',
    'Cycling (Indoor)': 'Spinning',
    'Elliptical Machine': 'Elliptical Trainer',
    'Face Pull (Cable)': 'Face Pull',
    'Goblet Squat (Kettlebell)': 'Kettlebell Goblet Squat',
    'Hack Squat': 'Hack Squat (Machine)',
    'Hip Abductor (Machine)': 'Hip Abduction (Machine)',
    'Hip Adductor (Machine)': 'Hip Adduction (Machine)',
    'Incline Curl (Dumbbell)': 'Seated Incline Curl (Dumbbell)',
    'Incline Row (Dumbbell)': 'Chest Supported Incline Row (Dumbbell)',
    'Leg Press': 'Leg Press (Machine)',
    'Lunge (Bodyweight)': 'Lunge',
    'Rowing (Machine)': 'Rowing Machine',
    'Running (Treadmill)': 'Treadmill',
    'Seated Calf Raise (Machine)': 'Seated Calf Raise',
    'Seated Row (Cable)': 'Seated Cable Row - V Grip (Cable)',
    'Shoulder Press (Machine)': 'Seated Shoulder Press (Machine)',
    'Torso Rotation (Machine)': 'Torso Rotation',
    'Triceps Pushdown (Cable - Straight Bar)': 'Triceps Pushdown',
}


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
