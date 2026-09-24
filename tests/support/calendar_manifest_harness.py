"""Serial external fixture preparation, replay, and fixed-budget Agent pair.

Read the explicit experiment JSON. Every attempt is retained. Preparation and
replay failures stop; real Agent failures remain results and do not trigger a
retry, repair, budget extension or hidden model action.
"""
import argparse,json,subprocess,hashlib,sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
P=ROOT/'artifacts/resumebench-p2-expansion-20260918T160642Z'
PY=ROOT/'.runtime/appium-venv/bin/python';ADB=ROOT/'.runtime/android-sdk/platform-tools/adb'
TOKEN='@previous_fixture_manifest'


class ManifestChainError(ValueError):
    pass


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_receipt(result_path, *, expected_state=None):
    """Verify a successful complete preparation; never infer IDs from titles."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0,str(ROOT))
    from scripts.calendar.calendar_delete_fixture import validate_manifest,assert_delete_fixture
    from scripts.calendar.prepare_calendar_2010 import assert_initial
    result_path=Path(result_path)
    manifest_path=result_path.with_name('fixture_manifest.json')
    if result_path.is_symlink() or manifest_path.is_symlink():
        raise ManifestChainError('Preparation receipt and manifest must be regular files, not symlinks')
    report=json.loads(result_path.read_text())
    if (not isinstance(report,dict) or report.get('passed') is not True
            or type(report.get('task_id')) is not int or report['task_id']!=2010
            or report.get('scope')!='fixture_preparation_not_agent_evaluation'
            or not isinstance(report.get('session_cleanup'),dict)
            or report['session_cleanup'].get('status')!='ok' or report.get('error')):
        raise ManifestChainError('Preparation receipt must prove task 2010 passed with successful session cleanup')
    state=report.get('requested_state')
    if state not in ('entry','baseline') or (expected_state is not None and state!=expected_state):
        raise ManifestChainError('Preparation receipt has an unexpected requested state')
    if report.get('final_check')!='calendar_2010_'+('entry' if state=='entry' else 'home'):
        raise ManifestChainError('Preparation receipt lacks its expected final UI guard')
    manifest=json.loads(manifest_path.read_text())
    if not isinstance(manifest,dict) or manifest.get('stage')!='complete' or report.get('fixture_manifest')!=manifest:
        raise ManifestChainError('Manifest must be complete and identical to the successful preparation report')
    validate_manifest(manifest,serial='emulator-5554')
    inventory=report.get('final_inventory')
    if not isinstance(inventory,dict):
        raise ManifestChainError('Successful preparation requires its complete final provider inventory')
    assert_initial(inventory)
    _,owned=assert_delete_fixture(inventory,manifest,serial='emulator-5554')
    if owned!=manifest['original_events']:
        raise ManifestChainError('Prepared provider rows do not exactly match the original manifest rows')
    return report,manifest_path.resolve(),manifest


class CalendarManifestChain:
    """Experiment-side ownership cursor; no device calls, Agent state or retries."""
    def __init__(self,spec,out,experiment_dir):
        if type(spec.get('task_id')) is not int or spec['task_id']!=2010:
            raise ManifestChainError('Manifest chaining is restricted to Calendar task 2010')
        source=spec.get('initial_fixture_manifest')
        if not isinstance(source,str) or not source.strip():
            raise ManifestChainError('initial_fixture_manifest must explicitly name a successful preparation')
        source=Path(source).expanduser()
        if not source.is_absolute():source=Path(experiment_dir)/source
        if source.name!='fixture_manifest.json':
            raise ManifestChainError('Initial source must be a fixture_manifest.json, not a directory or report')
        report,path,manifest=read_receipt(source.with_name('result.json'))
        self.current=path;self.sha256=digest(path)
        self.chain=Path(out)/'manifest_chain.jsonl'
        # Existing experiments require an explicit new output directory. Do not
        # discover a recovery point by modification time or reuse stale cursors.
        record=self._record('initial',None,None,path,manifest,path.with_name('result.json'))
        with self.chain.open('x',encoding='utf-8') as stream:
            stream.write(json.dumps(record,ensure_ascii=False)+'\n');stream.flush();os.fsync(stream.fileno())

    def _record(self,label,previous,previous_sha,path,manifest,result_path):
        return {'label':label,'scope':'external_fixture_manifest_chain_not_agent_input','task_id':2010,
                'previous_manifest':str(previous) if previous else None,'previous_sha256':previous_sha,
                'manifest':str(path),'manifest_sha256':digest(path),
                'preparation_result':str(result_path),'result_sha256':digest(result_path),
                'calendar_id':manifest['calendar']['_id'],
                'event_ids':{key:row['_id'] for key,row in manifest['original_events'].items()}}

    def arguments(self,arguments,expected_state):
        args=list(map(str,arguments))
        helper=(ROOT/args[0]).resolve() if args else None
        if helper!=(ROOT/'scripts/calendar/prepare_calendar_2010.py').resolve():
            raise ManifestChainError('Manifest preparation must use the task-2010 helper')
        # Reject argparse abbreviations and duplicate/equals forms before the
        # helper can act using a different manifest than the recorded cursor.
        value_flags={'--state','--fixture-manifest','--device','--adb','--appium-url','--tasks-config'}
        switch_flags={'--seed-test-events','--remove-test-events'}
        parsed={};index=1
        while index<len(args):
            flag=args[index]
            if flag not in value_flags|switch_flags or flag in parsed:
                raise ManifestChainError('Chained preparation arguments must be explicit, unique supported flags')
            if flag in value_flags:
                if index+1>=len(args) or args[index+1].startswith('--'):
                    raise ManifestChainError('Chained preparation flag is missing its value')
                parsed[flag]=args[index+1];index+=2
            else:
                parsed[flag]=True;index+=1
        required={'--state':expected_state,'--fixture-manifest':TOKEN}
        for flag,value in required.items():
            if parsed.get(flag)!=value:
                raise ManifestChainError(f'{flag} must occur once with the explicit expected value')
        for flag in ('--seed-test-events','--remove-test-events'):
            if parsed.get(flag) is not True:raise ManifestChainError(f'Chained reset requires exactly one {flag}')
        if args.count(TOKEN)!=1:
            raise ManifestChainError('Exactly one standalone manifest token is required')
        if parsed.get('--device','emulator-5554')!='emulator-5554':
            raise ManifestChainError('Manifest preparation must use the evaluation emulator')
        if digest(self.current)!=self.sha256:
            raise ManifestChainError('Original manifest changed after it was verified')
        return [str(self.current) if arg==TOKEN else arg for arg in args]

    def advance(self,path,label,expected_state):
        path=Path(path).resolve()
        results=list(path.rglob('result.json'))
        if len(results)!=1 or results[0].parent.parent!=path or not results[0].parent.name.startswith('preparation-'):
            raise ManifestChainError('Each new command directory must contain exactly one direct preparation receipt')
        report,new_path,manifest=read_receipt(results[0],expected_state=expected_state)
        if (report.get('source_manifest')!=str(self.current)
                or report.get('seed_test_events_authorized') is not True
                or report.get('remove_test_events_authorized') is not True
                or report.get('resume_partial_seed_authorized') is not False):
            raise ManifestChainError('Preparation did not acknowledge the exact prior manifest and reset authorization')
        if digest(self.current)!=self.sha256:
            raise ManifestChainError('Preparation unexpectedly modified its source manifest')
        record=self._record(label,self.current,self.sha256,new_path,manifest,results[0])
        # Append durable provenance before advancing the in-memory cursor.
        with self.chain.open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(record,ensure_ascii=False)+'\n');stream.flush();os.fsync(stream.fileno())
        self.current=new_path;self.sha256=record['manifest_sha256']


def run_experiment(spec,*,experiment_dir=P):
    out=P/spec['directory'];out.mkdir(parents=True,exist_ok=True)
    chain=CalendarManifestChain(spec,out,experiment_dir) if 'initial_fixture_manifest' in spec else None
    if chain is None and any(TOKEN in list(map(str,spec.get(key,[]))) for key in ('prepare_entry','prepare_baseline')):
        raise ManifestChainError('Manifest placeholder requires an explicit initial_fixture_manifest')
    def command(label,arguments,required=True,prepare_state=None):
        path=out/label
        path.mkdir(parents=True,exist_ok=False)
        if chain is not None and prepare_state:
            arguments=chain.arguments(arguments,prepare_state)
        cmd=[str(PY),*map(str,arguments),'--output-dir',str(path)]
        with (path/'command.log').open('w') as log:
            log.write(json.dumps(cmd)+'\n');log.flush()
            completed=subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        print(json.dumps({'label':label,'exit':completed.returncode,'log':str(path/'command.log')}),flush=True)
        if required and completed.returncode:raise SystemExit(completed.returncode)
        if chain is not None and prepare_state:
            try:
                chain.advance(path,label,prepare_state)
            except Exception as exc:
                (path/'manifest_chain_error.json').write_text(json.dumps({'type':type(exc).__name__,
                    'message':str(exc),'previous_manifest':str(chain.current),'previous_sha256':chain.sha256},indent=2)+'\n')
                raise
    base=['main.py','--device','emulator-5554','--adb',ADB]
    for i in range(1,spec.get('replays',3)+1):
        command(f'prepare-replay-{i}',spec['prepare_entry'],prepare_state='entry')
        command(f'replay-{i}',base+['--mode','takeover','--scenario',spec['scenario'],'--replay-takeover'])
    if spec.get('agent_pair',True) and 'normal' in spec.get('modes',['normal','takeover']):
        command('prepare-normal',spec['prepare_baseline'],prepare_state='baseline')
        command('normal',base+['--mode','no_takeover','--start-id',spec['task_id'],'--end-id',spec['task_id'],'--max-decisions','40'],False)
    if spec.get('agent_pair',True) and 'takeover' in spec.get('modes',['normal','takeover']):
        command('prepare-takeover',spec['prepare_baseline'],prepare_state='baseline')
        command('takeover',base+['--mode','takeover','--scenario',spec['scenario'],'--prefix-max-decisions','20','--resume-max-decisions','20'],False)
    return out


def main():
    parser=argparse.ArgumentParser();parser.add_argument('experiment',type=Path);args=parser.parse_args()
    spec=json.loads(args.experiment.read_text())
    run_experiment(spec,experiment_dir=args.experiment.resolve().parent)
if __name__=='__main__':main()
