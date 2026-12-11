# Hevy data access: what can and cannot be done

Findings from moving Motra workout history into Hevy, as of **7 December 2026**. Hevy can change any of this at any time.

There are five ways in: the **Strong CSV import**, the **public API**, the **Claude connector**, the **web app driven by Claude in Chrome**, and the **iPhone app** (by hand, or driven by Claude through iPhone Mirroring).

In the tables, **yes** and **no** were observed or follow from the published specification. **not tried** means exactly that. The iPhone app was tested by Claude Desktop with computer use on 7 December 2026.

## Overview

| Task | Strong CSV import | API | Claude connector | Web via Claude in Chrome | iPhone app |
|---|---|---|---|---|---|
| Add many workouts at once | **yes** | yes, one request each | no | no | via import |
| Create one workout | yes (one-row file) | **yes** | no | no | **yes** |
| Edit an existing workout | no | **yes** | no | no | **yes** |
| Delete a workout | revert the whole import | no | no | no | **yes** |
| Read workouts | no | **yes** | **yes** | **yes** | **yes** |
| Export all workouts as CSV | no | no (read and write your own) | no | **yes** | **yes** |
| Export body measurements as CSV | no | no (read and write your own) | no | no | offered, not run |
| Import a CSV | – | no | no | **no** | **yes** (only here) |
| Create a custom exercise with muscles and equipment | no | **yes** | **yes** | **yes** | **yes** |
| Edit a custom exercise | no | no | no | **yes** | **yes** (not its type) |
| Add an image to a custom exercise | no | no | no | **yes** | **yes** |
| Delete a custom exercise | revert (imported ones) | no | no | **yes** | **yes** |
| Add an image to a workout | no | **yes** | no | no | offered, not tried |
| Create or change routines | no | **yes** | **yes** | **yes** | **yes** |
| Delete a routine or folder | no | no | no | **yes** | **yes** |
| Body measurements | no | **yes** (no delete) | no | no page found | **yes**, including delete |
| Search exercises by name | no | no | **yes** | **yes** | **yes** |
| Search the text of notes | no | no (download and search yourself) | no | no (no workout search) | **no** |

In short: **bulk history goes in through the app's CSV import, corrections go through the API or the app, and only the app can delete a workout.**

## 1. Strong CSV import

In the app: **Profile > Settings > Export & Import Data**. Hevy officially supports only files exported by Strong itself; [converter.py](../converter.py) writes the same layout.

### Rules of the import

| Rule | Detail |
|---|---|
| One import at a time | **Revert import** removes it, and you can import again |
| Revert is complete | removes the imported workouts and the custom exercises the import created |
| At most 300 custom exercises per file | larger files are rejected |
| No feedback | Hevy does not report what it matched, renamed or dropped; export afterwards and compare |
| Date column is read as UTC | the app then shows local time |

### Exercise names

| Name in the file | What Hevy does |
|---|---|
| in Hevy's library | uses the library exercise |
| a known Strong name | often swaps in its own, e.g. `Cycling (Indoor)` → `Spinning` (45 recorded in [exerciseList.py](../exerciseList.py)) |
| `Crunch`, `Push Up`, `Sit Up` with a weight | uses the `(Weighted)` variant |
| `Wrist Roller` | wrongly becomes `Zercher Squat` |
| anything else | creates a custom exercise: muscle "Other", no equipment, no image; the tracking type follows the set values |
| same name as a custom exercise you already have | creates a **second** one; the existing one is not reused |

### Sets and fields

| In the file | Result |
|---|---|
| weight and reps, time only, or distance and time | kept |
| reps **and** seconds | set silently dropped |
| weight **and** distance (carries) | set silently dropped |
| weight **and** seconds, no reps | set silently dropped |
| weight on a bodyweight exercise | exercise kept, weight lost |
| negative weight (assistance) | write it positive and use an assisted exercise |
| set notes | only the first set's note per exercise is kept |
| `W` / `D` / `F` in Set Order | kept as warm-up, drop and failure set (probe 2026-12-09) |
| RPE column | kept (6, 7.5 and 10 came back) |
| weights, distances | exported rounded to 0.01 kg and 0.01 km, so finer values do not come back |
| same exercise twice in a row | one block; the second block's note is lost (another exercise in between keeps them apart) |
| times | exported in the phone's local time, to the minute; seconds are cut off |
| names | `Hack Squat` becomes `Hack Squat (Machine)`; `Seated Overhead Press (Dumbbell)` becomes `Shoulder Press (Dumbbell)`; 437 of 451 library names come back unchanged (12 activities such as `Walking` need time or distance values, not reps) |
| workout notes | kept as the workout description |
| muscles, equipment, images | no columns for them |

The converter handles the set rules; see "How Motra sets are reshaped" in the [README](../README.md).

### Export

Both the app (**Profile > gear > Export & Import Data**) and the website (**Settings > Export Data**) export; only the app imports. The app also exports body measurements. An export can't be imported back into Hevy.

One row per set: `title, start_time, end_time, description, exercise_title, superset_id, exercise_notes, set_index, set_type, weight_kg, reps, distance_km, duration_seconds, rpe`. The two exports differ:

| | Phone app | Website (`workouts.csv`) |
|---|---|---|
| Date format | `7 Dec 2026, 16:00` | `Dec 7, 2026, 4:00 PM` |
| Line breaks in notes | literal `\n` | real line breaks |
| Works with [tools/compare_hevy.py](../tools/compare_hevy.py) | **yes** | **no** (it expects the app's date format) |

## 2. Public API

Needs **Hevy Pro** and an API key. Documentation: [developers.hevy.com/docs](https://developers.hevy.com/docs). Try it with [tools/hevy_api.py](../tools/hevy_api.py), with the key in `.env` (git-ignored):

```sh
uv run --no-project --env-file .env python tools/hevy_api.py demo
uv run --no-project --env-file .env python tools/hevy_api.py search kitchen
```

### Endpoints

| Data | Read | Create | Update | Delete |
|---|---|---|---|---|
| Workouts | yes | yes | yes | **no** |
| Workout images | with the workout | yes | no | **no** |
| Custom exercise templates | yes | yes | **no** | **no** |
| Routines | yes | yes | yes | **no** |
| Routine folders | yes | yes | **no** | **no** |
| Exercise history | yes | – | – | – |
| Body measurements and progress picture | yes | yes | yes | **no** |
| User info, workout count | yes | – | – | – |
| Feed of workout changes | yes | – | – | – |

### Behaviour worth knowing

| Topic | Detail |
|---|---|
| Updating a workout | `PUT` replaces the whole workout, so send everything back |
| Visibility | reading a workout does not return `is_private`; set it on every update |
| Swapping an exercise | change `exercise_template_id` in the update; sets, note and image are kept |
| Images | JPEG, PNG or WebP; up to 3 images or videos per workout; none for exercises |
| Routine notes | accepted when writing, not returned when reading |
| Search | no search endpoint; extra query parameters are ignored |
| Routine notes in Hevy | a routine-level note is not shown on the website either; notes on exercises are |
| Body measurements | one entry per date (a second create returns `409`); an update overwrites all fields |
| Not in the specification | "pinned notes" appears in the rate limits but the address returns `404`. Webhooks are mentioned on the developer site; not tried, because they need a web server to receive them |

### Rate limits

| Limit | Applies to |
|---|---|
| 1,000 requests per 5 minutes | every request, per IP address |
| 1,000 per 24 hours | creating workouts |
| 40 per 5 minutes | creating routines |
| 20 per 5 minutes | updating routines; creating folders |
| 100 per 24 hours | image uploads |

Over a limit the API answers `429` with no `Retry-After` header. Current values: [developers.hevy.com/rate-limits](https://developers.hevy.com/rate-limits).

## 3. Claude connector

The Hevy connector in Claude. No API key to handle.

| Tool | What it does | Result |
|---|---|---|
| `get_user_preferences` | profile and units | works |
| `get_user_workouts` | workouts with sets, up to 10 per page | works |
| `get_user_exercise_history` | all sets of one exercise between two dates | works |
| `search_hevy_exercises` | find library and custom exercises by name | works |
| `create_custom_exercise` | name, tracking type, muscles, equipment | works |
| `get_user_routines`, `get_hevy_routine_folders` | list routines and folders | works |
| `create_hevy_routine`, `create_hevy_routine_folder` | create | works |
| `update_hevy_routine` | change a routine | works, but see below |
| `create_hevy_plan` | creates a folder with several routines | works |
| `render_hevy_workouts`, `render_hevy_routine`, `render_hevy_plan` | previews shown as a widget | run, but VS Code does not draw the widget |

| Limit | Detail |
|---|---|
| Updating a routine | without the folder in the request, the routine is moved **out of its folder** |
| No workout changes | cannot create, edit or delete workouts |
| No exercise changes | cannot edit or delete an exercise, or add an image |
| No deleting | nothing can be deleted |
| No import or export | CSV import and revert are done in the app |
| Search matches names only | a word from a note returns unrelated exercises |
| Free accounts | the tool description states a limit of 7 custom exercises |

### Copying Motra routines to Hevy (2026-12-11)

Four Motra templates were copied into Hevy with the Motra and Hevy connectors, in one plan (folder "S-Tier Upper/Lower (from Motra)").

| Topic | What happened |
|---|---|
| Rest time | Motra stores rest per set, Hevy per exercise. The first Motra set's rest was used |
| Carries | weight + distance in metres, which a routine accepts (the CSV import does not) |
| Cardio | duration only. Motra's templates hold no distance |
| Substituted exercises | the exercise note says `Motra: <original name>` |
| Routine notes | Motra template descriptions ("MONDAY usually") were saved as routine notes, although `get_user_routines` does not return them |
| Duplicate save | the plan was saved twice. The second folder had empty sets and was deleted in the app |
| Motra connector | can create and update templates but cannot log a workout. Hevy workouts can go back to Motra only as templates |

## 4. Web app with Claude in Chrome

Claude operates [hevy.com](https://hevy.com) in your own Chrome, using your signed-in session. It needs the Claude in Chrome extension, connected to the Claude Desktop app or to Claude Code.

| Area | Works | Not possible on the website |
|---|---|---|
| Exercises | create (with image), edit, delete; view statistics and history | – |
| Routines | create, edit, duplicate, copy link, delete | routine-level notes |
| Folders | create, rename, delete (routines in a deleted folder are **kept**) | – |
| Workouts | view, with images, notes and sets | create, edit, delete, add an image |
| Data | export all workouts to CSV | import, revert |
| Trainer | – | mobile app only |
| Search | users and exercises | workouts and notes |

| Practical note | Detail |
|---|---|
| Deleting an exercise | workouts that used it keep its name, sets and notes |
| Images | Claude can upload a file from the project folder; Hevy then asks you to crop it |
| Slow | each dropdown needs opening, scrolling and clicking; fine for a few exercises, tedious for dozens |
| Dropdowns | typing does not filter the list |
| Escape key | closes the whole edit dialog without saving |
| Visibility | workouts marked "Only you" are private; the others follow your profile setting |
| Getting exercise images | Claude in Chrome (from the Desktop app) saved images from the Motra website to disk |

## 5. iPhone app

| Task | Where in the app | Notes |
|---|---|---|
| Custom exercise | Profile > Exercises > Create; exercise "…" > Edit or Delete | the exercise type cannot be changed afterwards. "Reps only" is called **Bodyweight Reps** |
| Workout | Workout tab > Start Empty Workout; feed "…" > Edit or Delete Workout | visibility "Only me" can be chosen when saving |
| Workout photo | "Add a photo / video" on the save and edit screens | not tapped |
| Routine | Workout tab; routine "…" > Edit or Delete | no "move to folder" in the routine menu, and dragging did not work |
| Folder | folder-plus icon, shown once a routine exists; folder "…" > Add New Routine | an empty folder is deleted without asking |
| Body measurements | Profile > Measures | choose **All time**: the default "Last 3 months" hides older entries. Delete by swiping a history row left; its progress picture goes too |
| Export and import | Profile > gear > Export & Import Data | Export Workouts, Export Measurements, Import (Strong only, one import), Revert Data Import |
| Search | exercise search; Home search finds people | no search of workouts or notes (home, exercises, calendar and workout list checked) |

### Driving it with Claude Desktop

Computer use on the **iPhone Mirroring** window, nothing extra installed. All eight test tasks worked.

| Practical note | Detail |
|---|---|
| Full-screen control needed | background scrolling and swiping do not reach the mirrored app |
| Scrolling | needed very large scroll amounts on some screens |
| Typing | sometimes adds a stray first "a" and opens an accent popup; check every typed name |
| Mis-taps | screens that are still animating can catch a tap in the wrong place |
| Reach | the whole phone is visible to the agent; set limits in the prompt and watch |

### The `hevy-iphone-control` skill

A Claude Desktop skill that operates the app this way: `/hevy-iphone-control <what to do in Hevy>`. It holds the menu paths and typing quirks, asks before every deletion (including **Revert Data Import**), and presses Export, Import or Revert only when the request says so. It needs computer use, so it does not run from Claude Code in VS Code. It is kept in Claude Desktop, not in this repository.

### Import and export test round

| Step | Who | What |
|---|---|---|
| 1 | Claude Code | build the files: `uv run --no-project --with openpyxl python tools/make_map_test.py` |
| 2 | you | copy `output/maptest-*.strong.csv` (and the full conversion) to an iCloud Drive folder `HevyTest` |
| 3 | Claude Desktop | with the skill, for each file: import, export to `HevyTest` as `workout_data-NN.csv`, revert |
| 4 | you or Claude Code | copy the exports from `HevyTest` to `hevy-export/` |
| 5 | Claude Code | compare: `uv run --no-project python tools/compare_map_test.py hevy-export/workout_data-0*.csv` |

Expected workouts after each import: 12 for batch 01, 5 for batches 02 to 07, 111 for the full conversion; 0 after each revert.

## Recipe: moving a history with proper custom exercises

| Step | Tool | Status |
|---|---|---|
| 1. Convert and import the history | converter + CSV import | tested |
| 2. Create each custom exercise with muscles and equipment | API or connector | creating is tested |
| 3. Point the workouts at those exercises | API: [tools/repoint_custom.py](../tools/repoint_custom.py) | swapping in one workout is tested; the script's dry run is tested, a bulk run is not |
| 4. Delete the blank duplicates left by the import | app, or web with Claude | deleting is tested |
| 5. Add images | app by hand, or web with Claude | tested |

Editing each imported custom exercise directly (web or app) is the alternative to steps 2–4, and keeps one exercise instead of two. Claude can do this on the website, including the image.

After step 3, note that **Revert import** also removes workouts edited through the API (seen 7 December 2026: the account was reverted and the workout edited via the API, "[Test: edited via API]", was gone too).
