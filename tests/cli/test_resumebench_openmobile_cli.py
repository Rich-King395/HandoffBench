"""OpenMobile follows the existing CLI two-mode dispatch and source freezing."""
from unittest.mock import patch
from tests.cli import test_resumebench_cloud_cli as shared_cases


class OpenMobileCliTests(shared_cases.CloudCliTests):
    def setUp(self):
        patcher=patch.object(shared_cases,'PROVIDERS',(('openmobile','OpenMobileAgent','OpenMobile-2-9B'),))
        patcher.start();self.addCleanup(patcher.stop)
