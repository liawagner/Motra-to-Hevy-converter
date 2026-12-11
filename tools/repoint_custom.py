"""Point imported workouts at the custom exercises you made by hand in Hevy.

  uv run --no-project --env-file .env python tools/repoint_custom.py            # dry run
  uv run --no-project --env-file .env python tools/repoint_custom.py --limit 1 --apply
  uv run --no-project --env-file .env python tools/repoint_custom.py --apply

Hevy's CSV import does not reuse a custom exercise that already exists with the same name. It
creates a blank copy (muscle "Other", no equipment, no image). This script goes through every
workout, finds exercises whose title is in TARGETS but whose template is not the one you made, and
re-points them with a PUT. Afterwards, delete the blank copies in the app.

Run it only after the FINAL import: reverting an import also deletes the workouts edited here
(seen 2026-12-07). The API cannot read a workout's visibility, so workouts are written as private
unless --public is given. See docs/HEVY-DATA-ACCESS.md, "Recipe: moving a history with proper
custom exercises", step 3.
"""

from __future__ import annotations

import argparse
import os
import sys

from hevy_api import must, pages, workout_body

# Name written by the converter (exercise_map.csv) -> id of the custom exercise made by hand.
# Rename the hand-made exercises in Hevy to these names too. Matching is by title; the id tells
# the blank import copy from the one made by hand.
TARGETS = {
    'Internal Shoulder Rotation (Cable)': '2452ebf9-5d08-426b-87f8-808c50c92d26',
    'External Shoulder Rotation (Cable)': 'b78e8d1e-34ef-4add-a553-10b921a026ba',
    'Seated Single Leg Curl (Machine)': '19f34b36-88b2-41e8-9a98-3f648802b58b',
    'Standing Russian Twist (Cable)': '7772214e-797b-4f96-96d4-cac2e42ea901',
    'Single Leg Extension (Machine)': 'e5a67077-e104-42d4-91ae-f91847dba41b',
}


def repoint(w: dict) -> list[tuple[str, str]]:
    """Swap template ids in place; return (title, old id) for each exercise changed."""
    changed = []
    for e in w['exercises']:
        target = TARGETS.get(e['title'])
        if target and e['exercise_template_id'] != target:
            changed.append((e['title'], e['exercise_template_id']))
            e['exercise_template_id'] = target
    return changed


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--apply', action='store_true', help='write the changes (default: dry run)')
    p.add_argument('--limit', type=int, default=0, help='change at most this many workouts')
    p.add_argument('--public', action='store_true', help='write workouts as public (default private)')
    args = p.parse_args()
    if not os.environ.get('HEVY_API_KEY'):
        print('error: set HEVY_API_KEY (hevy.com > Settings > Developer)', file=sys.stderr)
        return 1

    seen = done = 0
    copies: dict[str, set[str]] = {}
    for w in pages('/v1/workouts', 'workouts', 10):
        seen += 1
        changed = repoint(w)
        if not changed:
            continue
        for title, old in changed:
            copies.setdefault(title, set()).add(old)
        print(f'{w["start_time"][:10]}  {w["title"]}: ' + ', '.join(t for t, _ in changed))
        if args.apply:
            must('PUT', f'/v1/workouts/{w["id"]}', body=workout_body(w, is_private=not args.public))
        done += 1
        if args.limit and done >= args.limit:
            break

    verb = 'changed' if args.apply else 'would change'
    print(f'\n{seen} workouts read, {done} {verb}')
    for title, ids in sorted(copies.items()):
        print(f'  blank copy to delete afterwards: {title} ({", ".join(sorted(ids))})')
    if done and not args.apply:
        print('dry run: add --apply to write (try --limit 1 first)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
