"""UI-Venus uses the same CLI, two-mode Runner dispatch and offline plan."""
from unittest.mock import patch
from tests.cli import test_resumebench_cloud_cli as shared_cases


class UIVenusCliTests(shared_cases.CloudCliTests):
    def setUp(self):
        patcher=patch.object(shared_cases,'PROVIDERS',(('ui_venus','UIVenusAgent','UI-Venus-2-9B'),))
        patcher.start();self.addCleanup(patcher.stop)
