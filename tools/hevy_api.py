"""Try out Hevy's public API (https://developers.hevy.com/docs). Needs Hevy Pro and an API key.

  uv run --no-project --env-file .env python tools/hevy_api.py demo
  uv run --no-project --env-file .env python tools/hevy_api.py search kitchen

demo    creates and changes a custom exercise, a workout (with an image), a routine folder and a
        routine, edits one existing workout, and probes what the API cannot do. Everything it creates
        has "Test" in its name; the API cannot delete, so remove those by hand. Running it again
        reuses the Test items instead of creating more.
search  looks for a word in workout titles, descriptions and exercise notes (the API has no search,
        so this downloads all workouts and searches here).

Rate limits (https://developers.hevy.com/rate-limits): 1,000 requests per 5 minutes per IP; per
account: routines 40 creates and 20 updates per 5 minutes, images 100 per day. A 429 has no
Retry-After header. The key is read from HEVY_API_KEY (put it in .env, which is git-ignored).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = 'https://api.hevyapp.com'
ROOT = Path(__file__).resolve().parent.parent
IMAGE = ROOT / 'exercise-images' / 'Archer Push-Up.jpg'
EXERCISE = 'Test Archer Push-Up (API)'
WORKOUT = 'Test Workout (API)'
FOLDER = 'Test Folder (API)'
ROUTINE = 'Test Routine (API)'
EDIT_MARK = '[Test: edited via API]'
PAUSE = 0.35   # seconds between requests


def call(method: str, path: str, body=None, raw: bytes | None = None, content_type: str | None = None):
    """Return (status, parsed JSON or text)."""
    headers = {'api-key': os.environ['HEVY_API_KEY'], 'User-Agent': 'hevy-api-test'}
    data = raw
    if body is not None:
        data, content_type = json.dumps(body).encode(), 'application/json'
    if content_type:
        headers['Content-Type'] = content_type
    time.sleep(PAUSE)
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, text = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode(errors='replace')
    if status == 429:
        sys.exit('rate limit reached (429): wait five minutes and run again')
    try:
        return status, json.loads(text)
    except json.JSONDecodeError:
        return status, text


def must(method: str, path: str, **kw):
    status, data = call(method, path, **kw)
    if status >= 300:
        sys.exit(f'{method} {path} failed with {status}: {data}')
    return data


def pages(path: str, key: str, size: int):
    """Every item of a paginated list."""
    page, count = 1, 1
    while page <= count:
        data = must('GET', f'{path}?page={page}&pageSize={size}')
        count = data.get('page_count', 1)
        yield from data.get(key, [])
        page += 1


def one(data, key: str) -> dict:
    """The object in a response such as {key: {...}}, {key: [{...}]} or {...}."""
    value = data.get(key, data) if isinstance(data, dict) else data
    return value[0] if isinstance(value, list) else value


def find(path: str, key: str, size: int, title: str) -> dict | None:
    return next((x for x in pages(path, key, size) if x['title'] == title), None)


def workout_body(w: dict, **changes) -> dict:
    """A PUT body from a GET response. PUT replaces the whole workout, so everything is sent back.
    GET does not report visibility, so is_private is set to true rather than left to a default."""
    set_keys = ('type', 'weight_kg', 'reps', 'distance_meters', 'duration_seconds', 'custom_metric', 'rpe')
    body = {
        'title': w['title'], 'description': w.get('description') or '', 'is_private': True,
        'start_time': w['start_time'], 'end_time': w['end_time'],
        'exercises': [{
            'exercise_template_id': e['exercise_template_id'], 'superset_id': e.get('superset_id'),
            'notes': e.get('notes') or None,
            'sets': [{k: s[k] for k in set_keys if s.get(k) is not None} for s in e['sets']],
        } for e in w['exercises']],
    }
    body.update(changes)
    return {'workout': body}


def contents(w: dict) -> list:
    return [(e['exercise_template_id'], e.get('notes'), [(s['weight_kg'], s['reps'], s['duration_seconds'],
             s['distance_meters']) for s in e['sets']]) for e in w['exercises']]


def step(title: str) -> None:
    print(f'\n== {title}')


def demo() -> None:
    user = must('GET', '/v1/user/info')['data']
    print(f'account: {user["username"]}, Pro: {user["is_pro"]}, '
          f'workouts: {must("GET", "/v1/workouts/count")["workout_count"]}')

    step('custom exercise: create')
    ex = find('/v1/exercise_templates', 'exercise_templates', 100, EXERCISE)
    if ex:
        print('reusing', ex['id'])
    else:
        data = must('POST', '/v1/exercise_templates', body={'exercise': {
            'title': EXERCISE, 'exercise_type': 'reps_only', 'equipment_category': 'none',
            'muscle_group': 'chest', 'other_muscles': ['triceps']}})
        print('response:', data)
        ex = find('/v1/exercise_templates', 'exercise_templates', 100, EXERCISE)
    print({k: ex[k] for k in ('id', 'type', 'primary_muscle_group', 'secondary_muscle_groups', 'equipment',
                              'is_custom', 'thumbnail_url')})

    step('custom exercise: change, delete, add an image (none of these are documented)')
    for method, path, kw in (
            ('PUT', f'/v1/exercise_templates/{ex["id"]}', {'body': {'exercise': {'title': EXERCISE + ' changed'}}}),
            ('PATCH', f'/v1/exercise_templates/{ex["id"]}', {'body': {'exercise': {'muscle_group': 'triceps'}}}),
            ('DELETE', f'/v1/exercise_templates/{ex["id"]}', {}),
            ('POST', f'/v1/exercise_templates/{ex["id"]}/images', {'raw': b'x', 'content_type': 'image/jpeg'})):
        print(f'{method:6} {path.replace(ex["id"], "{id}"):40} -> {call(method, path, **kw)[0]}')

    step('workout: create (private)')
    w = find('/v1/workouts', 'workouts', 10, WORKOUT)
    if w:
        print('reusing', w['id'])
    else:
        data = must('POST', '/v1/workouts', body={'workout': {
            'title': WORKOUT, 'description': 'Test workout created via the API. Safe to delete.',
            'start_time': '2026-12-07T08:00:00Z', 'end_time': '2026-12-07T08:20:00Z', 'is_private': True,
            'exercises': [{'exercise_template_id': ex['id'], 'notes': 'Test note: purpleelephant',
                           'sets': [{'type': 'warmup', 'reps': 5}, {'type': 'normal', 'reps': 10, 'rpe': 8}]}]}})
        w = one(data, 'workout')
        print('created', w['id'])

    step('workout: change (title, description, add a set)')
    w = one(must('GET', f'/v1/workouts/{w["id"]}'), 'workout')
    body = workout_body(w, description=f'Test workout, changed via the API on {time.strftime("%H:%M:%S")}')
    if len(body['workout']['exercises'][0]['sets']) < 3:
        body['workout']['exercises'][0]['sets'].append({'type': 'failure', 'reps': 6})
    must('PUT', f'/v1/workouts/{w["id"]}', body=body)
    w = one(must('GET', f'/v1/workouts/{w["id"]}'), 'workout')
    print(w['description'], '| sets:', [(s['type'], s['reps'], s['rpe']) for s in w['exercises'][0]['sets']])

    step('workout: upload an image (a workout holds up to 3 images or videos)')
    if w.get('media'):
        print('already has media:', len(w['media']))
    elif not IMAGE.is_file():
        print(f'skipped: {IMAGE} not found')
    else:
        status, data = call('POST', f'/v1/workouts/{w["id"]}/images', raw=IMAGE.read_bytes(),
                            content_type='image/jpeg')
        print(f'{IMAGE.name} ({IMAGE.stat().st_size // 1024} KB) -> {status}')
        w = one(must('GET', f'/v1/workouts/{w["id"]}'), 'workout')
        print('media:', [sorted(m) for m in w.get('media', [])] or data)

    step('workout: edit an existing (imported) workout')
    old = next(x for x in pages('/v1/workouts', 'workouts', 10) if x['title'] != WORKOUT)
    before = contents(old)
    if EDIT_MARK in (old.get('description') or ''):
        print(f'already marked: {old["title"]} {old["start_time"][:10]}')
    else:
        must('PUT', f'/v1/workouts/{old["id"]}',
             body=workout_body(old, description=f'{old.get("description") or ""}\n{EDIT_MARK}'.strip()))
        new = one(must('GET', f'/v1/workouts/{old["id"]}'), 'workout')
        print(f'marked: {old["title"]} {old["start_time"][:10]} | exercises and sets unchanged: '
              f'{contents(new) == before} | times unchanged: '
              f'{(new["start_time"], new["end_time"]) == (old["start_time"], old["end_time"])}')

    step('workout: delete (undocumented)')
    print('DELETE ->', call('DELETE', f'/v1/workouts/{w["id"]}')[0])

    step('exercise history of the test exercise')
    print(must('GET', f'/v1/exercise_history/{ex["id"]}'))

    step('routine folder and routine: create')
    folder = find('/v1/routine_folders', 'routine_folders', 10, FOLDER)
    if not folder:
        folder = one(must('POST', '/v1/routine_folders', body={'routine_folder': {'title': FOLDER}}),
                     'routine_folder')
    print('folder', folder['id'], folder['title'])
    exercises = [
        {'exercise_template_id': ex['id'], 'rest_seconds': 90, 'notes': 'Test routine note: bluegiraffe',
         'sets': [{'type': 'normal', 'reps': 10}, {'type': 'normal', 'rep_range': {'start': 8, 'end': 12}}]}]
    routine = find('/v1/routines', 'routines', 10, ROUTINE)
    if routine:
        print('reusing', routine['id'])
    else:
        routine = one(must('POST', '/v1/routines', body={'routine': {
            'title': ROUTINE, 'folder_id': folder['id'], 'notes': 'Test routine created via the API.',
            'exercises': exercises}}), 'routine')
        print('created', routine['id'])

    step('routine: change (notes, add an exercise)')
    exercises.append({'exercise_template_id': '37FCC2BB', 'rest_seconds': 60,          # Bicep Curl (Dumbbell)
                      'sets': [{'type': 'normal', 'weight_kg': 6, 'reps': 12}]})
    must('PUT', f'/v1/routines/{routine["id"]}', body={'routine': {
        'title': ROUTINE, 'notes': 'Test routine, changed via the API.', 'exercises': exercises}})
    routine = one(must('GET', f'/v1/routines/{routine["id"]}'), 'routine')
    print('routine notes returned:', 'notes' in routine, '|',
          [(e['title'], len(e['sets']), e.get('rest_seconds')) for e in routine['exercises']])
    print('DELETE ->', call('DELETE', f'/v1/routines/{routine["id"]}')[0])

    step('search: do query parameters filter anything?')
    for path, key in (('/v1/exercise_templates?pageSize=5&search=Archer', 'exercise_templates'),
                      ('/v1/workouts?pageSize=3&q=purpleelephant', 'workouts')):
        status, data = call('GET', path)
        print(f'{path} -> {status}, first titles: {[x["title"] for x in data.get(key, [])][:3]}')

    step('other')
    for path in ('/v1/body_measurements?page=1&pageSize=3', '/v1/search?query=Archer', '/v1/pinned_notes'):
        status, data = call('GET', path)
        print(f'GET {path} -> {status}')


def search(term: str) -> None:
    needle, seen, hits = term.lower(), 0, []
    for w in pages('/v1/workouts', 'workouts', 10):
        seen += 1
        where = [f'{label}: {text}' for label, text in
                 [('title', w['title']), ('description', w.get('description'))]
                 + [(f'note on {e["title"]}', e.get('notes')) for e in w['exercises']]
                 + [('exercise', e['title']) for e in w['exercises']]
                 if text and needle in text.lower()]
        if where:
            hits.append((w['start_time'][:10], w['title'], where))
    print(f'"{term}": found in {len(hits)} of {seen} workouts')
    for date, title, where in hits[:10]:
        print(f'  {date} {title}')
        for line in where[:3]:
            print(f'      {line.replace(chr(10), " / ")[:110]}')


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('demo', help='create and change Test items, probe the limits')
    sub.add_parser('search', help='search workout titles, descriptions and notes').add_argument('term')
    args = p.parse_args()
    if not os.environ.get('HEVY_API_KEY'):
        print('error: set HEVY_API_KEY (hevy.com > Settings > Developer)', file=sys.stderr)
        return 1
    demo() if args.command == 'demo' else search(args.term)
    return 0


if __name__ == '__main__':
    sys.exit(main())
