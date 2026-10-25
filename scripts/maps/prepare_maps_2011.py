"""Externally prepare the calibrated Maps distance-unit fixture.

This fixture tool may select Miles, or an instance's declared unit; the private
evaluator cannot.
Only the four recorded Maps pages are supported. Unknown pages, overlays and
failed actions stop, without app-data reset or a coordinate fallback.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from resumebench.batch.legacy_guards import guard_initial
PACKAGE='com.google.android.apps.maps'
PREFIX=PACKAGE+':id/'
ENVIRONMENT={'android_api':31,'app_version':'11.129.0103','width':1080,'height':2400,'density':420,'locale':'en-US','orientation':'portrait'}
# All targets below were recorded in the task-2011 calibration.
from resumebench.evaluation.apps.maps_preferences import (
    HOME_PROFILE_SELECTOR as PROFILE, PROFILE_SETTINGS_SELECTOR as SETTINGS,
    SETTINGS_UNITS_SELECTOR as UNITS,
)
MILES={'by':'xpath','value':'//*[@package="'+PACKAGE+'" and @resource-id="android:id/text1" and @class="android.widget.CheckedTextView" and @text="Miles"]'}

class PreparationError(ValueError): pass

class MapsUnitsPreparer:
    def __init__(self,device,directory,report,*,timeout=180,instance=None):
        self.device=device;self.directory=Path(directory);self.report=report
        from scripts.maps.units_instance_config import contract
        self.instance=contract(instance) if instance is not None else None
        self.deadline=time.monotonic()+timeout;self.count=0
        report.update(actions=[],captures=[],checks=[])

    def guard_time(self):
        if time.monotonic()>=self.deadline:
            raise PreparationError('Maps preparation exceeded its deadline')

    def capture(self,label,*,deadline=None):
        self.guard_time()
        path=self.directory/'captures'/f'{self.count:03d}_{label}';self.count+=1
        state=self.device.capture(path,deadline=min(self.deadline,deadline or self.deadline))
        self.guard_time()
        self.report['captures'].append(str(path));return state

    def classify(self,state):
        from resumebench.evaluation.apps.maps_preferences import classify_maps_page
        return classify_maps_page(state)

    def wait(self,page=None):
        until=min(self.deadline,time.monotonic()+20);error=None
        while time.monotonic()<until:
            state=self.capture('wait_'+str(page or 'known'),deadline=until)
            try:
                kind=self.classify(state)
                if page is None or kind['page']==page:return state
            except ValueError as exc: error=type(exc).__name__
            time.sleep(min(.25,max(0,until-time.monotonic())))
        raise PreparationError('Maps did not reach the expected recorded page: '+str(page)+' ('+str(error)+')')

    def action(self,action):
        self.guard_time()
        record={'action':action,'status':'attempted'};self.report['actions'].append(record)
        result=self.device.execute_control(action,deadline=self.deadline)
        self.guard_time()
        if result is False or (isinstance(result,dict) and result.get('success') is False):
            raise PreparationError('Fixture action failed; no retry')
        record['status']='completed'

    def units(self,state):
        routes={'home':(PROFILE,'profile'),'profile':(SETTINGS,'settings'),'settings':(UNITS,'units')}
        for _ in range(4):
            page=self.classify(state)['page']
            if page=='units':return state
            target,next_page=routes[page]
            self.action({'op':'click','target':target});state=self.wait(next_page)
        raise PreparationError('Unit dialog navigation exceeded its bound')

    def home(self,state):
        for _ in range(3):
            page=self.classify(state)['page']
            if page=='home':return state
            # Exact recognized dialog cancellation/known navigation only.
            next_page='settings' if page=='units' else 'home'
            self.action({'op':'back'});state=self.wait(next_page)
        raise PreparationError('Home navigation exceeded its bound')

    def evidence(self,label):
        from resumebench.evaluation.apps.maps_preferences import read_maps_preferences
        self.guard_time()
        value=read_maps_preferences(self.device,self.directory/label,deadline=self.deadline)
        self.report[label]=value
        self.guard_time()
        if value.get('status')!='ok' or value.get('restored') is not True:
            raise PreparationError('Private unit evidence/restoration failed: '+label)
        return value

    def run(self,desired,*,reset_distance_units=False):
        if self.instance is not None:
            return self.run_instance(desired,reset_distance_units=reset_distance_units)
        if desired not in {'baseline','entry','clean'}:raise PreparationError('Unknown preparation state')
        self.action({'op':'activate_app','package':PACKAGE});state=self.wait()
        initial=self.evidence('initial_preferences');self.report['original_units']=initial['distance_units']
        guard_initial(2011, initial)
        if (initial['distance_units']!='miles' or desired=='clean') and not reset_distance_units:
            raise PreparationError('Resetting the test preference requires --reset-distance-units')
        if initial['distance_units']!='miles':
            state=self.units(self.capture('before_reset'))
            self.action({'op':'click','target':MILES});state=self.wait('settings')
            if self.classify(state)['distance_units']!='miles':raise PreparationError('Miles was not saved')
        state=self.units(state) if desired=='entry' else self.home(state)
        final=self.evidence('final_preferences')
        expected='units' if desired=='entry' else 'home'
        state=self.capture('final');kind=self.classify(state)
        if (final['distance_units']!='miles' or kind['page']!=expected
                or (expected=='units' and kind['distance_units']!='miles')):
            raise PreparationError('Final independent unit/page verification failed')
        self.report.update(final_state=desired,final_check='maps_2011_'+('entry' if desired=='entry' else 'home'),
                           final_units='miles',final_page=expected)

    def run_instance(self,desired,*,reset_distance_units=False):
        from scripts.maps.units_instance_config import unit_selector
        if desired not in {'baseline','entry','clean'}:raise PreparationError('Unknown preparation state')
        spec=self.instance;tid=spec['task_id']
        self.action({'op':'activate_app','package':PACKAGE});state=self.wait()
        initial=self.evidence('initial_preferences');self.report['original_units']=initial['distance_units']
        guard_initial(tid,initial)
        expected_units=spec['goal_units'] if desired=='entry' else spec['initial_units']
        if initial['distance_units']!=expected_units:
            if not reset_distance_units:
                raise PreparationError('Resetting the test preference requires --reset-distance-units')
            state=self.units(self.capture('before_reset'))
            self.action({'op':'click','target':unit_selector(expected_units)});state=self.wait('settings')
        if desired=='entry':
            if self.classify(state)['page']=='units':
                self.action({'op':'back'});state=self.wait('settings')
            elif self.classify(state)['page']!='settings':
                state=self.units(state)
                self.action({'op':'back'});state=self.wait('settings')
        else:
            state=self.home(state)
        final=self.evidence('final_preferences')
        expected_page='settings' if desired=='entry' else 'home'
        observed=self.classify(self.capture('final'))
        if final['distance_units']!=expected_units or observed['page']!=expected_page:
            raise PreparationError('Final independent unit/page verification failed')
        self.report.update(final_state=desired,final_check=f'maps_{tid}_'+('entry' if desired=='entry' else 'home'),
                           final_units=expected_units,final_page=expected_page)

def main(argv=None,*,instance=None):
    from scripts.maps.units_instance_config import contract
    spec=contract(instance) if instance is not None else None
    task_id=spec['task_id'] if spec else 2011
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',choices=('baseline','entry','clean'),default='baseline')
    parser.add_argument('--reset-distance-units',action='store_true')
    parser.add_argument('--device',default='emulator-5554')
    parser.add_argument('--adb',default=str(ROOT/'.runtime/android-sdk/platform-tools/adb'))
    parser.add_argument('--appium-url',default='http://127.0.0.1:4723')
    parser.add_argument('--tasks-config',type=Path,default=ROOT/'resumebench/configs/tasks.json')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'artifacts/maps-2011-preparation')
    args=parser.parse_args(argv);args.output_dir.mkdir(parents=True,exist_ok=True)
    out=Path(tempfile.mkdtemp(prefix='preparation-',dir=args.output_dir.resolve()))
    report={'scope':f'external_maps_{task_id}_preparation','task_id':task_id,'model_calls':0,'passed':False,
            'requested_state':args.state,'reset_distance_units_authorized':args.reset_distance_units,
            'started_at':datetime.now(timezone.utc).isoformat()};device=None
    def event(value):
        with (out/'events.jsonl').open('a') as f:f.write(json.dumps(value,ensure_ascii=False)+'\n')
    try:
        from resumebench.devices.appium import AppiumDevice
        items=json.loads(args.tasks_config.read_text())['tasks'];task=next((t for t in items if t['id']==task_id),None)
        if task is None:task={'id':task_id,'app':PACKAGE,'environment':ENVIRONMENT}
        elif task['app']!=PACKAGE or task['environment']!=ENVIRONMENT:
            raise PreparationError('Registered task differs from the calibrated Maps environment')
        device=AppiumDevice(args.device,adb_path=args.adb,appium_url=args.appium_url,event_callback=event)
        helper=MapsUnitsPreparer(device,out,report,instance=instance)
        report['environment']=device.preflight(task,deadline=helper.deadline)
        helper.run(args.state,reset_distance_units=args.reset_distance_units);report['passed']=True
    except Exception as exc:report['error']={'type':type(exc).__name__,'message':str(exc)}
    finally:
        if device is not None:
            try:device.close();report['session_cleanup']={'status':'ok'}
            except Exception as exc:report['passed']=False;report['session_cleanup']={'status':'error','message':str(exc)}
        report['finished_at']=datetime.now(timezone.utc).isoformat()
        (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'directory':str(out),**report},ensure_ascii=False))
    return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
