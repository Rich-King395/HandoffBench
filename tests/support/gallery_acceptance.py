"""Run Gallery engineering acceptance only, with explicit fixture resets.

Each attempt has a new output directory. Failures stop the batch and remain
in its record. This command never imports a model adapter or supplies a key.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "artifacts/resumebench-tasks-gallery-20260919/gallery"
sys.path.insert(0, str(ROOT))
from resumebench.evaluation.apps.gallery_evidence import read_gallery_snapshot, evaluate_gallery
from scripts.gallery.fixtures import file_rule


def run_recorded_command(py, arguments, out, label, report, *, timeout=600):
    record = {'label':label, 'arguments':[str(x) for x in arguments], 'status':'attempted'}
    report['operations'].append(record)

    def retain(stdout, stderr):
        def text(value):
            return value.decode('utf-8', errors='replace') if isinstance(value, bytes) else (value or '')
        (out/(label+'.stdout.txt')).write_text(text(stdout))
        (out/(label+'.stderr.txt')).write_text(text(stderr))

    try:
        result = subprocess.run([str(py), *map(str, arguments)], cwd=ROOT,
                                capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        retain(exc.stdout, exc.stderr)
        record.update(status='timeout', timeout_seconds=timeout,
                      error={'type':type(exc).__name__, 'message':'Command deadline exceeded'})
        raise RuntimeError(label+' timed out; partial output retained; inspect device/session before another run') from exc
    except OSError as exc:
        retain('', str(exc))
        record.update(status='error', error={'type':type(exc).__name__, 'message':str(exc)})
        raise
    retain(result.stdout, result.stderr)
    record.update(returncode=result.returncode, status='completed' if result.returncode==0 else 'error')
    if result.returncode:
        print(result.stdout[-3000:], result.stderr[-2000:], flush=True)
        raise RuntimeError(label+' failed; inspect preserved output')
    return result


def verify_replay_business(adb, tid, prepared, out, index):
    record = {'scope':'external_replay_business_verification', 'model_calls':0,
              'expected':'initial_media_unchanged' if tid==2018 else 'saved_goal'}
    try:
        snapshot = read_gallery_snapshot(str(adb),'emulator-5554',f'/sdcard/ResumeBench/{tid}')
        record['evidence'] = snapshot
        state = {'gallery':snapshot,'initial_gallery':prepared['final_gallery_evidence']}
        record['verdict'] = evaluate_gallery(file_rule(tid,goal=(tid==2019)),state)
    except Exception as exc:
        record['verdict'] = {'status':'error'}
        record['error'] = {'type':type(exc).__name__,'message':str(exc)}
    finally:
        (out/f'replay-{index}-business.json').write_text(json.dumps(record,indent=2)+'\n')
    if record['verdict']['status']!='true':
        raise RuntimeError(f'Replay {index} business state was not verified; evidence retained')
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--task-id', type=int, choices=(2018, 2019), required=True)
    parser.add_argument('--fixture-manifest', type=Path, required=True)
    parser.add_argument('--tasks-config', type=Path, default=HERE/'suite/tasks.json')
    args = parser.parse_args()
    tid = args.task_id
    base = HERE
    out = base/'acceptance'/f'{tid}-{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")}'
    out.mkdir(parents=True)
    py = ROOT/'.runtime/appium-venv/bin/python'
    adb = ROOT/'.runtime/android-sdk/platform-tools/adb'
    suite = args.tasks_config.resolve()
    manifest = args.fixture_manifest.resolve()
    report = {'scope':'engineering_acceptance_not_model_evaluation', 'model_calls':0,
              'task_id':tid, 'operations':[], 'passed':False, 'fixture_manifest':str(manifest),
              'reference_plans':{}}

    def command(label, arguments):
        print('START', tid, label, flush=True)
        result = run_recorded_command(py, arguments, out, label, report)
        print('PASS', tid, label, flush=True)
        return result

    def prepare(label, state):
        command(label, [f'scripts/gallery/prepare_gallery_{tid}.py', '--state',state,
            '--reset-owned-files','--fixture-manifest',manifest,'--tasks-config',suite,
            '--output-dir',out/label])
        found = list((out/label).glob('preparation-*/result.json'))
        if len(found)!=1:
            raise RuntimeError('Expected one preparation receipt')
        return json.loads(found[0].read_text())

    try:
        for mode in ('no_takeover','takeover'):
            prepare(mode+'-prepare','baseline')
            plan = ROOT/'scripts/gallery/reference'/f'{tid}-{mode}.json'
            plan_bytes = plan.read_bytes()
            report['reference_plans'][mode] = {'path':str(plan),
                'sha256':hashlib.sha256(plan_bytes).hexdigest()}
            (out/f'{mode}-reference-plan.json').write_bytes(plan_bytes)
            command(mode+'-reference', ['scripts/run_resumebench_reference.py',
                '--plan',plan,'--tasks-config',suite,
                '--output-dir',out/(mode+'-reference')])
        scenario = 'gallery_2018_browse_weekend' if tid==2018 else 'gallery_2019_finish_rotation'
        for i in range(1,4):
            prepared = prepare(f'replay-{i}-prepare','entry')
            command(f'replay-{i}', ['main.py','--mode','takeover','--scenario',scenario,
                '--replay-takeover','--tasks-config',suite,'--device','emulator-5554',
                '--adb',adb,'--output-dir',out/f'replay-{i}'])
            verify_replay_business(adb, tid, prepared, out, i)
        prepare('final-reset','baseline')
        report['passed']=True
    except Exception as exc:
        report['error']={'type':type(exc).__name__,'message':str(exc)}
    finally:
        (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'directory':str(out),'task_id':tid,'passed':report['passed'],
                          'error':report.get('error'),'model_calls':0}),flush=True)
    return 0 if report['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
