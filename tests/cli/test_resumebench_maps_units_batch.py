"""The new combined baseline must select and verify its task component."""
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from resumebench.environments import baseline
from resumebench.core.numbering import retired_instances
from scripts import run_resumebench_batch as batch
from tests.cli.environment_fixtures import baseline_file


class MapsUnitsBatchContextTests(unittest.TestCase):
    def test_v2_context_is_required_and_checked_against_restore_receipt(self):
        plan={'environment':{'baseline':{'profile':'full_suite_v2'}}}
        trial={'task_id':2201,'environment':{'task_context':{'task_id':2201,'component':'catalog_v14'}}}
        expected={'task_id':2201,'component':'catalog_v14'}
        self.assertEqual(batch.environment_task_context(plan,trial),expected)
        backend=Mock(task_context=expected)
        batch.select_environment_task_context(SimpleNamespace(backend=backend),plan,trial)
        backend.set_task_context.assert_called_once_with(2201)
        batch.verify_environment_task_context({'backend':{'task_context':expected}},plan,trial)
        for receipt in ({},{'backend':{'task_context':{'task_id':2201,'component':'catalog_v13'}}}):
            with self.assertRaises(batch.BatchError):
                batch.verify_environment_task_context(receipt,plan,trial)
        for mutate in (lambda t:t['environment'].clear(),
                       lambda t:t['environment']['task_context'].update(component='catalog_v13')):
            changed=deepcopy(trial);mutate(changed)
            with self.assertRaises(batch.BatchError):
                batch.environment_task_context(plan,changed)

    def test_v2_all_plan_binds_all_179_tasks_and_both_new_instances(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);manifest=baseline_file(root,profile='full_suite_v2')
            # V2 is immutable; later Gallery/Chrome/Weather additions require newer profiles.
            task_ids=sorted(set(baseline.profile_contract('full_suite_v2')['allowed_task_ids']) - set(retired_instances()))
            args=batch.parser().parse_args(['--tasks', *map(str, task_ids), '--task-id-space','legacy',
                '--environment-baseline',str(manifest),
                '--device','emulator-5998','--output-dir',str(root/'batch')])
            plan,_=batch.build_plan(args)
            self.assertEqual(len(plan['task_ids']),179)
            self.assertEqual(len(plan['trials']),358)
            for trial in plan['trials']:
                expected={'task_id':trial['task_id'], 'component':baseline.full_suite_component_for_task(trial['task_id'],'full_suite_v2')}
                self.assertEqual(trial['environment'].get('task_context'),expected)
                self.assertEqual(batch.environment_task_context(plan,trial),expected)
            self.assertEqual({t['instance_id'] for t in plan['trials'] if t['task_id'] in {2201,2202}},{202,203})
            self.assertFalse((root/'batch').exists())
            all_args=batch.parser().parse_args(['--all','--environment-baseline',str(manifest),
                '--device','emulator-5998','--output-dir',str(root/'batch')])
            with self.assertRaisesRegex(batch.BatchError,'outside'):
                batch.build_plan(all_args)
            (root/'old').mkdir()
            old=baseline_file(root/'old',profile='full_suite_v1')
            args.environment_baseline=old
            with self.assertRaisesRegex(batch.BatchError,'outside'):
                batch.build_plan(args)


if __name__=='__main__':
    unittest.main()
