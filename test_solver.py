import unittest
from unittest.mock import patch

from optimizer import solve
from playbook import location
from run_solver import ROOT, load
from simulator import Event, Model


class SweetrollTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = ROOT/'data'
        cls.level = next(r['scenario'] for r in load(data/'tournament_and_levels.json')['levels'] if r['id'] == 'Single_W_SnowVolcano-2025-11-21')
        cls.catalogs = tuple(load(data/(name + '.json')) for name in ('buildings', 'production_chains', 'plants_and_resources'))

    def model(self, **config):
        return Model(config, self.level, *self.catalogs)

    def test_sweetroll_dependency_chain(self):
        m = self.model()
        with self.assertRaisesRegex(ValueError, 'Insufficient Plank'):
            m.initial.advance(Event('build', 67663), m)
        events = solve(m)
        self.assertEqual(events, solve(m))
        state = m.initial
        for e in events:
            state = state.advance(e, m)
        self.assertEqual(state.standing[67663], 1)
        self.assertEqual(state.stock[308077], 0)
        self.assertEqual(state.stock[293926], 0)
        self.assertEqual([(e.key,e.count) for e in events if e.kind == 'confirm'], [(284894,6)])

    def test_placement_avoids_short_but_blocked_approach(self):
        grid = ['.....~.....'] * 5
        sites = [{'building_id':67663, 'xy':[6,0], 'route_from':[0,4], 'entrance':[6,4]},
                 {'building_id':67663, 'xy':[1,0], 'route_from':[0,4], 'entrance':[1,4]}]
        m = self.model(confirmed_stock={'308077':10,'293926':35}, grid=grid, confirmed_sites=sites)
        self.assertEqual(solve(m), (Event('build',67663,xy=(1,0)),))
        self.assertEqual(location((1,0), {'Kitchen':(0,2)}), 'at (1, 0); 1 east, 2 north of Kitchen')

    def test_impossible_location_not_substituted(self):
        with self.assertRaisesRegex(ValueError, 'Footprint'):
            self.model(grid=['~'], confirmed_sites=[{'building_id':67663,'xy':[0,0]}])

    def test_unsupported_secondary_goal_is_not_dropped(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported objective'):
            self.model(objectives=self.level['objectives'] + [{'condition_name':'Produce','IsSecondary':True}])

    def test_existing_stock_does_not_satisfy_production(self):
        goal = {'condition_name':'Create','comparison_name':'GreaterOrEqual','NeededAmount':2,
                'target':{'localization_key':'Resource.Plank'}}
        m = self.model(objectives=[goal], confirmed_stock={'308077':20, '309169':11})
        events = solve(m)
        self.assertEqual(events[0], Event('build',71937))
        state = m.initial
        for e in events:
            state = state.advance(e, m)
        self.assertEqual(state.stock[308077], 22)
        self.assertEqual(state.produced[308077], 2)

    def test_search_deadlines_and_progress(self):
        for deep, limit in [(False,60),(True,300)]:
            ticks = [0, 4.99, 5, 10, limit]
            messages = []
            with patch('optimizer.monotonic', side_effect=ticks), self.assertRaisesRegex(ValueError,'No complete'):
                solve(self.model(), deep=deep, progress=messages.append)
            self.assertEqual([s.split(':')[0] for s in messages[:2]], ['5s','10s'])
            self.assertIn('budget reached', messages[-1])


if __name__ == '__main__':
    unittest.main()
