"""Deterministic material ledger. A transition is a completed event, not a game tick."""
from collections import Counter
from dataclasses import dataclass, field
from math import ceil


@dataclass(frozen=True)
class Event:
    kind: str
    key: int
    count: int = 1
    recipe: int = -1
    xy: tuple | None = None


def amounts(rows):
    result = Counter()
    for row in rows:
        result[row['resource_id']] += row['count']
    return result


@dataclass
class Ledger:
    stock: Counter
    standing: Counter
    occupied: set = field(default_factory=set)

    def advance(self, event, model):
        state = Ledger(self.stock.copy(), self.standing.copy(), self.occupied.copy())
        b, n = event.key, event.count
        if n < 1:
            raise ValueError('Event count must be positive')
        if event.kind == 'confirm':
            state.stock[b] += n
            return state
        if b not in model.available:
            raise ValueError(f'Unavailable building: {b}')
        if event.kind == 'build':
            if n != 1 or b not in model.buildable:
                raise ValueError('Invalid blueprint')
            costs = model.cost(b)
            if event.xy is not None:
                cells = model.footprint(b, event.xy)
                if cells & state.occupied or event.xy not in model.sites.get(b, {}):
                    raise ValueError('Unavailable footprint')
                state.occupied.update(cells)
            state.standing[b] += 1
        elif event.kind == 'produce':
            if not state.standing[b]:
                raise ValueError('Missing workplace')
            recipe = model.recipes[b][event.recipe]
            costs = amounts(recipe['inputs'])
        else:
            raise ValueError(f'Unexpected event: {event.kind}')
        for resource, qty in costs.items():
            if state.stock[resource] < qty * n:
                raise ValueError(f'Insufficient {model.names[resource]}')
            state.stock[resource] -= qty * n
        if event.kind == 'produce':
            for resource, qty in amounts(recipe['outputs']).items():
                state.stock[resource] += qty * n
        return state


class Model:
    def __init__(self, config, level, buildings, chains, resources):
        self.buildings = {int(k): v for k, v in buildings.items()}
        self.names = {r['id']: r['name'] for r in resources['resources']}
        self.recipes = {int(k): v for k, v in chains['recipes'].items()}
        self.units = chains['timing_model']['constants']['units_per_square']['value']
        self.buildable = {r['gameobject_id'] for r in level['buildable_entries']} & self.buildings.keys()
        initial = Counter()
        for r in level['initial_prefab_instances']:
            if r['gameobject_id'] in self.buildings:
                initial[r['gameobject_id']] += r['instance_count']
        self.available = self.buildable | initial.keys()
        stock = Counter()
        for key, qty in config.get('confirmed_stock', {}).items():
            if int(key) not in self.names or type(qty) is not int or qty < 0:
                raise ValueError(f'Invalid confirmed stock: {key}: {qty}')
            stock[int(key)] = qty
        self.initial = Ledger(stock, initial)
        self.sites = {}
        self.landmarks = {k: point(xy) for k, xy in config.get('landmarks', {}).items()}
        for row in config.get('confirmed_sites', []):
            b, xy, distance = int(row['building_id']), point(row['xy']), row['route_tiles']
            if b not in self.buildable or type(distance) is not int or distance < 0:
                raise ValueError('Invalid confirmed site or route length')
            self.sites.setdefault(b, {})[xy] = distance
        self.goals = Counter()
        goals = config.get('objectives', level['objectives'])
        if not goals:
            raise ValueError('No objectives present')
        for goal in goals:
            target = (goal.get('target') or {}).get('gameobject_id')
            if (goal.get('condition_name'), goal.get('comparison_name')) != ('Have', 'GreaterOrEqual') or target not in self.available:
                raise ValueError(f'Unsupported objective (not skipped): {goal}')
            qty = goal['NeededAmount']
            if type(qty) is not int or qty <= 0:
                raise ValueError('Invalid standing-building goal count')
            self.goals[target] = max(self.goals[target], qty)

    def cost(self, b):
        construction = self.buildings[b]['construction']
        if not construction or 'material_inputs' not in construction:
            raise ValueError(f'Unknown construction costs for {self.buildings[b]["name"]}')
        return amounts(construction['material_inputs'])

    def footprint(self, b, xy):
        dims = self.buildings[b]['dimensions']
        return {(xy[0] + x, xy[1] + y) for x in range(ceil(dims['x'] / self.units))
                for y in range(ceil(dims['z'] / self.units))}


def point(value):
    if not isinstance(value, list) or len(value) != 2 or any(type(n) is not int for n in value):
        raise ValueError(f'Expected [integer X, integer Y], got {value}')
    return tuple(value)
