"""Run from VS Code or the terminal; no network needed after the first import."""
import argparse
import json
import sys
from pathlib import Path

from optimizer import solve
from playbook import render
from scrape_wiki import ROOT
from simulator import Model


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def run(config, deep=False):
    data = ROOT / 'data'
    catalog = load(data / 'tournament_and_levels.json')['levels']
    if 'level' in config:
        row = config['level']
    else:
        row = next((r for r in catalog if r['id'] == config['level_id']), None)
        if row is None:
            raise ValueError('Unknown level_id. Use --list to find the exact ID.')
    model = Model(config, row['scenario'], load(data/'buildings.json'), load(data/'production_chains.json'), load(data/'plants_and_resources.json'))
    events = solve(model, deep=deep, progress=lambda s: print(s, file=sys.stderr, flush=True))
    return render(row['name'], model, events)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', type=Path, default=ROOT/'current_tournament.json')
    p.add_argument('--deep', action='store_true', help='Allow 5 minutes instead of 60 seconds')
    p.add_argument('--list', nargs='?', const='', metavar='NAME', help='List matching level IDs')
    args = p.parse_args()
    if args.list is not None:
        rows = load(ROOT/'data/tournament_and_levels.json')['levels']
        for r in rows:
            if args.list.casefold() in r['name'].casefold():
                print(r['id'], '|', r['name'])
        return
    output = run(load(args.config), args.deep)
    path = ROOT/'latest_playbook.txt'
    path.write_text(output, encoding='utf8')
    print(output, end='')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        sys.exit(f'No new playbook written: {error}')
