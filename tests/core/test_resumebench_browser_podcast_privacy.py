"""New stored evidence must never enter Agent observations or action history."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.core.runner import RunRecorder


class Device:
    adb_path, serial = 'unused-adb', 'fake-device'

    def capture(self, directory, deadline=None):
        Path(directory).mkdir(parents=True)
        state = {'xml': '<hierarchy><node text="Public screen" /></hierarchy>',
                 'activity': ['example/example.Main']}
        (Path(directory) / 'state.json').write_text(json.dumps(state))
        return state


class EvidencePrivacyTests(unittest.TestCase):
    def test_evaluator_has_business_proof_but_agent_has_only_public_capture(self):
        for app, task, module, key in (
            ('com.android.chrome', 2082, 'chrome', 'chrome_snapshot'),
            ('de.danoeh.antennapod', 2085, 'antennapod', 'antennapod_snapshot'),
        ):
            with self.subTest(app=app), tempfile.TemporaryDirectory() as tmp:
                record = RunRecorder(Path(tmp)/'run', task_app=app, task_id=task)
                with patch(f'resumebench.evaluation.apps.{module}.read_{module}_snapshot',
                           return_value={'status': 'ok', 'private_marker': 'hidden'}) as read:
                    first = record.capture(Device(), actor='evaluator', phase='takeover')
                    self.assertEqual(first[key]['private_marker'], 'hidden')
                    count = read.call_count
                    public = record.capture(Device(), actor='agent', phase='resume')
                    self.assertNotIn(key, public)
                    self.assertEqual(read.call_count, count)
                    self.assertNotIn('hidden', (record.directory/'observations/000001/state.json').read_text())
                    self.assertTrue((record.directory/f'private/000001/{key}.json').is_file())

    def test_read_error_is_retained_as_error_not_success_or_empty_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = RunRecorder(Path(tmp)/'run', task_app='de.danoeh.antennapod', task_id=2085)
            with patch('resumebench.evaluation.apps.antennapod.read_antennapod_snapshot',
                       side_effect=TimeoutError('private database unavailable')):
                evidence = record.capture(Device(), actor='evaluator', phase='takeover')
            self.assertEqual(evidence['antennapod_snapshot']['status'], 'error')
            self.assertNotIn('tables', evidence['antennapod_snapshot'])


if __name__ == '__main__':
    unittest.main()
