"""Explicit offline baseline verifier; no device settings are changed."""
from resumebench.evaluation.apps.translate import (
    offline_assets,
    verify_offline_environment as _verify,
)


def verify_offline_environment(adb_path, serial, *, deadline=None):
    return {'passed': True, **_verify(adb_path, serial, deadline=deadline)}
