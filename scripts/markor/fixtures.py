"""Synthetic Markor file recipes, used only by external preparation."""

from resumebench.core.instances import instances_for_source
from scripts.file_fixture import instance_file_spec

PACKAGE = "net.gsantner.markor"
VERSION = "2.10.9"
FIXTURES = {
    2142: {
        "files": {"draft.txt": "Meeting notes: bring the agenda.", "keep.txt": "Keep this note unchanged."},
        "directories": ["."],
        "allowed_paths": ["draft.txt", "meeting.txt", "keep.txt"],
    },
    2012: {
        "files": {"keep.txt": "Keep this note unchanged."},
        "directories": ["."],
        "allowed_paths": ["keep.txt", "trip.txt"],
    },
    2013: {
        "files": {"packing.txt": "Passport, charger.", "weekend.txt": "Buy fruit."},
        "directories": ["."],
        "allowed_paths": ["packing.txt", "weekend.txt"],
    },
}

for _source in (2012, 2013):
    for _record in instances_for_source(_source):
        FIXTURES[_record["task_id"]] = instance_file_spec(_record, source_task_id=_source)
