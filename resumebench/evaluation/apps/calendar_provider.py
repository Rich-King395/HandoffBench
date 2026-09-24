"""Bounded, read-only CalendarProvider snapshots for private evaluator evidence.

Only four fixed content-query templates are executable. Field encodings preserve
SQL NULL, empty text, literal NULL, punctuation and newlines without ambiguity.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
from pathlib import Path
import re
import shlex
import subprocess
import time

AUTHORITY = "content://com.android.calendar"

CALENDAR_SCHEMA = {"_id": "int", "account_name": "text", "account_type": "text", "name": "text",
                   "calendar_displayName": "text", "calendar_access_level": "int",
                   "calendar_timezone": "text", "ownerAccount": "text", "visible": "int", "sync_events": "int"}
EVENT_SCHEMA = {"_id": "int", "calendar_id": "int", "title": "text", "description": "text",
                "dtstart": "int", "dtend": "int", "eventTimezone": "text", "eventEndTimezone": "text",
                "allDay": "int", "rrule": "text", "rdate": "text", "exrule": "text", "exdate": "text",
                "duration": "text", "original_id": "int", "deleted": "int"}


class ProviderReadError(RuntimeError):
    pass


def encoded_projection(schema):
    projections = []
    for name, kind in schema.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or kind not in {"text", "int"}:
            raise ValueError("Projection schema is not a fixed SQL identifier/type mapping")
        if kind == "text":
            encoded = f"WHEN typeof({name})='text' THEN 'S'||hex(CAST({name} AS BLOB))"
        else:
            encoded = f"WHEN typeof({name})='integer' THEN 'I'||{name}"
        projections.append(f"CASE WHEN {name} IS NULL THEN 'N' {encoded} ELSE 'X' END AS rb_{name}")
    return ":".join(projections)


def parse_encoded_rows(output, schema):
    """Parse only the exact ordered tagged fields, without delimiter guessing."""
    if not isinstance(output, str) or len(output) > 1_000_000:
        raise ProviderReadError("Provider output is unavailable or exceeds the fixture inventory limit")
    if output.strip() == "No result found.":
        return []
    lines = output.strip().splitlines()
    if not lines or len(lines) > 1000:
        raise ProviderReadError("Provider output has no complete bounded row sequence")
    keys = list(schema)
    rows = []
    for index, line in enumerate(lines):
        match = re.fullmatch(r"Row:\s*(\d+) (.+)", line)
        if not match or int(match[1]) != index:
            raise ProviderReadError("Provider row sequence is incomplete, reordered, or malformed")
        parts = match[2].split(", ")
        if len(parts) != len(keys):
            raise ProviderReadError("Provider row has missing, duplicate, or ambiguous fields")
        row = {}
        for name, part in zip(keys, parts):
            marker = f"rb_{name}="
            if not part.startswith(marker):
                raise ProviderReadError("Provider projection aliases or order differ from the request")
            value = part[len(marker):]
            if value == "N":
                decoded = None
            elif schema[name] == "text" and re.fullmatch(r"S(?:[0-9A-F]{2})*", value):
                try:
                    decoded = bytes.fromhex(value[1:]).decode("utf-8", errors="strict")
                except UnicodeError as exc:
                    raise ProviderReadError("Provider text is not valid UTF-8") from exc
            elif schema[name] == "int" and re.fullmatch(r"I(?:0|[1-9]\d*|-[1-9]\d*)", value):
                decoded = int(value[1:])
                if not -(2 ** 63) <= decoded < 2 ** 63:
                    raise ProviderReadError("Provider integer is outside SQLite's signed 64-bit range")
            else:
                raise ProviderReadError("Provider field has an unexpected type or invalid tagged encoding")
            row[name] = decoded
        rows.append(row)
    return rows


class CalendarProviderReader:
    """Inventory one explicit device; all commands are fixed read-only queries."""

    def __init__(self, device, adb, *, report=None, deadline=None):
        if not isinstance(device, str) or not device or any(c.isspace() for c in device):
            raise ValueError("An explicit device serial without whitespace is required")
        if not isinstance(adb, (str, Path)) or not str(adb):
            raise ValueError("adb must be a nonempty path")
        if deadline is not None and (type(deadline) not in (int, float) or not math.isfinite(deadline)):
            raise ValueError("deadline must be a finite absolute monotonic timestamp")
        self.device, self.adb = device, str(adb)
        self.report = report if report is not None else {}
        self.report.setdefault("operations", [])
        self.deadline = time.monotonic() + 60 if deadline is None else deadline

    @staticmethod
    def _validate_query(arguments):
        allowed = []
        for table, schema in (("calendars", CALENDAR_SCHEMA), ("events", EVENT_SCHEMA)):
            prefix = ["content", "query", "--uri", AUTHORITY + "/" + table, "--projection"]
            allowed.extend([prefix + ["count(*) AS rb_count"],
                            prefix + [encoded_projection(schema), "--sort", "_id ASC"]])
        if not isinstance(arguments, list) or arguments not in allowed:
            raise ProviderReadError("Only the fixed full CalendarProvider inventory queries are allowed")

    def shell(self, arguments):
        self._validate_query(arguments)
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise ProviderReadError("Calendar read deadline expired")
        record = {"arguments": list(arguments), "started_at": datetime.now(timezone.utc).isoformat()}
        self.report["operations"].append(record)
        try:
            result = subprocess.run([self.adb, "-s", self.device, "shell", shlex.join(arguments)],
                                    capture_output=True, text=True, timeout=min(30, remaining), check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            record["error_type"] = type(exc).__name__
            raise ProviderReadError("ADB Calendar query failed; inspect recorded operation") from exc
        record.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr,
                      finished_at=datetime.now(timezone.utc).isoformat())
        if result.returncode or result.stderr.strip() or re.search(
                r"(?:Exception|Error while accessing provider|Permission Denial|Unknown URI|Error:|Failure)", result.stdout):
            raise ProviderReadError("Calendar provider operation failed; output must not be parsed as records")
        if time.monotonic() > self.deadline:
            raise ProviderReadError("Calendar query exceeded its deadline")
        return result.stdout

    def _count(self, table):
        output = self.shell(["content", "query", "--uri", AUTHORITY + "/" + table,
                             "--projection", "count(*) AS rb_count"]).strip()
        match = re.fullmatch(r"Row:\s*0 rb_count=(0|[1-9]\d*)", output)
        if not match:
            raise ProviderReadError("Provider did not return one unambiguous count row")
        return int(match[1])

    def _query(self, table, schema):
        before = self._count(table)
        output = self.shell(["content", "query", "--uri", AUTHORITY + "/" + table,
                             "--projection", encoded_projection(schema), "--sort", "_id ASC"])
        rows = parse_encoded_rows(output, schema)
        after = self._count(table)
        if before != len(rows) or after != len(rows):
            raise ProviderReadError("Inventory counts changed or rows are missing; snapshot is invalid")
        return rows

    def inventory(self):
        started = datetime.now(timezone.utc).isoformat()
        calendars = self._query("calendars", CALENDAR_SCHEMA)
        events = self._query("events", EVENT_SCHEMA)
        return {"scope": "calendar_provider_readonly_evidence", "model_calls": 0,
                "query_started_at": started, "query_finished_at": datetime.now(timezone.utc).isoformat(),
                "calendars": calendars, "events": events, "calendar_count": len(calendars), "event_count": len(events)}


def read_calendar_snapshot(adb_path, serial, *, deadline=None):
    """Return typed data or a structured error, with every attempted query logged.

    ``deadline`` is an absolute monotonic timestamp. The default total budget is
    60 seconds; each subprocess is bounded by the smaller of 30 seconds and the
    remaining budget. This function never reads credentials or imports Agents.
    """
    report = {"operations": []}
    started = datetime.now(timezone.utc).isoformat()
    common = {"source_authority": AUTHORITY, "scope": "calendar_provider_readonly_evidence", "model_calls": 0}
    try:
        reader = CalendarProviderReader(serial, adb_path, report=report, deadline=deadline)
        snapshot = reader.inventory()
        return {**common, **snapshot, "status": "ok", "operations": report["operations"]}
    except Exception as exc:
        return {**common, "status": "error", "reason": str(exc), "error_type": type(exc).__name__,
                "query_started_at": started, "query_finished_at": datetime.now(timezone.utc).isoformat(),
                "operations": report["operations"]}
