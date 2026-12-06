"""Delete the files in the working folders: output/, hevy-export/ and motra-source/.

The folders themselves are kept. Lists what it will delete and asks before deleting.

  uv run --no-project python tools/clean.py                  # output/ only
  uv run --no-project python tools/clean.py --hevy-export    # also hevy-export/
  uv run --no-project python tools/clean.py --all            # also motra-source/ (asks twice)
  add --dry-run to only list the files, --yes to skip the questions (except the Motra archive)

motra-source/ holds the Motra export, your only archive once Motra shuts down (2027-03-31).
Keep a copy elsewhere before deleting it.
"""

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def contents(folder: Path) -> list[Path]:
    return sorted(folder.iterdir()) if folder.is_dir() else []


def confirm(question: str) -> bool:
    return input(f'{question} [y/N] ').strip().lower() in ('y', 'yes')


def main() -> int:
    p = argparse.ArgumentParser(description='Delete the files in the working folders (the folders are kept).')
    p.add_argument('--hevy-export', action='store_true', help='also delete hevy-export/')
    p.add_argument('--all', action='store_true', help='delete output/, hevy-export/ and motra-source/')
    p.add_argument('--dry-run', action='store_true', help='only list what would be deleted')
    p.add_argument('-y', '--yes', action='store_true',
                   help='do not ask (motra-source/ is still confirmed by typing DELETE)')
    args = p.parse_args()

    folders = ['output']
    if args.hevy_export or args.all:
        folders.append('hevy-export')
    if args.all:
        folders.append('motra-source')

    targets = {name: contents(ROOT / name) for name in folders}
    if not any(targets.values()):
        print('Nothing to delete.')
        return 0
    for name, items in targets.items():
        print(f'{name}/: {len(items)} item(s)')
        for item in items:
            print(f'  {item.name}{"/" if item.is_dir() else ""}')
    if args.dry_run:
        return 0

    if targets.get('motra-source'):
        print('\nmotra-source/ is your Motra archive. After 2027-03-31 it cannot be exported again.')
        if input('Type DELETE to delete it (anything else keeps it): ').strip() != 'DELETE':
            print('Keeping motra-source/.')
            del targets['motra-source']
    if not args.yes and not confirm(f'\nDelete the files listed in {", ".join(f"{n}/" for n in targets)}?'):
        print('Nothing deleted.')
        return 1

    for name, items in targets.items():
        for item in items:
            shutil.rmtree(item) if item.is_dir() else item.unlink()
        print(f'Emptied {name}/')
    return 0


if __name__ == '__main__':
    sys.exit(main())
