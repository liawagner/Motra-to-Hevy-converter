# Motra-to-Strong.csv-converter

Converts a workout export from the **Motra** app (`.xlsx`) into a **Strong**-format CSV, so the history can be imported into **Hevy** (or possibly other apps that read Strong exports, such as FitNotes and Liftin, but this has not been tested').

Motra shuts down on 2027-03-31. Export your data before then and keep the original `.xlsx` as your archive. This converter does not change it.

## Setup

You need Python 3.10 or newer and one library, `openpyxl`.

Run the script:

```sh
#  uv (no install step; uv reads the dependency from the script header)
uv run converter.py --help
```

## Get the Motra export

Request the export in Motra ([Motra help: data import and export](https://help.motra.com/en/articles/10057923-data-import-and-export)) and save it in `motra-source/`. That folder, `output/` and all `.xlsx` files are git-ignored, so your personal data is never committed.

## Workflow

### 1. See what is in the file

```sh
uv run converter.py motra-source/Motra_Workouts_Export_2026-12-01.xlsx --list
```

```
   #         rows  start                sets      dur  title
   1         1-38  2026-04-18 15:30:00    26       1h  Saturday Afternoon Workout
   2        39-62  2026-04-19 18:45:00    12       1h  Sunday Evening Workout
 ...
```

`rows` are the Excel row numbers of each workout block, as shown when you open the `.xlsx` in Excel or Numbers.

### 2. Review the exercise names

```sh
uv run converter.py motra-source/Motra_Workouts_Export_2026-12-01.xlsx --list-exercises
```

Motra writes the equipment first ("Dumbbell Lateral Raise"). Strong writes it last ("Lateral Raise (Dumbbell)"). [`exercise_map.csv`](exercise_map.csv) translates the names and is meant to be edited by you:

| column | meaning |
|---|---|
| `motra_name` | the name in the Motra export |
| `strong_name` | the Strong name to write (empty = keep the Motra name) |
| `confidence` | `high`, `medium` or `outside-list`: target is in `strong_exercises`, Strong's built-in library read from [strong-exercises-list.csv](exercise-master-lists/strong-exercises-list.csv) by [exerciseList.py](exerciseList.py) (`outside-list` is a legacy label for names that were once outside the old hand-made list; they are all in the library now) · `hevy`: a name from Hevy's own library (`hevy_exercises`, e.g. `Low Row (Suspension)`) · `keep`: use the Motra name as is |
| `note` | why |

Names that are kept become **custom exercises** in Hevy. Six Suspension Trainer exercises map to Hevy's `(Suspension)` exercises. The other TRX / Suspension Trainer exercises have no Hevy equivalent and are kept. A wrong match quietly merges two exercises into one progress chart, so when in doubt, keep.

If a newer Motra export contains new exercise names, add them to the map with:

```sh
uv run converter.py motra-source/<new export>.xlsx --init-map --force
```

Existing rows are kept, and new names are added with `confidence=review` for you to fill in.

### 3. Pilot with a few workouts

Pick a strength, a TRX and a cardio workout from `--list` and pass any row inside each one. A workout is always converted whole:

```sh
uv run converter.py motra-source/Motra_Workouts_Export_2026-12-01.xlsx \
    --rows 1,122,308 -o output/pilot.strong.csv
```

`--rows` takes single rows and ranges, comma-separated: `--rows 1-62,2756-2800`.

### 4. Import the pilot into Hevy and check it

In Hevy: **Profile > Settings > Export & Import Data > Import Data > Import Strong CSV**, then select `output/pilot.strong.csv`.

Hevy allows **only one import**, but an import can be reverted. To test, import, check, revert, then import the next version. Do the final import only when you are ready to switch completely.

Check:
- exercise names (mapped ones joined Hevy's library, kept ones became custom exercises)
- durations of workouts over one hour (written as `1h 15m`)
- cardio time (Elliptical, Treadmill) and distance (written in km)
- Machine Assisted Dip (Motra stores the assist as negative weight, e.g. `-25`)
- Workout Notes (summary of Motra's Effort, calories, TVL and heart-rate zones)

If something is wrong, adjust `exercise_map.csv` or the options, and revert the pilot import in Hevy before importing again.

### 5. Convert everything

```sh
uv run converter.py motra-source/Motra_Workouts_Export_2026-12-01.xlsx -o output/motra-converted-to-hevy.strong.csv
```

After writing, the converter prints a check:

```
  skipped 56 workouts with no sets (rows 110, 1200, ...)
  set counts: 167 of 167 workouts match Motra's Total Sets
  volume (info only): 94 of 167 workouts equal Motra TVL; Motra counts dumbbells per hand
  exercise names: 76 mapped to Strong names, 51 kept
  111 workouts, 1417 sets written
  times: Motra local time (this computer: PST, UTC+0800) written as UTC
```

### 6. Check what Hevy kept

Export from Hevy (**Profile > Settings > Export & Import Data > Export Workouts**). Save the file in `hevy-export/` (git-ignored) as `hevy-export-YYYY-MM-DD(01).csv`, where `(01)` counts the exports made that day: `(01)`, `(02)`, … Then compare the export with the CSV you imported:

```sh
uv run --no-project python tools/compare_hevy.py output/motra-converted-to-hevy.strong.csv "hevy-export/hevy-export-2026-12-05(01).csv"
```

It explains every set Hevy did not keep, flags anything it cannot explain, and lists the exercise names Hevy renamed to its own library names. Hevy allows one import per account, but an import can be reverted.

- **Workouts with no sets** are Apple Watch activities Motra recorded (walks, pickleball, "Functional Strength" with no sets logged). A Strong CSV has one row per set, so they cannot be included. They remain in Apple Health.
- **Volume** differs from Motra's TVL because Motra counts dumbbell exercises per hand and treats assisted weight differently. This is expected. `--verbose` lists the differences.

## Options

| option | effect |
|---|---|
| `-o, --output FILE` | output CSV (default `output/motra-converted-to-hevy.strong.csv`) |
| `--rows RANGES` | only workouts touching these Excel rows, e.g. `1-38,122` |
| `--list` | list workouts with row spans, then exit |
| `--list-exercises` | list Motra exercise names, set counts and mapping, then exit |
| `--map FILE` | exercise map (default `exercise_map.csv`) |
| `--init-map [--force]` | write the map from the workbook names, then exit |
| `--keep-motra-names` | ignore the map and keep all Motra names |
| `--strict` | fail if an exercise name is missing from the map |
| `--distance-unit km\|m` | unit of the Distance column (default `km`) |
| `--no-workout-notes` | leave Workout Notes empty |
| `--timezone NAME` | time zone of the Motra times, e.g. `Asia/Manila` (default: this computer's) |
| `-v, --verbose` | list per-workout volume differences |

## Column mapping

| Strong column | from Motra |
|---|---|
| Date | Workout Start, converted from local time to **UTC** (Hevy reads this column as UTC) |
| Workout Name | workout title |
| Duration | Total Duration (seconds), as `45m` / `1h 15m` |
| Exercise Name | Exercise, translated by `exercise_map.csv` |
| Set Order | counted per exercise within each workout |
| Weight | Weight (kgs), kept in kg (set Hevy to kg before importing); assistance written positive |
| Reps | Reps |
| Distance | Distance (m), converted to km (cardio only, see below) |
| Seconds | Time (seconds), for time-only sets |
| Notes | Note (Hevy keeps the first set's note as the exercise note) |
| Workout Notes | `Motra: Effort 6/10 · 458 kcal · TVL 6830 kg · HR Z1 35m 11s, …` |
| RPE | empty (Motra's Effort is per workout, not per set) |

Not carried over: Rest Time, Primary Muscle Groups, Workout End (Start plus Duration) and the duration of strength sets. Your original `.xlsx` keeps them.

### How Motra sets are reshaped

A real Strong export gives each set one type: weight and reps, time, or distance and time. Hevy **silently drops** any set that mixes them. This was measured on 2026-12-05 by importing and reconciling with `tools/compare_hevy.py`. The converter therefore reshapes Motra's sets:

| Motra set | Written as | Why |
|---|---|---|
| reps + set duration (e.g. `16 reps, 59.99 s`) | reps only, Seconds 0 | Hevy drops reps + seconds |
| carry: weight + distance (Farmer's Walk, Suitcase Carry) | weight × 1 rep, `Motra distance per set: 50 m` in the note | Hevy drops weight + distance, even for its own carry exercises |
| weight + time, no reps (Arm Ergometer level `1`) | time only, `Motra weight/level per set: 1` in the note | Hevy drops weight + seconds |
| negative weight (Machine Assisted Dip `-25`) | `Triceps Dip (Assisted)`, weight `25` | Hevy's assisted exercises take a positive assist weight |

The converter warns if any row of a kind Hevy drops remains. Normally there are none.

## Known limits

- Hevy officially supports only CSV files exported by the Strong app itself. This file follows the layout of a real Strong export, [workouts-sample.strong.csv](workouts-sample.strong.csv), and the tests check it against that export.
- The `outside-list` names in `exercise_map.csv` are all in the Strong library CSV. The 21 that Hevy recognised are recorded in `hevy_renames` in [exerciseList.py](exerciseList.py).
- Other apps that read Strong CSVs are untested. Some may expect Strong's other export layout (`;`-separated, `Weight (kg)`, `Duration (sec)`).

## Files

Output files end in `.strong.csv`, which marks them as Strong-compatible CSVs:

- `output/motra-converted-to-hevy.strong.csv`: the full conversion (default output)
- `output/pilot.strong.csv`: a few workouts for a test import
- `output/diagnostic.strong.csv`: synthetic test workouts from `tools/make_diagnostic.py`
- `hevy-export/hevy-export-YYYY-MM-DD(01).csv`: Hevy exports, for `tools/compare_hevy.py`

Source files:

- [converter.py](converter.py): the converter
- [exercise_map.csv](exercise_map.csv): Motra → Strong exercise names (edit this)
- [exerciseList.py](exerciseList.py): the reference lists of Strong and Hevy names
- [tools/compare_hevy.py](tools/compare_hevy.py): reconcile an imported CSV with a Hevy export
- [tools/make_diagnostic.py](tools/make_diagnostic.py): synthetic test workouts (`output/diagnostic.strong.csv`) for probing Hevy's import rules
- [plans/motra-to-strong-conversion-notes.md](plans/motra-to-strong-conversion-notes.md): background and analysis
- [workouts-sample.strong.csv](workouts-sample.strong.csv): a real Strong app export (1,903 sets), the format reference and test data. Source: [AlexandrosKyriakakis/StrongAppAnalytics](https://github.com/AlexandrosKyriakakis/StrongAppAnalytics/blob/main/Data/strong.csv), MIT license.
- [tests/test_strong_format.py](tests/test_strong_format.py): tests
- [tools/clean.py](tools/clean.py): empty the working folders

## Cleaning up

[tools/clean.py](tools/clean.py) deletes the files in the working folders and keeps the folders. It lists the files and asks before deleting:

```sh
uv run --no-project python tools/clean.py                 # output/ only (always regenerable)
uv run --no-project python tools/clean.py --hevy-export   # also hevy-export/
uv run --no-project python tools/clean.py --all           # also motra-source/
```

Add `--dry-run` to only list the files. `motra-source/` must also be confirmed by typing `DELETE`: it holds your Motra export, which cannot be requested again after Motra shuts down on 2027-03-31. Keep a copy elsewhere first.

## Tests

```sh
uv run --no-project --with openpyxl python -m unittest discover tests
```

The tests check the converter against the real Strong export: header, date and duration formats, quoting, and that none of its rows would be dropped by Hevy's rules. They also check the set reshaping rules. If your Motra export is in `motra-source/`, they convert it and check that no row of a kind Hevy drops remains.

## Hevy connector (Claude)

When Claude has the Hevy connector, it can read your Hevy account to check an import, without a CSV export. Descriptions marked *(inferred)* are based on the tool names only.

**Read**

| Tool | What it does |
|---|---|
| `get_user_preferences` | Account profile and units (username, kg/lbs, km/miles, Pro status) |
| `get_user_workouts` | Workouts with exercises and sets, page by page (up to 10 per page) |
| `get_user_exercise_history` | Every set of one exercise between two dates |
| `search_hevy_exercises` | Find exercises by name (library and custom), with ID, type and equipment |
| `get_user_routines` | *(inferred)* List your saved routines |
| `get_hevy_routine_folders` | *(inferred)* List your routine folders |

**Display**

| Tool | What it does |
|---|---|
| `render_hevy_workouts` | *(inferred)* Show workouts as a formatted view |
| `render_hevy_routine` | *(inferred)* Show a routine as a formatted view |
| `render_hevy_plan` | *(inferred)* Show a training plan as a formatted view |

**Write**

| Tool | What it does |
|---|---|
| `create_custom_exercise` | *(inferred)* Create a custom exercise |
| `create_hevy_routine` | *(inferred)* Create a routine |
| `update_hevy_routine` | *(inferred)* Change an existing routine |
| `create_hevy_routine_folder` | *(inferred)* Create a routine folder |
| `create_hevy_plan` | *(inferred)* Create a training plan |

The connector can't create, edit or delete workouts, and it can't import, export or revert a CSV. Those steps are done in the Hevy app.
