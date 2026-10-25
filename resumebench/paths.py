"""Package locations shared by runtime entry points and evidence readers.

User-supplied suites still resolve references relative to their own files.
These paths describe the bundled source tree and default experiment outputs.
"""

from pathlib import Path
import re


PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent
CONFIG_DIR = PACKAGE_ROOT / "configs"
SCHEMA_DIR = PACKAGE_ROOT / "schemas"


def experiment_name(agent, modes, task_ids, *, budget, run_id):
    """Name one invocation without reading credentials or creating directories.

    Task count is the number of distinct selected tasks, not trial count.
    ``run_id`` is the caller's timestamp plus random suffix; existing output
    creation retains its exclusive-create behavior to prevent overwrites.
    """
    for value, label in ((agent, "agent"), (run_id, "run_id")):
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", value):
            raise ValueError(f"{label} must be a safe nonempty directory-name token")
    if type(budget) is not int or budget < 0:
        raise ValueError("budget must be a nonnegative integer")
    order = ("no_takeover", "takeover", "replay", "check_device")
    if (not isinstance(modes, (list, tuple)) or not modes
            or any(not isinstance(mode, str) or mode not in order for mode in modes)):
        raise ValueError("Experiment modes must be a nonempty sequence of supported modes")
    if (not isinstance(task_ids, (list, tuple)) or not task_ids
            or any(type(task_id) is not int or task_id <= 0 for task_id in task_ids)):
        raise ValueError("Experiment task IDs must be positive integers")
    selected = set(modes)
    mode_name = "+".join(mode for mode in order if mode in selected)
    model_name = "no_model" if selected <= {"replay", "check_device"} else agent
    return f"{model_name}_{mode_name}_{len(set(task_ids))}tasks_{budget}steps_{run_id}"


def python_sources():
    """Include every maintained module in source-provenance records."""
    return sorted(PACKAGE_ROOT.rglob("*.py"))
