"""Print a screenshot-to-config prompt. Does not upload images or overwrite files."""
import argparse
import json
from pathlib import Path

from scrape_wiki import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('screenshot', nargs='?', type=Path)
    args = parser.parse_args()
    if args.screenshot and not args.screenshot.is_file():
        parser.error('Screenshot does not exist')
    print('Attach the paused map screenshot, the objectives panel (including optional goals), and the build menu to an assistant you choose. Paste this prompt:\n')
    print('Read the visible facts only. Use the local data catalogs to find the exact level and variant IDs. Do not infer hidden tiles, pile contents, goal counts, future tile draws, or simulation timings. If evidence is missing, list the specific additional views needed instead of emitting a runnable config. Do not omit unsupported objectives.')
    print('For an archived map use the matching level_id. Below is an example of the SHAPE, not evidence about the screenshot:')
    print(json.dumps(json.loads((ROOT/'current_tournament.json').read_text()), indent=2))
    print('For a new map replace level_id with level: {name, scenario: {objectives, buildable_entries, initial_prefab_instances}}. Match the object fields in data/tournament_and_levels.json. Include all objectives. The supported objective shape is {"condition_name":"Have","comparison_name":"GreaterOrEqual","target":{"gameobject_id":BUILDING_ID},"NeededAmount":COUNT}. Use [{"gameobject_id":ID}] for the verified build menu and [{"gameobject_id":ID,"instance_count":COUNT}] for starting buildings. Use confirmed_stock for available counted items, keyed by RESOURCE ID, not prefab ID.')
    print('For placements, choose a visible origin and record its name at [0,0]; X increases east and Y south along tile axes, not screen pixels. Use the same camera rotation in play. Record landmarks as {"name":[x,y]}. Include only blueprint-preview-confirmed sites: {"building_id":ID,"xy":[x,y],"route_tiles":N}, where xy is the footprint corner with smallest X/Y and N is the counted walkable route from a common supply point. If unknown, omit that site. For a traced grid use the format in assumptions.md. Never use schematic label percentages as tile coordinates.')
    print('Resource goals use the same comparison and NeededAmount, with target.localization_key copied from the exact resource record. Use Have for stock at finish, Create for newly produced output. Do not translate consume, happiness or survival goals into stock goals.')


if __name__ == '__main__':
    main()
