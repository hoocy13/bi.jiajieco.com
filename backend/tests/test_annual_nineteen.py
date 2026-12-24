import unittest,tempfile,json,sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from app.services import annual_match as service
from app.services.annual_tournament import bracket,participants

class NineteenTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'event.db'
        self.patch=patch('app.services.annual_match.DB_PATH',self.path);self.patch.start()
        self.state=service.read_state('real')
        self.players=[dict(id=str(i),name=f'选手{i}',present=True,roles=[service.ROLES[i%5]],fill=False,highest_rank='王者') for i in range(95)]
        self.state.update(players=self.players,tournament_settings={'team_count':19,'allow_offrole':True},tournament=bracket(team_count=19))
        with closing(sqlite3.connect(self.path)) as db,db:db.execute("UPDATE activity SET body=? WHERE mode='real'",(json.dumps(self.state),))
    def tearDown(self):self.patch.stop();self.temp.cleanup()
    def command(self,action,payload=None):
        self.state=service.mutate('real',self.state['revision'],action,payload)
        return self.state
    def test_captain_membership_persistence_and_public_privacy(self):
        from copy import deepcopy
        self.command('tournament-generate')
        team=self.state['tournament']['teams'][0];identity=team['id'];captain=team['players'][0]['id']
        prior_matches=deepcopy(self.state['tournament']['matches'])
        with self.assertRaises(ValueError):self.command('tournament-captain',dict(team_id=identity,captain_id='not-in-this-team'))
        self.command('tournament-captain',dict(team_id=identity,captain_id=captain))
        self.assertEqual(self.state['tournament']['teams'][0]['captain_id'],captain)
        self.assertEqual(self.state['tournament']['matches'],prior_matches)
        self.command('tournament-public',dict(enabled=True,show_names=True))
        token=self.state['public_view']['token']
        public=service.public_state(token)['tournament']['teams'][0]
        self.assertEqual(sum(p['is_captain'] for p in public['players']),1)
        self.assertEqual(public['players'][0]['is_captain'],True)
        self.assertNotIn('captain_id',public)
        self.command('tournament-public',dict(enabled=True,show_names=False))
        self.assertEqual(service.public_state(token)['tournament']['teams'][0]['players'],[])
        self.command('tournament-random-pairing')
        self.command('tournament-reset-pairing',dict(reason='test captain persistence'))
        self.assertEqual(self.state['tournament']['teams'][0]['captain_id'],captain)
        self.command('tournament-captain',dict(team_id=identity,captain_id=team['players'][1]['id']))
        self.assertNotEqual(self.state['tournament']['teams'][0]['captain_id'],captain)
        self.command('tournament-captain',dict(team_id=identity,captain_id=None))
        self.assertIsNone(self.state['tournament']['teams'][0]['captain_id'])

    def test_random_second_pairs_ten_winners_once(self):
        self.command('tournament-generate')
        with self.assertRaises(ValueError):self.command('tournament-random-second')
        self.command('tournament-random-pairing')
        for i in range(1,10):self.command('tournament-score',dict(id=f'A{i}',score_a=2,score_b=1))
        self.command('tournament-random-playin')
        self.command('tournament-score',dict(id='P1',score_a=2,score_b=1))
        expected={m['winner'] for m in self.state['tournament']['matches'] if m['stage'] in ['opening','playin']}
        self.command('tournament-random-second')
        t=self.state['tournament'];by_id={m['id']:m for m in t['matches']}
        ids=[by_id[source.split(':')[1]]['winner'] for m in t['matches'] if m['stage']=='second' for source in m['sources']]
        self.assertEqual(len(ids),10);self.assertEqual(set(ids),expected)
        with self.assertRaises(ValueError):self.command('tournament-random-second')

    def test_five_draw_and_reset(self):
        self.command('tournament-generate')
        self.command('tournament-random-pairing')
        for i in range(1, 10):
            self.command('tournament-score', dict(id=f'A{i}', score_a=2, score_b=1))
        self.command('tournament-random-playin')
        self.command('tournament-score', dict(id='P1', score_a=2, score_b=0))
        self.command('tournament-random-second')
        with self.assertRaises(ValueError):
            self.command('tournament-random-qualifier')
        for i in range(1, 6):
            self.command('tournament-score', dict(id=f'B{i}', score_a=2, score_b=0))
        early = self.state['tournament']['matches'][:15]
        self.command('tournament-random-qualifier')
        with self.assertRaises(ValueError):
            self.command('tournament-random-qualifier')
        with self.assertRaises(ValueError):
            self.command('tournament-score', dict(id='B1', score_a=0, score_b=2))
        self.command('tournament-reset-qualifier', {'reason':'测试撤销'})
        self.assertEqual(self.state['tournament']['matches'][:15], early)
        self.assertNotIn('qualification_slots', self.state['tournament'])
        self.command('tournament-random-qualifier')
        self.command('tournament-score', dict(id='G1',score_a=2,score_b=1))
        with self.assertRaises(ValueError):
            self.command('tournament-score', dict(id='W1',score_a=3,score_b=0))
        with self.assertRaises(ValueError):
            self.command('tournament-reset-qualifier', {'reason':'已开赛'})

    def test_all_five_outcomes(self):
        from itertools import product
        from collections import Counter
        from app.services.annual_nineteen import random_qualifier
        from app.services.annual_tournament import update_score
        counts = Counter()
        for bits in product(range(2), repeat=6):
            t = bracket(team_count=19)
            for i,m in enumerate(t['matches'][10:15]):
                m.update(winner=t['teams'][i]['id'], score_a=2, score_b=1)
            random_qualifier(t, 1)
            games = t['matches'][15:]
            self.assertEqual([m['best_of'] for m in games], [5]*7)
            slots = [t['matches'][9+int(key[1:])]['winner'] for key in t['qualification_slots']]
            a,b,c,d,e = slots
            wins = Counter()
            for m,bit in zip(games,bits):
                sides = participants(t,m)
                self.assertEqual(len(set(sides)),2)
                update_score(t,m['id'],3*bit,3*(1-bit),1)
                wins[m['winner']] += 1
            g,h,w,l,x,y,f = games
            self.assertEqual(participants(t,g),[a,b])
            self.assertEqual(participants(t,h),[c,d])
            self.assertEqual(participants(t,w),[g['winner'],h['winner']])
            self.assertEqual(set(participants(t,l)),{a,b,c,d}-{g['winner'],h['winner']})
            self.assertEqual(participants(t,x),[l['winner'],e])
            self.assertEqual(set(participants(t,y)),{x['winner'],g['winner'],h['winner']}-{w['winner']})
            self.assertEqual(participants(t,f),[w['winner'],y['winner']])
            for team in participants(t,f):
                self.assertGreaterEqual(wins[team],2)
                counts[slots.index(team)] += 1
        self.assertEqual([counts[i] for i in range(5)],[28,28,28,28,16])

    def test_incremental_95_and_full_bracket(self):
        self.command('tournament-public',{'enabled':True,'draw_enabled':True,'show_names':True})
        token=self.state['public_view']['token']
        for i in range(19):
            self.command('tournament-public-draw',{'token':token})
            self.assertEqual(sum(len(t['players']) for t in self.state['tournament']['teams']), (i+1)*5)
            public=service.public_state(token)['tournament']
            self.assertNotIn('draw_plan',public)
            self.assertFalse(any('highest_rank' in p for t in public['teams'] for p in t['players']))
        t=self.state['tournament'];self.assertEqual(len(t['teams']),19);self.assertEqual(len(t['matches']),22)
        self.assertEqual(len(t['last_draw_team_ids']),1)
        for team in t['teams']:self.assertEqual({p['role'] for p in team['players']},set(service.ROLES))
        with self.assertRaises(ValueError):self.command('tournament-public-draw',{'token':token})
        with self.assertRaises(ValueError):self.command('tournament-challenge')
        with self.assertRaises(ValueError):self.command('tournament-score',dict(id='A1',score_a=2,score_b=0))
        self.assertIsNone(t['bye_team_id'])
        self.assertTrue(all('pending' in source for m in t['matches'] if m['stage']=='opening' for source in m['sources']))
        with self.assertRaises(ValueError):self.command('tournament-bye',{'team_id':'T19'})
        for i in range(9):self.command('tournament-pair',{'id':f'A{i+1}','team_ids':[f'T{i*2+1:02}',f'T{i*2+2:02}']})
        with self.assertRaises(ValueError):self.command('tournament-pair',{'id':'A2','team_ids':['T01','T02']})
        self.command('tournament-bye',{'team_id':'T19'})
        for key in [f'A{i}' for i in range(1,10)]:self.command('tournament-score',dict(id=key,score_a=2,score_b=1))
        t=self.state['tournament']; opening=t['matches'][0]
        loser=next(source.split(':')[1] for source in opening['sources'] if source!='team:'+opening['winner'])
        with self.assertRaises(ValueError):self.command('tournament-playin',{'team_id':opening['winner']})
        self.command('tournament-playin',{'team_id':loser})
        with self.assertRaises(ValueError):self.command('tournament-playin',{'team_id':loser})
        with self.assertRaises(ValueError):self.command('tournament-score',dict(id='A1',score_a=2,score_b=0))
        self.command('tournament-score',dict(id='P1',score_a=2,score_b=0))
        winners=[m['winner'] for m in self.state['tournament']['matches'] if m['stage'] in ['opening','playin']]
        for i in range(5):self.command('tournament-pair',{'id':f'B{i+1}','team_ids':winners[i*2:i*2+2]})
        for i in range(1,6):self.command('tournament-score',dict(id=f'B{i}',score_a=2,score_b=0 if i<=3 else 1))
        chosen=[m['winner'] for m in self.state['tournament']['matches'] if m['id'] in ['B4','B5']]
        with self.assertRaises(ValueError):self.command('tournament-challenge')
        self.command('tournament-random-qualifier')
        with self.assertRaises(ValueError):self.command('tournament-challenge',{'team_ids':chosen})
        for key in ['G1','G2','W1','L1','X1','X2','F1']:
            self.command('tournament-score',dict(id=key,score_a=3,score_b=0))
        self.assertEqual(sum(bool(m['winner']) for m in self.state['tournament']['matches']),22)
        with self.assertRaises(ValueError):self.command('tournament-score',dict(id='G1',score_a=0,score_b=3))

    def test_no_playin_when_all_sweeps(self):
        from app.services.annual_nineteen import choose_playin
        t=bracket(team_count=19)
        for match in t['matches']:
            if match['stage']=='opening':match.update(winner=match['sources'][0].split(':')[1],score_a=2,score_b=0)
        with self.assertRaises(ValueError):choose_playin(t,t['matches'][0]['sources'][1].split(':')[1],1)
        self.assertNotIn('playin_opponent',t)

    def test_minimal_offrole_preserves_all_nineteen_junglers(self):
        self.players[0]['roles']=['游走'];self.players[5]['roles']=['游走'];self.players[3]['roles']=['中路']
        self.assertEqual(service.match_round(self.players,'strict',team_count=19),[])
        for seed in ['one','two','three']:
            groups=service.match_round(self.players,seed,team_count=19,allow_offrole=True)
            slots=[p for group in groups for p in group]
            self.assertEqual(len(slots),95);self.assertEqual(len({p['id'] for p in slots}),95)
            self.assertEqual(sum(p['rank']==20 for p in slots),3)
            junglers=[p for p in slots if p['role']=='打野']
            self.assertEqual(len(junglers),19);self.assertTrue(all(p['rank']==0 for p in junglers))

    def test_random_pairing_and_both_challenges(self):
        self.command('tournament-generate')
        self.command('tournament-random-pairing')
        t=self.state['tournament']
        assigned=[s.split(':')[1] for m in t['matches'] if m['stage']=='opening' for s in m['sources']]+[t['bye_team_id']]
        self.assertEqual(len(set(assigned)),19)
        before=json.dumps(t,sort_keys=True)
        with self.assertRaises(ValueError):self.command('tournament-random-pairing')
        self.assertEqual(json.dumps(service.read_state('real')['tournament'],sort_keys=True),before)
        with self.assertRaises(ValueError):self.command('tournament-random-playin')
        for i in range(1,10):self.command('tournament-score',dict(id=f'A{i}',score_a=2,score_b=1 if i in [2,4] else 0))
        self.command('tournament-random-playin')
        t=self.state['tournament'];p=next(m for m in t['matches'] if m['stage']=='playin')
        self.assertEqual(p['sources'][0],'team:'+t['bye_team_id'])
        self.assertIn(p['sources'][1],['loser:A2','loser:A4'])
        self.assertEqual(t['playin_selection'],'random')
        with self.assertRaises(ValueError):self.command('tournament-random-playin')
        self.command('tournament-score',dict(id='P1',score_a=2,score_b=0))
        winners=[m['winner'] for m in self.state['tournament']['matches'] if m['stage'] in ['opening','playin']]
        for i in range(5):self.command('tournament-pair',dict(id=f'B{i+1}',team_ids=winners[i*2:i*2+2]))
        for i in range(1,6):self.command('tournament-score',dict(id=f'B{i}',score_a=2,score_b=0 if i<=3 else 1))
        self.command('tournament-random-qualifier')
        self.assertEqual(set(self.state['tournament']['qualification_slots']),{'B1','B2','B3','B4','B5'})
        self.assertEqual(self.state['tournament']['qualification_selection'],'random')
        with self.assertRaises(ValueError):self.command('tournament-random-qualifier')

    def test_random_challenge_does_not_select_sweep_or_missing_candidates(self):
        from app.services.annual_nineteen import random_playin,random_qualifier
        t=bracket(team_count=19)
        for m in t['matches']:
            if m['stage'] in ['opening','second']:m.update(winner=m['id'],score_a=2,score_b=0)
        with self.assertRaises(ValueError):random_playin(t,1)
        with self.assertRaises(ValueError):random_qualifier(t,1)
        self.assertNotIn('qualification_slots',t)

    def test_same_team_setting_is_not_public(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            state=service.read_state('real');state['tournament_settings']['same_team_names']=['选手0','选手1','选手2']
            db.execute("UPDATE activity SET body=? WHERE mode='real'",(json.dumps(state),))
        self.command('tournament-public',dict(enabled=True,draw_enabled=True,show_names=True))
        public=service.public_state(self.state['public_view']['token'])
        self.assertNotIn('same_team_names',json.dumps(public))
        self.assertNotIn('tournament_settings',public)

    def test_migrate_only_undrawn_tail(self):
        from app.services.annual_nineteen import normalize_unstarted_rules
        from copy import deepcopy
        t = bracket(team_count=19)
        del t['qualification_mode']
        t['matches'][15:] = [dict(id=k,stage=stage,sources=['winner:pending1','winner:pending2'],best_of=3)
                             for k, stage in zip(['C1','S1','S2','F1'], ['qualifier','semi','semi','final'])]
        early = deepcopy(t['matches'][:15])
        for locked in [dict(qualification_slots=['B1','B2']),dict(semi_pairing_drawn=True)]:
            old = deepcopy(t)
            old.update(locked)
            normalize_unstarted_rules(old)
            self.assertEqual(len(old['matches']),19)
        normalize_unstarted_rules(t)
        normalize_unstarted_rules(t)
        self.assertEqual(t['matches'][:15],early)
        self.assertEqual(len(t['matches']),22)

    def test_reset_pairing_preserves_teams_and_history(self):
        from copy import deepcopy
        self.command('tournament-generate');self.command('tournament-random-pairing')
        before=deepcopy(self.state['tournament'])
        with self.assertRaises(ValueError):self.command('tournament-reset-pairing',{'reason':'  '})
        self.command('tournament-reset-pairing',{'reason':'测试重抽'})
        t=self.state['tournament']
        self.assertEqual(t['teams'],before['teams'])
        self.assertNotEqual(t['id'],before['id'])
        self.assertIsNone(t['bye_team_id'])
        self.assertTrue(all('pending' in source for m in t['matches'] if m['stage']=='opening' for source in m['sources']))
        record=next(r for r in self.state['team_draw_history'] if r['id']==before['id'])
        self.assertEqual(record['tournament']['matches'],before['matches'])
        self.assertEqual(record['reason'],'测试重抽')
        self.command('tournament-restore',{'id':before['id']})
        self.assertEqual(self.state['tournament']['matches'],before['matches'])
        self.command('tournament-score',dict(id='A1',score_a=1,score_b=0))
        with self.assertRaises(ValueError):self.command('tournament-reset-pairing',{'reason':'测试重抽'})

if __name__=='__main__':unittest.main()
