"""Budgeted beam search over prerequisite and placement alternatives."""
from dataclasses import dataclass
from time import monotonic

from simulator import Event, amounts


@dataclass(frozen=True)
class Task:
    kind: str
    key: int
    quantity: int
    ancestry: tuple = ()
    recipe: int = -1


@dataclass
class Node:
    state: object
    tasks: tuple
    events: tuple = ()
    outside: int = 0
    distance: float = 0

    def rank(self):
        return self.outside, len(self.events), self.distance


def expand(node, model, producers, checkpoint):
    task, *tail = node.tasks
    tail = tuple(tail)
    state, key, qty = node.state, task.key, task.quantity

    def branch(tasks, event=None, distance=0):
        if event is None:
            return Node(state, tasks, node.events, node.outside, node.distance)
        return Node(state.advance(event, model), tasks, node.events + (event,),
                    node.outside + (event.count if event.kind == 'confirm' else 0),
                    node.distance + distance)

    if task.kind in ('stock', 'created'):
        deficit = qty - (state.stock if task.kind == 'stock' else state.produced)[key]
        if deficit <= 0:
            yield branch(tail)
            return
        if task.kind == 'stock':
            yield branch(tail, Event('confirm', key, deficit))
        if ('stock', key) in task.ancestry:
            return
        chain = task.ancestry + (('stock', key),)
        for b, i, batch in producers.get(key, []):
            runs = (deficit + batch - 1) // batch
            yield branch((Task('building', b, 1, chain), Task('production', b, runs, chain, i)) + tail)
        return

    building = task.kind == 'building'
    if building and state.standing[key] >= qty:
        yield branch(tail)
        return
    if building and (key not in model.buildable or ('building', key) in task.ancestry or not model.buildings[key]['construction']):
        return
    costs = model.cost(key) if building else amounts(model.recipes[key][task.recipe]['inputs'])
    for res, count in costs.items():
        required = count if building else count * qty
        if state.stock[res] < required:
            chain = task.ancestry + ((task.kind, key),)
            yield branch((Task('stock', res, required, chain), task) + tail)
            return
    if not building:
        yield branch(tail, Event('produce', key, qty, task.recipe))
        return
    remaining = (task,) + tail if state.standing[key] + 1 < qty else tail
    for xy in model.sites.get(key, {None: 0}):
        checkpoint()
        if xy is None or not model.footprint(key, xy) & state.occupied:
            distance = model.route(key, xy, state.occupied | model.footprint(key, xy), checkpoint) if xy is not None else 0
            if distance is not None:
                yield branch(remaining, Event('build', key, xy=xy), distance)


def solve(model, deep=False, width=96, progress=print):
    start = monotonic()
    deadline = start + (300 if deep else 60)
    report = start + 5
    producers = {}
    for b in sorted(model.available):
        for i, recipe in enumerate(model.recipes[b]):
            inputs = amounts(recipe['inputs'])
            for r, count in amounts(recipe['outputs']).items():
                if count > 0 and r not in inputs:
                    producers.setdefault(r, []).append((b, i, count))
    def outstanding(state):
        return tuple(Task(kind, key, n) for kind, goals, actual in (
            ('building', model.goals, state.standing), ('created', model.production_goals, state.produced),
            ('stock', model.stock_goals, state.stock)) for key, n in goals.items() if actual[key] < n)

    initial_tasks = outstanding(model.initial)
    if not initial_tasks:
        return ()
    current = [Node(model.initial, initial_tasks)]
    best = None
    expanded = 0
    class BudgetExpired(Exception):
        pass

    def checkpoint():
        nonlocal report
        now = monotonic()
        if now >= deadline:
            raise BudgetExpired
        if now >= report:
            progress(f'{now-start:.0f}s: {expanded} states expanded; complete plan: {best is not None}')
            report = now + 5

    try:
        while current:
            candidates = {}
            for node in current:
                checkpoint()
                expanded += 1
                for child in expand(node, model, producers, checkpoint):
                    checkpoint()
                    if best is not None and child.rank() >= best.rank():
                        continue
                    if not child.tasks:
                        child.tasks = outstanding(child.state)
                        if not child.tasks:
                            best = child
                            continue
                    sig = (child.tasks, tuple(sorted(child.state.stock.items())), tuple(sorted(child.state.standing.items())), tuple((r, child.state.produced[r]) for r in model.production_goals), frozenset(child.state.occupied))
                    if sig not in candidates or child.rank() < candidates[sig].rank():
                        candidates[sig] = child
            current = sorted(candidates.values(), key=lambda n: (*n.rank(), len(n.tasks)))[:width]
    except BudgetExpired:
        progress('Search budget reached; stopping with the best complete plan found, if any.')
    if best is None:
        raise ValueError(f'No complete material plan within search bounds ({expanded} states); check candidate sites and objectives.')
    replay = model.initial
    for event in best.events:
        replay = replay.advance(event, model)
    if outstanding(replay):
        raise RuntimeError('Replay failed to meet every supplied goal')
    return best.events
