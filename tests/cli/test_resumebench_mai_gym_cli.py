"""MAI-Gym uses existing two-mode dispatch and source-freezing machinery."""
from unittest.mock import patch
from tests.cli import test_resumebench_cloud_cli as shared_cases

class MAIGymCliTests(shared_cases.CloudCliTests):
    def setUp(self):
        patcher=patch.object(shared_cases,'PROVIDERS',(('mai_gym','MAIGymAgent','MAI-Gym-9B'),))
        patcher.start();self.addCleanup(patcher.stop)
