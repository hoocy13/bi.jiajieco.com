import unittest
from unittest.mock import patch

from app.api.routers.annual_match import Command
from app.services.annual_match import public_state
from app.services.annual_tournament import bracket, mutate_tournament, update_score


class ReportTests(unittest.TestCase):
    def setUp(self):
        t = self.t = bracket()
        t['generated'] = True
        for team in t['teams']:
            team['players'] = [dict(id=f"private-{team['id']}-{n}", name=str(n), role=str(n)) for n in range(5)]
        self.match = t['matches'][-1]
        for i in (1, 2):
            t['matches'][i-4]['winner'] = f'T0{i}'
        update_score(t, 'F1', 1, 0, 1)
        self.state = dict(tournament=t, revision=1, public_view=dict(enabled=True, token='event', show_names=True))
        rows = [dict(player_id=p['id'], hero='英雄', kills=1, deaths=0, assists=2,
                     gold=8000, rating=7.1, damage=37.5, taken=46.6, participation=50, mvp=i==0)
                for team in t['teams'][:2] for i,p in enumerate(team['players'])]
        self.report = dict(game=1, winner='T01', duration='12:34', players=rows)

    def save(self, reports):
        payload = Command(revision=1, id='F1', reports=reports).model_dump(exclude_none=True)
        mutate_tournament(self.state, 'tournament-reports', payload, 1, 'real', None)

    def test_public_projection(self):
        self.save([self.report])
        with patch('app.services.annual_match.read_state', return_value=self.state):
            match = public_state('event')['tournament']['matches'][-1]
            self.assertEqual(len(match['reports'][0]['players']), 10)
            self.assertNotIn('private-', str(match))
            self.state['public_view']['show_names'] = False
            self.assertNotIn('reports', public_state('event')['tournament']['matches'][-1])

    def test_conflicts_and_removal(self):
        for reports in [[dict(self.report, winner='T02')], [self.report]*2, [dict(self.report, game=2)]]:
            with self.assertRaises(ValueError):
                self.save(reports)
        self.save([self.report])
        with self.assertRaises(ValueError):
            update_score(self.t, 'F1', 0, 0, 1)
        self.save([])
        self.assertEqual(self.match['score_a'], 1)
        self.report['players'].reverse()
        with self.assertRaises(ValueError):
            self.save([self.report])
