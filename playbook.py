"""Render event triggers rather than guessing wall-clock timestamps."""
from simulator import amounts


def location(xy, landmarks):
    if xy is None:
        return 'at an in-game approved site (no confirmed grid location)'
    text = f'at ({xy[0]}, {xy[1]})'
    if not landmarks:
        return text + ' (no confirmed landmark)'
    name, (x, y) = min(landmarks.items(), key=lambda item: (abs(xy[0]-item[1][0])+abs(xy[1]-item[1][1]), item[0]))
    dx, dy = xy[0]-x, xy[1]-y
    steps = [f'{abs(dx)} {"east" if dx > 0 else "west"}'] if dx else []
    if dy:
        steps.append(f'{abs(dy)} {"south" if dy > 0 else "north"}')
    return text + ('; ' + ', '.join(steps) + ' of ' + name if steps else '; at ' + name)


def render(title, model, events):
    lines = [title + ' | Conditional material playbook',
             'Trigger-based, not a timed speedrun. Keep food and essential jobs staffed.',
             'CONFIRM means supply not established by the model. If unavailable, stop and update the config.',
             'A production batch assumes reachable inputs, a valid source, labor and output space.', '']
    for i, e in enumerate(events, 1):
        if e.kind == 'confirm':
            text = f'CONFIRM access to {e.count} additional {model.names[e.key]} (resource ID {e.key}); do not proceed without it.'
        elif e.kind == 'build':
            cost = ', '.join(f'{n} {model.names[r]}' for r, n in model.cost(e.key).items()) or 'no listed materials'
            text = f'Place {model.buildings[e.key]["name"]} {location(e.xy, model.landmarks)}; reserve {cost}. Wait until built.'
        else:
            recipe = model.recipes[e.key][e.recipe]
            out = ', '.join(f'{n * e.count} {model.names[r]}' for r, n in amounts(recipe['outputs']).items())
            text = f'Check staffing at {model.buildings[e.key]["name"]}; if moving a worker, open the destination slot first. Set aside {out}. Pause once that much additional output is available; release only workers no longer needed.'
        trigger = 'start' if i == 1 else 'after previous condition'
        lines.append(f'[{i:02d} | {trigger}] PAUSE: {text}')
    checks = [f'{n} standing {model.buildings[b]["name"]}' for b,n in model.goals.items()]
    checks += [f'{n} {model.names[r]} in stock' for r,n in model.stock_goals.items()]
    checks += [f'{n} {model.names[r]} produced' for r,n in model.production_goals.items()]
    lines += ['', 'Finish check: ' + ', '.join(checks),
              'Verified: ledger replay only. Day, score, survival and optimality are not predicted.']
    return '\n'.join(lines) + '\n'
