"""Import factual records from the wiki's pinned source, without rendering HTML."""
import argparse
import json
import tarfile
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
REV = '1e888944a6c7149dfca55e7a244b34bfed183c6a'
REPO = 'kellan/outlanders2-wiki'


def pick(record, keys):
    return {k: record[k] for k in keys.split() if k in record}


def fetch():
    records = {}
    notices = {}
    with urlopen(f'https://codeload.github.com/{REPO}/tar.gz/{REV}', timeout=60) as response:
        with tarfile.open(fileobj=response, mode='r|gz') as archive:
            for member in archive:
                path = member.name.partition('/')[2]
                if not member.isfile():
                    continue
                if path in ('LICENSE', 'THIRD_PARTY_NOTICES.md'):
                    notices[path] = archive.extractfile(member).read()
                elif path.startswith('content/') and path.endswith('.json'):
                    records[path[8:-5]] = json.load(archive.extractfile(member))
    return records, notices


def extract(records):
    def group(name):
        return [v for k, v in sorted(records.items()) if k.startswith(name + '/')]

    buildings = group('buildings')
    dec = records['reference/decoded-mechanics']
    rules = records['reference/rules']
    world = records['reference/world']
    levels = []
    for row in group('scenarios') + group('challenges'):
        levels.append(dict(pick(row, 'id name category verification_status live_challenge'),
                           scenario=pick(row.get('scenario') or {}, 'asset_name header_population scoring objectives primary_objective_count optional_objective_count day_limit level_config buildable_entries initial_prefab_instances source_category')))
    datasets = {
        'buildings': {str(b['gameobject_id']): pick(b, 'name gameobject_id construction max_workers dimensions placement_rules workplace_config sleep_spots house_config gameplay') for b in buildings},
        'production_chains': {'recipes': {str(b['gameobject_id']): b['derived_recipes'] for b in buildings}, 'formulas': rules['formulas'], 'timing_model': dec['timing_model'], 'piles': dec['piles']},
        'plants_and_resources': {'growth': rules['growth'], **pick(dec, 'plants field_plants plant_spread seedlings'), 'resources': [pick(r, 'id name internal_name localization_key need_units consume_duration_override consumption_age_limits made_from') for r in group('resources')]},
        'mechanics': {**pick(dec, 'provenance needs concerns reproduction life_stages heat_sources eating salvage recycle_stock walking day_night_cycle workspot_effects level_events level_event_schedule social_spots houses food_rates tournament_boosts'), 'research': records['reference/research-findings'], 'needs_rules': rules['needs']},
        'tournament_and_levels': {'levels': levels, 'schematics': dec['level_maps'], 'rewards': world['tournament_rewards'], 'tournament': {'source': 'https://outlanders2wiki.com/tournament/', 'tiles_drawn_per_day': 3, 'tiles_played_per_day': 1, 'draw': 'semi-random, returned after selection; skipping earns currency', 'first_clear_reward': 3, 'first_optional_win_reward': 1, 'streak_days': 3, 'streak_reward': 1, 'leaderboard_tiebreak': None}},
        'sources': {'repository': f'https://github.com/{REPO}/tree/{REV}/content', 'website_build': '32 (257)', 'base_manifest': records['reference/manifest'], 'pages': ['https://outlanders2wiki.com/'+p+'/' for p in ('time','roads-and-walking','needs','eating','happiness','villagers','births','recycling','heat-cooling-water','tournament','challenges','levels')]},
    }
    datasets['mechanics']['observations'] = group('observations')
    datasets['sources']['version_history'] = records['history']
    return datasets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    records, notices = fetch()
    datasets = extract(records)
    dest = ROOT / 'data'
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        for key, data in datasets.items():
            (Path(temp) / (key + '.json')).write_text(json.dumps(data, separators=(',', ':')), encoding='utf8')
        for name, content in notices.items():
            (Path(temp) / name).write_bytes(content)
        for path in Path(temp).iterdir():
            path.replace(dest / path.name)
    print(f"Imported {len(datasets['buildings'])} definitions and {len(datasets['tournament_and_levels']['levels'])} levels at {REV[:10]}.")


if __name__ == '__main__':
    main()
