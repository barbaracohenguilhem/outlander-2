"""Deterministic material ledger. A transition is a completed event, not a game tick."""
from collections import Counter
from dataclasses import dataclass, field
from heapq import heappop, heappush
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
    produced: Counter = field(default_factory=Counter)

    def advance(self, event, model):
        state = Ledger(self.stock.copy(), self.standing.copy(), self.occupied.copy(), self.produced.copy())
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
                state.produced[resource] += qty * n
        return state


class Model:
    def __init__(self, config, level, buildings, chains, resources):
        self.buildings = {int(k): v for k, v in buildings.items()}
        self.names = {r['id']: r['name'] for r in resources['resources']}
        self.recipes = {int(k): v for k, v in chains['recipes'].items()}
        for b, definition in self.buildings.items():
            verified = (definition.get('gameplay') or {}).get('recipe_per_cycle', {})
            if verified.get('status') == 'confirmed':
                self.recipes[b] = ([dict(verified, outputs=[out]) for out in verified['outputs']]
                                   if verified.get('choice') == 'one' else [verified])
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
        self.grid = config.get('grid', [])
        if self.grid and (not isinstance(self.grid, list) or not all(isinstance(row, str) and len(row) == len(self.grid[0]) and set(row) <= set('.rs#~TBO?') for row in self.grid)):
            raise ValueError('Expected a rectangular grid; see assumptions.md for the legend')
        self.routes = {}
        self.weights = {'.': 1, 'r': chains['timing_model']['constants']['surface_road']['value'],
                        's': chains['timing_model']['constants']['surface_stone_road']['value']}
        self.landmarks = {k: point(xy) for k, xy in config.get('landmarks', {}).items()}
        for row in config.get('confirmed_sites', []):
            b, xy = int(row['building_id']), point(row['xy'])
            if b not in self.buildable:
                raise ValueError('Site specifies unavailable building')
            if self.grid:
                if any(self.tile(cell) != '.' for cell in self.footprint(b, xy)):
                    raise ValueError(f'Footprint at {xy} is not on confirmed clear ground')
                start, end = point(row['route_from']), point(row['entrance'])
                if not any((end[0]+dx, end[1]+dy) in self.footprint(b, xy) for dx, dy in DIRECTIONS) or end in self.footprint(b, xy):
                    raise ValueError('Entrance must be alongside the prospective building')
                self.routes[b, xy] = start, end
                distance = 0
            else:
                distance = row['route_tiles']
                if type(distance) is not int or distance < 0:
                    raise ValueError('Invalid route length')
            self.sites.setdefault(b, {})[xy] = distance
        self.goals = Counter()
        self.stock_goals = Counter()
        self.production_goals = Counter()
        goals = config.get('objectives', level['objectives'])
        if not goals:
            raise ValueError('No objectives present')
        for goal in goals:
            target = goal.get('target') or {}
            key = target.get('gameobject_id')
            condition = goal.get('condition_name')
            matches = [r['id'] for r in resources['resources'] if target.get('localization_key') and r.get('localization_key') == target['localization_key']]
            if goal.get('comparison_name') != 'GreaterOrEqual':
                raise ValueError(f'Unsupported objective comparison (not skipped): {goal}')
            if condition == 'Have' and key in self.available:
                table = self.goals
            elif condition in ('Create', 'Have') and len(matches) == 1:
                key = matches[0]
                table = self.stock_goals if condition == 'Have' else self.production_goals
            else:
                raise ValueError(f'Unsupported objective or ambiguous ID (not skipped): {goal}')
            qty = goal['NeededAmount']
            if type(qty) is not int or qty <= 0:
                raise ValueError('Invalid goal count')
            table[key] = max(table[key], qty)

    def cost(self, b):
        construction = self.buildings[b]['construction']
        if not construction or 'material_inputs' not in construction:
            raise ValueError(f'Unknown construction costs for {self.buildings[b]["name"]}')
        return amounts(construction['material_inputs'])

    def footprint(self, b, xy):
        dims = self.buildings[b]['dimensions']
        return {(xy[0] + x, xy[1] + y) for x in range(ceil(dims['x'] / self.units))
                for y in range(ceil(dims['z'] / self.units))}

    def tile(self, cell):
        x, y = cell
        return self.grid[y][x] if 0 <= y < len(self.grid) and 0 <= x < len(self.grid[y]) else '?'

    def route(self, b, xy, blocked, checkpoint):
        if not self.grid:
            return self.sites[b][xy]
        start, end = self.routes[b, xy]
        if start in blocked or self.tile(start) not in self.weights:
            return None
        queue = [(0, start)]
        best = {start: 0}
        while queue:
            checkpoint()
            cost, cell = heappop(queue)
            if cost != best[cell]:
                continue
            if cell == end:
                return cost
            for dx, dy in DIRECTIONS:
                nxt = cell[0]+dx, cell[1]+dy
                surface = self.tile(nxt)
                if nxt in blocked or surface not in self.weights:
                    continue
                candidate = cost + 1 / self.weights[surface]
                if candidate < best.get(nxt, float('inf')):
                    best[nxt] = candidate
                    heappush(queue, (candidate, nxt))
        return None


DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def point(value):
    if not isinstance(value, list) or len(value) != 2 or any(type(n) is not int for n in value):
        raise ValueError(f'Expected [integer X, integer Y], got {value}')
    return tuple(value)
