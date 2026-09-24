"""Synthetic Fossify File Manager recipes, used only by external preparation."""

from resumebench.core.instances import instances_for_source
from scripts.file_fixture import instance_file_spec

PACKAGE = "org.fossify.filemanager"
VERSION = "1.6.1"
FIXTURES = {
    2014: {
        "files": {
            "Inbox/flight.txt": "Flight booking: AB123.",
            "Inbox/hotel.txt": "Hotel booking: Bay Inn.",
            "Inbox/keep.txt": "Keep this file here.",
            "Archive/archive-note.txt": "Existing archive.",
        },
        "directories": [".", "Inbox", "Archive"],
        "allowed_paths": ["Inbox/flight.txt", "Inbox/hotel.txt", "Inbox/keep.txt",
                          "Archive/archive-note.txt", "Archive/flight.txt", "Archive/hotel.txt"],
    },
    2015: {
        "files": {"draft.txt": "Meeting review draft.", "keep.txt": "Keep this file unchanged."},
        "directories": ["."],
        "allowed_paths": ["draft.txt", "review.txt", "keep.txt"],
    },
}

for _record in instances_for_source(2015):
    FIXTURES[_record["task_id"]] = instance_file_spec(_record, source_task_id=2015)
