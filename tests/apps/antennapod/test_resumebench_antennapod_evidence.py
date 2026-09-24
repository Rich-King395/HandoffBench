"""Pinned AntennaPod identities, ownership guards, and evaluation negatives."""
from copy import deepcopy
import sqlite3
import unittest

from resumebench.evaluation.apps.antennapod import (
    SOURCE, PACKAGE, SCHEMA, SCHEMA_VERSION, SCOPE, CONSISTENCY,
    evaluate_antennapod, validate_antennapod_snapshot, parse_inventory,
    parse_playback, AntennaPodEvidenceError,
)
from scripts.antennapod.fixture import seed_operations, restore_operations, transaction_sql, FixtureError
from scripts.antennapod.configuration import fragment
from resumebench.agents.reference import validate_plan


def empty(task=2084):
    return {'status':'ok','source':SOURCE,'package':PACKAGE,'task_id':task,
            'schema_version':SCHEMA_VERSION,'scope':SCOPE,'consistency':CONSISTENCY,
            'tables':{name:[] for name in SCHEMA},'playback_before':[],'playback_after':[]}


def seeded(task=2084):
    return seed_operations(empty(task),task,1790150400000)


def verdict(current,initial,kind='goal'):
    return evaluate_antennapod({'source':SOURCE,'package':PACKAGE,'task_id':current['task_id'],'kind':kind},
                              {'antennapod_snapshot':current,'initial_antennapod_snapshot':initial})['status']


def favorite(initial):
    result=deepcopy(initial)
    tables=result['tables']
    target=tables['FeedItems'][0]
    tables['Favorites'].append({'id':2,'feeditem':target['id'],'feed':target['feed']})
    return result


def queued(initial):
    result=deepcopy(initial)
    target=result['tables']['FeedItems'][0]
    result['tables']['Queue'].append({'id':1,'feeditem':target['id'],'feed':target['feed']})
    return result


class AntennaPodOutcomeTests(unittest.TestCase):
    def test_initial_is_not_success_and_correct_favorite_is(self):
        _,_,initial=seeded()
        self.assertEqual(verdict(initial,initial,'initial'),'true')
        self.assertEqual(verdict(initial,initial),'false')
        self.assertEqual(verdict(favorite(initial),initial),'true')

    def test_guid_and_feed_identity_not_title(self):
        _,_,initial=seeded()
        changed=favorite(initial)
        changed['tables']['FeedItems'][0]['item_identifier']='a-different-guid'
        self.assertEqual(verdict(changed,initial),'false')
        changed=favorite(initial)
        changed['tables']['Feeds'][0]['download_url']='http://elsewhere.invalid/feed'
        self.assertEqual(verdict(changed,initial),'false')

    def test_wrong_episode_and_protected_favorite_loss_fail(self):
        _,_,initial=seeded()
        self.assertEqual(verdict(initial,initial),'false')
        changed=favorite(initial)
        changed['tables']['Favorites']=changed['tables']['Favorites'][1:]
        self.assertEqual(verdict(changed,initial),'false')

    def test_target_duplicate_favorite_fails(self):
        _,_,initial=seeded()
        changed=favorite(initial)
        changed['tables']['Favorites'].append({**changed['tables']['Favorites'][-1],'id':3})
        self.assertEqual(verdict(changed,initial),'false')

    def test_queue_rollback_then_readd_and_protection(self):
        _,_,initial=seeded(2085)
        added=queued(initial)
        self.assertEqual(verdict(initial,initial),'false')
        self.assertEqual(verdict(added,initial,'checkpoint'),'true')
        self.assertEqual(verdict(initial,initial,'handoff'),'true')
        self.assertEqual(verdict(added,initial),'true')
        reversed_queue=deepcopy(added)
        reversed_queue['tables']['Queue']=[{**r,'id':i} for i,r in enumerate(reversed(added['tables']['Queue']))]
        self.assertEqual(verdict(reversed_queue,initial),'false')
        duplicate=deepcopy(added)
        duplicate['tables']['Queue'].append({**duplicate['tables']['Queue'][-1],'id':2})
        self.assertEqual(verdict(duplicate,initial),'false')
        removed=deepcopy(added)
        removed['tables']['Queue']=removed['tables']['Queue'][1:]
        self.assertEqual(verdict(removed,initial),'false')

    def test_replay_checkpoint_can_be_checked_without_initial_snapshot(self):
        _,_,initial=seeded(2085)
        current=queued(initial)
        rule={'source':SOURCE,'package':PACKAGE,'task_id':2085,'kind':'checkpoint'}
        self.assertEqual(evaluate_antennapod(rule,{'antennapod_snapshot':current})['status'],'true')
        self.assertEqual(verdict(current,current),'true')
        self.assertEqual(verdict(current,current,'initial'),'false')

    def test_queue_ordinal_renumber_is_not_episode_replacement(self):
        _,_,initial=seeded(2085)
        current=queued(initial)
        for index,row in enumerate(current['tables']['Queue']):
            row['id']=index+10
        self.assertEqual(verdict(current,initial),'true')

    def test_playing_buffering_or_changed_position_fails(self):
        _,_,initial=seeded(2085)
        for state in (3,4,5,6,8,9,10,11):
            current=queued(initial);current['playback_after']=[state]
            self.assertEqual(verdict(current,initial),'false')
        current=queued(initial);current['tables']['FeedMedia'][0]['position']=1
        self.assertEqual(verdict(current,initial),'false')

    def test_missing_or_wrong_task_private_data_is_error(self):
        _,_,initial=seeded()
        current=favorite(initial);current.pop('playback_after')
        with self.assertRaises(AntennaPodEvidenceError):
            verdict(current,initial)
        current=favorite(initial);current['task_id']=2085
        with self.assertRaises(AntennaPodEvidenceError):
            verdict(current,initial)
        current=favorite(initial);current['tables']['Favorites'][-1]['feed']=999
        with self.assertRaises(AntennaPodEvidenceError):
            verdict(current,initial)

    def test_public_reference_budget_and_configuration_count(self):
        data=fragment()
        self.assertEqual(len(data['tasks']),2)
        self.assertEqual(len(data['scenarios']),2)
        for plan in data['references'].values():
            validate_plan(plan)
            self.assertLessEqual(len(plan['steps']),20)
        for flow in data['flows'].values():
            for name in (flow['before_check'],flow['after_check']):
                self.assertEqual(data['checks'][name]['source'],'android_antennapod')
                self.assertIn(data['checks'][name]['ui_check'],data['checks'])
            for name,row in flow['states'].items():
                if name not in (flow['initial_state'],'handoff'):
                    self.assertNotIn('source',data['checks'][row['check']])


class AntennaPodFixtureTests(unittest.TestCase):
    def test_refuses_existing_unowned_name_and_nonempty_queue(self):
        _,_,initial=seeded()
        with self.assertRaises(FixtureError):
            seed_operations(initial,2084,1790150400000)
        _,_,other=seeded(2085)
        other['task_id']=2084
        with self.assertRaises(FixtureError):
            seed_operations(other,2084,1790150400000)

    def test_reset_favorite_and_queue_return_initial_but_cleanup_only_owned(self):
        for task,change in ((2084,favorite),(2085,queued)):
            manifest,_,initial=seeded(task)
            operations,restored=restore_operations(change(initial),manifest)
            self.assertEqual(restored['tables'],initial['tables'])
            self.assertTrue(all('DELETE FROM Feeds' not in line for line in operations))
            _,cleaned=restore_operations(change(initial),manifest,cleanup=True)
            self.assertEqual(cleaned['tables'],empty(task)['tables'])

    def test_does_not_reset_media_changes_or_unowned_membership(self):
        manifest,_,initial=seeded()
        changed=favorite(initial);changed['tables']['FeedMedia'][0]['downloaded']=1
        with self.assertRaises(FixtureError):
            restore_operations(changed,manifest)

    def test_sql_guard_and_seed_execute_against_pinned_schema(self):
        connection=sqlite3.connect(':memory:')
        additional={'Feeds':{'downloaded':'INTEGER','description':'TEXT','language':'TEXT','hide':'TEXT','tags':'TEXT','new_episodes_action':'INTEGER','image_url':'TEXT'},
                    'FeedItems':{'pubDate':'INTEGER','description':'TEXT','has_simple_chapters':'INTEGER','auto_download':'INTEGER'},
                    'FeedMedia':{'duration':'INTEGER','filesize':'INTEGER','mime_type':'TEXT','has_embedded_picture':'INTEGER'}}
        for table,fields in SCHEMA.items():
            declarations={key:'INTEGER' if typ is int else 'TEXT' for key,typ in fields.items()}
            declarations.update(additional.get(table,{}));declarations['id']='INTEGER PRIMARY KEY'
            connection.execute('CREATE TABLE "'+table+'" ('+','.join('"'+key+'" '+typ for key,typ in declarations.items())+')')
        connection.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
        before=empty();_,operations,expected=seeded()
        sql=transaction_sql(before,operations).replace('.bail on\n','')
        connection.executescript(sql)
        for table,fields in SCHEMA.items():
            result=[dict(zip(fields,row)) for row in connection.execute('SELECT '+','.join('"'+key+'"' for key in fields)+' FROM "'+table+'" ORDER BY id')]
            self.assertEqual(result,expected['tables'][table])
        # Same stale inventory must not authorize a second insertion.
        with self.assertRaises(sqlite3.IntegrityError):
            connection.executescript(sql)
        connection.close()


class AntennaPodParserTests(unittest.TestCase):
    def test_empty_inventory_and_truncation(self):
        rows=[f'VERSION|{SCHEMA_VERSION}']+[f'TABLE|{table}|0' for table in SCHEMA]+['END|ANTENNAPOD']
        snapshot=parse_inventory('\n'.join(rows),2084)
        self.assertEqual(snapshot['tables'],empty()['tables'])
        for text in ('\n'.join(rows[:-1]),'\n'.join(rows)+'\nINJECT', '\n'.join(rows).replace(str(SCHEMA_VERSION),'1')):
            with self.assertRaises(AntennaPodEvidenceError):
                parse_inventory(text,2084)

    def test_playback_package_scope_and_missing_state(self):
        header='MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:\n  Sessions Stack - have 2 sessions:\n'
        footer='Media session config:\n  media_session_callback_fgs_while_in_use_temp_allow_duration_ms: [cur: 10000, def: 10000]\n'
        raw=header+'    package=de.danoeh.antennapod\n    active=true\n    state=PlaybackState {state=2, position=0}\n  other session\n    package=unrelated.app\n    state=PlaybackState {state=3}\n'+footer
        self.assertEqual(parse_playback(raw),[2])
        self.assertEqual(parse_playback(header.replace('2 sessions','0 sessions')+footer),[])
        with self.assertRaises(AntennaPodEvidenceError):
            parse_playback('MEDIA SESSION SERVICE\n')
        with self.assertRaises(AntennaPodEvidenceError):
            parse_playback(raw.replace('state=PlaybackState {state=2, position=0}','unexpected'))


if __name__=='__main__':
    unittest.main()
