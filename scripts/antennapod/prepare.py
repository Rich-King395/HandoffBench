"""Prepare explicit AntennaPod tasks through owned SQLite fixtures and public UI.

Baseline is a two-episode podcast list. Entry is a private engineering replay
state; it is never a replacement for the normal task initial state.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.devices.appium import AppiumDevice
from resumebench.schemas.antennapod import PACKAGE, VERSION, task_ids, contract, operation_task_id
from resumebench.evaluation.apps.antennapod import read_antennapod_snapshot, evaluate_antennapod
from scripts.antennapod.fixture import prepare_fixture, write_json

PREFIX = PACKAGE+':id/'
ENVIRONMENT = {'android_api':31, 'app_version':VERSION, 'width':1080, 'height':2400,
               'density':420, 'locale':'en-US', 'orientation':'portrait'}


def fixture_task(task_id):
    contract(task_id)
    return {'id':task_id, 'app':PACKAGE, 'environment':dict(ENVIRONMENT)}


class AntennaPodPreparer:
    def __init__(self, device, task_id, output, report, *, timeout=180):
        self.device, self.task_id = device, task_id
        self.spec, self.output, self.report = contract(task_id), Path(output), report
        self.deadline = time.monotonic()+timeout
        report.update(operations=[], captures=[])

    def capture(self, label):
        directory = self.output/'ui'/f'{len(self.report["captures"]):03d}_{label}'
        result = self.device.capture(directory, deadline=self.deadline)
        self.report['captures'].append(str(directory))
        return result

    @staticmethod
    def count(tree, attrs):
        return sum(all(node.get(k)==v for k,v in attrs.items()) for node in tree.iter())

    def wait(self, label, *selectors, absent=()):
        limit = min(self.deadline, time.monotonic()+25)
        while time.monotonic()<limit:
            captured = self.capture(label)
            tree = ET.fromstring(captured['xml'])
            if (all(self.count(tree, attrs)==1 for attrs in selectors)
                    and all(self.count(tree, attrs)==0 for attrs in absent)):
                return captured
            time.sleep(.3)
        raise RuntimeError('antennapod_ui_timeout:'+label)

    def act(self, action):
        self.report['operations'].append(action)
        self.device.execute_control(action, deadline=self.deadline)

    def click(self, attrs):
        if any("'" in value for value in attrs.values()):
            raise ValueError('unsupported_fixture_selector_literal')
        self.act({'op':'click', 'target':{'by':'xpath', 'value':'//*['+' and '.join('@'+k+"='"+v+"'" for k,v in attrs.items())+']'}})

    def title(self, text):
        return {'resource-id':PREFIX+'txtvTitle', 'text':text}

    def open_feed(self):
        self.act({'op':'activate_app','package':PACKAGE})
        self.wait('main_navigation', {'resource-id':PREFIX+'bottom_navigation_subscriptions'})
        self.click({'resource-id':PREFIX+'bottom_navigation_subscriptions'})
        cover = {'resource-id':PREFIX+'coverImage', 'content-desc':self.spec['feed_title']}
        self.wait('subscriptions', cover)
        self.click(cover)
        return self.wait('feed_list', self.title(self.spec['feed_title']),
                         self.title(self.spec['target_title']), self.title(self.spec['protected_title']))

    def open_target(self):
        self.click(self.title(self.spec['target_title']))
        return self.wait('target_detail', self.title(self.spec['target_title']),
                         {'resource-id':PREFIX+'txtvPodcast','text':self.spec['feed_title']})

    def run(self, state='baseline', *, manifest_path, seed_owned_feed=False, cleanup=False):
        if state == 'checkpoint':
            state = 'entry'
        if state not in ('baseline','entry'):
            raise ValueError('unsupported_antennapod_preparation_state')
        manifest_path = Path(manifest_path)
        if not manifest_path.exists() and not seed_owned_feed:
            raise ValueError('first_preparation_requires_seed_owned_feed')
        self.device._shell('am','force-stop',PACKAGE, deadline=self.deadline)
        fixture = prepare_fixture(self.device.adb_path,self.device.serial,self.task_id,self.output/'fixture',
                                  manifest_path=manifest_path,reset=manifest_path.exists() and not cleanup,cleanup=cleanup)
        self.report.update(fixture_manifest=fixture['fixture_manifest'], fixture=fixture)
        if cleanup:
            return fixture
        captured = self.open_feed()
        if state=='entry':
            operation = operation_task_id(self.task_id)
            if operation == 2093:
                self.click({'resource-id':PREFIX+'bottom_navigation_queue'})
                queue_selector = {'resource-id':PREFIX+'bottom_navigation_queue','selected':'true'}
                self.wait('queue_before_removal', queue_selector, self.title(self.spec['target_title']),
                          self.title(self.spec['protected_title']))
                self.act({'op':'long_click', 'target':{'by':'xpath', 'value':
                    "//*[@resource-id='"+PREFIX+"txtvTitle' and @text='"+self.spec['target_title']+"']"}, 'duration_ms':600})
                remove = {'resource-id':'android:id/title','text':'Remove from queue'}
                self.wait('remove_queue_menu', {'resource-id':'android:id/title','text':self.spec['target_title']}, remove)
                self.click(remove)
                captured = self.wait('removed_queue_checkpoint', queue_selector, self.title(self.spec['protected_title']),
                                     absent=(self.title(self.spec['target_title']),))
            else:
                captured = self.open_target()
            if operation==2085:
                self.click({'content-desc':'More options'})
                add = {'resource-id':PREFIX+'title','text':'Add to queue'}
                self.wait('add_queue_menu',add)
                self.click(add)
                self.wait('target_after_add',self.title(self.spec['target_title']))
                self.click({'resource-id':PREFIX+'bottom_navigation_queue'})
                captured = self.wait('queue_checkpoint',self.title(self.spec['target_title']),self.title(self.spec['protected_title']),
                                     {'resource-id':PREFIX+'bottom_navigation_queue','selected':'true'})
        snapshot = read_antennapod_snapshot(self.device.adb_path,self.device.serial,self.task_id,deadline=self.deadline)
        kind = 'checkpoint' if state=='entry' else 'initial'
        verdict = evaluate_antennapod({'source':'android_antennapod','package':PACKAGE,'task_id':self.task_id,'kind':kind},
                                    {'antennapod_snapshot':snapshot,'initial_antennapod_snapshot':fixture['snapshot']})
        write_json(self.output/'final-snapshot.json',snapshot)
        self.report.update(persisted_check=verdict,final_state=state,final_ui=captured.get('directory'))
        if verdict['status']!='true':
            raise RuntimeError('antennapod_prepared_state_failed')
        return captured


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-id',type=int,choices=task_ids(),required=True)
    parser.add_argument('--state',choices=('baseline','entry','checkpoint'),default='baseline')
    parser.add_argument('--seed-owned-feed',action='store_true')
    parser.add_argument('--cleanup',action='store_true')
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--tasks-config',type=Path)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--device',required=True)
    parser.add_argument('--adb',default=str(ROOT/'.runtime/android-sdk/platform-tools/adb'))
    parser.add_argument('--appium-url',default='http://127.0.0.1:4727')
    args=parser.parse_args(argv)
    args.output_dir.mkdir(parents=True,exist_ok=False)
    report={'scope':'fixture_preparation_not_agent_evaluation','task_id':args.task_id,
            'requested_state':args.state,'model_calls':0,'passed':False}
    device=None
    try:
        device=AppiumDevice(args.device,adb_path=args.adb,appium_url=args.appium_url)
        worker=AntennaPodPreparer(device,args.task_id,args.output_dir,report)
        report['environment']=device.preflight(fixture_task(args.task_id),deadline=worker.deadline)
        worker.run(args.state,manifest_path=args.manifest,seed_owned_feed=args.seed_owned_feed,cleanup=args.cleanup)
        report['passed']=True
    except Exception as exc:
        report['error']={'type':type(exc).__name__,'message':str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report['session_cleanup']={'status':'ok'}
            except Exception as exc:
                report.update(passed=False,close_error=str(exc))
                report['session_cleanup']={'status':'error','message':str(exc)}
        else:
            report['session_cleanup']={'status':'not_created'}
        write_json(args.output_dir/'result.json',report)
    print(json.dumps({k:report.get(k) for k in ('passed','task_id','fixture_manifest','error')}))
    return 0 if report['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
