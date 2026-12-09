# Motra to Hevy converter

Converts your workout history from the **Motra** app into a file you can import into **Hevy**. The file uses the **Strong** CSV layout, which Hevy can read. Other apps that read Strong files (such as FitNotes and Liftin) might work too, but this has not been tested.

> **Motra shuts down on 2027-03-31.** Export your data before then. Keep the original Motra file as your archive. This converter never changes it.

You don't need to know how to program. You will type a few short commands into a window called the *terminal*. Every command is spelled out below, so you can copy and paste them.

- [Quickstart](#quickstart): the shortest path to a converted file
- [User manual](#user-manual): the same steps in detail, with checks and fixes
- [Developer notes](docs/README-DEV.md): how it works inside, and tools for testing it
- [Hevy data access notes](docs/HEVY-DATA-ACCESS.md): what Hevy's import, API and web app can and cannot do

---

## Quickstart

You need about 15 minutes. Do each step once.

### 1. Install Python (once)

Download Python 3.10 or newer from <https://www.python.org/downloads/> and run the installer.

- **Windows:** on the first installer screen, tick **"Add python.exe to PATH"**, then click *Install Now*.
- **macOS:** open the downloaded `.pkg` file and click through the installer.

### 2. Open a terminal

- **Windows:** press the Windows key, type `PowerShell`, press Enter.
- **macOS:** press `Cmd` + `Space`, type `Terminal`, press Enter.

A window with a blinking cursor opens. You type commands there and press Enter to run them.

### 3. Install the helper tool `uv` (once)

Type the line for your system and press Enter:

| Windows | macOS |
|---|---|
| `python -m pip install uv` | `python3 -m pip install uv` |

This is the only command that differs between the two systems. Everything after this is identical.

### 4. Download this converter

On the project's GitHub page (<https://github.com/liawagner/Motra-to-Strong.csv-converter>) click the green **Code** button, then **Download ZIP**. Unzip it. You get a folder called `Motra-to-Strong.csv-converter-main` (or similar). Move it somewhere you can find, for example your Documents folder.

### 5. Point the terminal at that folder

In the terminal, type `cd ` (the letters c, d and a space), then **drag the unzipped folder into the terminal window** and press Enter. The terminal now works inside that folder.

### 6. Get your Motra file into the folder

*Set Motra to kilograms before exporting! Hevy expects kg and km.*

1. Export your workouts in Motra (see [Motra's help page](https://help.motra.com/en/articles/10057923-data-import-and-export)). You get a file like `Motra_Workouts_Export_2026-12-01.xlsx`.
2. Get that file onto your computer. Any way works: iCloud Drive, AirDrop, email it to yourself, a USB cable, Google Drive, Dropbox.
3. Put the `.xlsx` file in the `motra-source` folder inside the converter folder.

### 7. Convert

```sh
uv run converter.py motra-source/
```

The first run takes a little longer because it sets itself up. When it finishes you will see a short summary, and the result is here:

```
output/motra-converted-to-hevy.strong.csv
```

### 8. Import into Hevy

*Set Hevy to kilograms before importing! The file is written in kg and km.*

In the Hevy app: **Profile > Settings > Export & Import Data > Import Data > Import Strong CSV**, then pick that file. (Get the file to your phone the same way you got the Motra file onto your computer.)

Before you do this for real, read [Test first, import once](#test-first-import-once) below. Hevy lets you revert an import, but it is easier to get right with a small test first.

---

## User manual

All commands are typed in the terminal, inside the converter folder (steps 2 and 5 above). If you closed the terminal, open it again and repeat step 5.

Commands use `motra-source/` (the folder) and the converter picks the **newest** `.xlsx` in it. If you prefer, give the file name instead: `motra-source/Motra_Workouts_Export_2026-12-01.xlsx`.

### See what is in your Motra file

```sh
uv run converter.py motra-source/ --list
```

```
   #         rows  start                sets      dur  title
   1         1-38  2026-04-18 15:30:00    26       1h  Saturday Afternoon Workout
   2        39-62  2026-04-19 18:45:00    12       1h  Sunday Evening Workout
 ...
```

One line per workout. `rows` are the row numbers you would see when opening the file in Excel or Numbers.

### See how your exercises will be renamed

```sh
uv run converter.py motra-source/ --list-exercises
```

```
Motra exercise                             sets  confidence    Strong/Hevy name
-----------------------------------------  ----  ------------  ----------------
Arm Ergometer Cycle                           6  custom        (kept)
Back Extension (Hyperextension)              22  high          -> Back Extension
```

Motra and Strong name exercises differently ("Dumbbell Lateral Raise" vs. "Lateral Raise (Dumbbell)"), so the converter renames them using the table in `exercise_map.csv`. The columns tell you what happens to each exercise:

| confidence | what you get in Hevy |
|---|---|
| `high`, `medium` | The matching Strong/Hevy exercise. `medium` is a close variant. |
| `hevy` | The matching Hevy exercise. |
| `custom` | No match. The exercise keeps its Motra name and Hevy creates a **custom exercise** for it. That is fine. |
| `review` | Unsure. The Motra name is kept, with a warning. |

You can edit `exercise_map.csv` in Excel or Numbers if you disagree with a match. Change the `target_name` column and save the file **as CSV**. When in doubt, leave the `target_name` empty: a custom exercise is safer than a wrong match, which would merge two different exercises into one progress chart.

### Test first, import once

Hevy allows only **one import per account at a time**. You can undo (revert) an import in the app, so a small test costs nothing. Do this before the full import:

1. Pick a few workouts from the `--list` output (for example a strength workout, a cardio workout, and a longer one). Note a row number inside each. Convert only those:

   ```sh
   uv run converter.py motra-source/ --rows 1,39,100 -o output/test.strong.csv
   ```

   `--rows` takes single rows and ranges, separated by commas: `--rows 1-62,300-340`. A workout is always converted whole.

2. In Hevy, import `output/test.strong.csv` (**Profile > Settings > Export & Import Data > Import Data > Import Strong CSV**).
3. Look at the imported workouts. Check:
   - exercise names look right
   - durations are right, also for workouts over an hour
   - cardio shows time and distance (distance is in km)
   - assisted exercises (such as Machine Assisted Dip) show a positive assist weight
   - the workout notes contain Motra's summary (effort, calories, heart-rate zones)
4. If something is wrong, **revert the import in Hevy** (look for the revert/undo option for imports in the same Export & Import Data screen), fix `exercise_map.csv` or the options, and test again.
5. When the test looks right, revert it, then convert everything:

   ```sh
   uv run converter.py motra-source/ -o output/motra-converted-to-hevy.strong.csv
   ```

   Leaving out `-o ...` writes to that same file name anyway.

6. Import `output/motra-converted-to-hevy.strong.csv` into Hevy.

Set Hevy to **kilograms** before importing. The file is written in kg and km.

### Read the summary

After a conversion the converter prints a check:

```
  skipped 56 workouts with no sets (rows 110, 1200, ...)
  set counts: 167 of 167 workouts match Motra's Total Sets
  exercise names: 71 Strong names, 16 Hevy names, 40 kept as Motra names (custom in Hevy)
  111 workouts, 1417 sets written
  times: Motra local time (this computer: PST, UTC+0800) written as UTC
```

- **Skipped workouts with no sets** are activities Motra recorded from your Apple Watch (walks, sports) that have no logged sets. The Strong layout has one row per set, so they cannot be included. They are still in Apple Health.
- **set counts** should say all workouts match. If not, tell the person who gave you this tool.
- **times:** workout times are taken from the clock of the computer you run this on. If you exported in a different time zone than your computer is set to, add `--timezone` with the zone name, for example `--timezone Europe/Berlin`.

### Useful options

Add these to the end of the convert command.

| option | effect |
|---|---|
| `-o FILE` | name and place of the output file |
| `--rows 1-38,122` | convert only the workouts containing these rows |
| `--timezone NAME` | time zone of your Motra times, e.g. `Asia/Manila` |
| `--distance-unit m` | write distances in meters instead of kilometers |
| `--no-workout-notes` | leave the workout notes empty |
| `--keep-motra-names` | don't rename exercises at all: every exercise becomes a custom exercise in Hevy |
| `--strong-names-only` | only use Strong's exercise names, never Hevy-only ones |
| `--help` | show every option |

### If something goes wrong

| what you see | what to do |
|---|---|
| `python` or `pip` is "not found" / "not recognized" | Close and reopen the terminal. On Windows, rerun the Python installer, choose *Modify* and make sure "Add Python to environment variables" is ticked. |
| `uv` is "not found" | Close and reopen the terminal and try again. If it still fails, run step 3 again. |
| `error: no .xlsx files in motra-source/` | The Motra export is not inside the `motra-source` folder (step 6), or the terminal is not in the converter folder (step 5). |
| `warning: … exercise names not in exercise_map.csv` | Motra added a new exercise. It is imported as a custom exercise. You can add a row for it in `exercise_map.csv`. |
| Hevy shows an exercise twice or with no muscle groups | Custom exercises created by an import have no muscle or equipment. Fill them in on <https://hevy.com> or in the app. |

### What gets converted, and what doesn't

- Carried over: date and time, workout name, duration, exercises, sets, weight, reps, distance, time, notes, and a per-workout summary in the workout notes.
- Not carried over: rest times, muscle groups, and the duration of strength sets. Your original Motra file keeps them.
- Hevy only accepts one kind of value per set (weight and reps, *or* time, *or* distance and time). A few Motra sets mix these, such as carries with weight and distance. The converter reshapes them and puts the extra value into the set's note, so nothing is lost. [Developer notes](docs/README-DEV.md#how-motra-sets-are-reshaped) has the list.
- Hevy officially supports only files from the Strong app itself. This tool matches that layout and has been tested against real Hevy imports, but treat the first import as a test (see above).

### More

- [Developer notes](docs/README-DEV.md): exercise map testing, backing up a Hevy account, all options, tests.
- [Hevy data access notes](docs/HEVY-DATA-ACCESS.md)
