"""Bounded ContactsProvider reads for private initial/terminal evidence.

This Android provider rejects SQL projection expressions. Fixed plain projections
are parsed strictly; comma/newline ambiguity is an error. Every apparent NULL is
proved by a read-only per-row IS NULL selection, so literal 'NULL' is never
mistaken for SQL NULL. Two full inventories and independent ID lists reject
observed concurrent changes; these queries are not a SQLite transaction.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
from pathlib import Path
import re
import shlex
import subprocess
import time

AUTHORITY = "content://com.android.contacts"
MAX_ROWS = 1000
MAX_OUTPUT = 1_000_000
CONTACT_SCHEMA = {"_id": "int", "display_name": "text", "starred": "int", "has_phone_number": "int"}
RAW_CONTACT_SCHEMA = {"_id": "int", "contact_id": "int", "account_name": "text",
                      "account_type": "text", "deleted": "int"}
# Generic Data columns are retained as CLI text. This interface cannot prove
# their underlying SQLite type; evaluators explicitly accept canonical type IDs.
DATA_SCHEMA = {"_id": "int", "raw_contact_id": "int", "contact_id": "int", "mimetype": "text",
               **{f"data{i}": "scalar" for i in range(1, 15)}, "data15_is_null": "int"}
TABLES = {"contacts": CONTACT_SCHEMA, "raw_contacts": RAW_CONTACT_SCHEMA, "data": DATA_SCHEMA}
COUNTS = {"contacts": "contact_count", "raw_contacts": "raw_contact_count", "data": "data_count"}


class ContactsProviderReadError(RuntimeError):
    pass


def plain_projection(schema):
    names = []
    for name, kind in schema.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or kind not in {"int", "text", "scalar"}:
            raise ValueError("Projection requires fixed SQL identifiers and supported types")
        names.append("data15" if name == "data15_is_null" else name)
    return ":".join(names)


def parse_plain_rows(output, schema):
    """Return rows plus unproved NULL columns; callers must verify the masks.

    Standalone parsed rows are deliberately not complete evaluator evidence.
    Text containing a comma, CR, LF, or an ambiguous literal NULL is unsupported.
    Empty text remains distinct from SQL NULL. IDs/flags use strict integers.
    """
    if not isinstance(output, str) or len(output) > MAX_OUTPUT:
        raise ContactsProviderReadError("Contacts output is unavailable or exceeds the inventory limit")
    if output in ("No result found.", "No result found.\n"):
        return [], []
    body = output[:-1] if output.endswith("\n") else output
    lines = body.split("\n")
    if not body or len(lines) > MAX_ROWS or "\r" in body:
        raise ContactsProviderReadError("Contacts output has no bounded unambiguous row sequence")
    rows, masks = [], []
    for index, line in enumerate(lines):
        match = re.fullmatch(r"Row:\s*(\d+) (.+)", line)
        if not match or int(match[1]) != index:
            raise ContactsProviderReadError("Contacts row sequence is malformed, multiline, or incomplete")
        parts = match[2].split(", ")
        if len(parts) != len(schema):
            raise ContactsProviderReadError("Contacts row has missing or ambiguous projected fields")
        row, null_columns = {}, []
        for (name, kind), part in zip(schema.items(), parts):
            column = "data15" if name == "data15_is_null" else name
            marker = column + "="
            if not part.startswith(marker):
                raise ContactsProviderReadError("Contacts projection names or field order changed")
            value = part[len(marker):]
            if "," in value:
                raise ContactsProviderReadError("Contacts text containing commas is outside the evidence contract")
            if value == "NULL":
                null_columns.append(column)
                decoded = 1 if name == "data15_is_null" else None
            elif name == "data15_is_null":
                decoded = 0
            elif kind == "int":
                if not re.fullmatch(r"(?:0|[1-9]\d*|-[1-9]\d*)", value):
                    raise ContactsProviderReadError("Contacts integer has malformed representation")
                decoded = int(value)
                if not -(2 ** 63) <= decoded < 2 ** 63:
                    raise ContactsProviderReadError("Contacts integer is outside the signed 64-bit range")
            else:
                decoded = value
            row[name] = decoded
        rows.append(row)
        masks.append(null_columns)
    return rows, masks


def _identities(rows):
    identities = [row["_id"] for row in rows]
    if (any(type(value) is not int or value <= 0 for value in identities)
            or identities != sorted(set(identities))):
        raise ContactsProviderReadError("Contacts inventory identities are missing, repeated, or reordered")
    return identities


class ContactsProviderReader:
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
        if isinstance(arguments, list):
            for table, schema in TABLES.items():
                prefix = ["content", "query", "--uri", AUTHORITY + "/" + table, "--projection"]
                if arguments in (prefix + ["_id", "--sort", "_id ASC"],
                                 prefix + [plain_projection(schema), "--sort", "_id ASC"]):
                    return
                if (len(arguments) == 8 and arguments[:5] == prefix and arguments[5:7] == ["_id", "--where"]
                        and isinstance(arguments[7], str)):
                    parts = arguments[7].split(" AND ")
                    columns = plain_projection(schema).split(":")
                    if (len(parts) > 1 and re.fullmatch(r"_id=[1-9]\d*", parts[0])
                            and len(set(parts[1:])) == len(parts[1:])
                            and all(part in [column + " IS NULL" for column in columns if column != "_id"]
                                    for part in parts[1:])):
                        return
        raise ContactsProviderReadError("Only fixed inventories, ID lists, and bounded row NULL proofs are allowed")

    def shell(self, arguments):
        self._validate_query(arguments)
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise ContactsProviderReadError("Contacts read deadline expired")
        record = {"arguments": list(arguments), "started_at": datetime.now(timezone.utc).isoformat()}
        self.report["operations"].append(record)
        try:
            result = subprocess.run([self.adb, "-s", self.device, "shell", shlex.join(arguments)],
                                    capture_output=True, text=True, timeout=min(30, remaining), check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            record["error_type"] = type(exc).__name__
            raise ContactsProviderReadError("ADB Contacts query failed; inspect recorded operation") from exc
        record.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr,
                      finished_at=datetime.now(timezone.utc).isoformat())
        if result.returncode or result.stderr.strip() or re.search(
                r"(?:Exception|Error while accessing provider|Permission Denial|Unknown URI|Error:|Failure)", result.stdout):
            raise ContactsProviderReadError("Contacts provider operation failed; do not parse it as records")
        if time.monotonic() > self.deadline:
            raise ContactsProviderReadError("Contacts query exceeded its deadline")
        return result.stdout

    def _ids(self, table):
        output = self.shell(["content", "query", "--uri", AUTHORITY + "/" + table,
                             "--projection", "_id", "--sort", "_id ASC"])
        rows, _ = parse_plain_rows(output, {"_id": "int"})
        return _identities(rows)

    def _rows(self, table, schema):
        output = self.shell(["content", "query", "--uri", AUTHORITY + "/" + table,
                             "--projection", plain_projection(schema), "--sort", "_id ASC"])
        rows, masks = parse_plain_rows(output, schema)
        _identities(rows)
        for row, null_columns in zip(rows, masks):
            if null_columns:
                selection = " AND ".join([f"_id={row['_id']}"] + [column + " IS NULL" for column in null_columns])
                proof = self.shell(["content", "query", "--uri", AUTHORITY + "/" + table,
                                    "--projection", "_id", "--where", selection])
                confirmed, _ = parse_plain_rows(proof, {"_id": "int"})
                if confirmed != [{"_id": row["_id"]}]:
                    raise ContactsProviderReadError("Literal NULL, disappearing row, or changed NULL mask makes evidence ambiguous")
        return rows

    def inventory(self):
        started = datetime.now(timezone.utc).isoformat()
        before = {table: self._ids(table) for table in TABLES}
        first = {table: self._rows(table, schema) for table, schema in TABLES.items()}
        middle = {table: self._ids(table) for table in TABLES}
        second = {table: self._rows(table, schema) for table, schema in TABLES.items()}
        after = {table: self._ids(table) for table in TABLES}
        identities = {table: _identities(rows) for table, rows in first.items()}
        if before != identities or middle != identities or after != identities or first != second:
            raise ContactsProviderReadError("Contacts changed during inventory or rows are missing")
        return {"query_started_at": started, "query_finished_at": datetime.now(timezone.utc).isoformat(),
                "consistency": "two_matching_inventories_with_id_brackets_and_null_proofs", **first,
                **{COUNTS[table]: len(ids) for table, ids in identities.items()}}


def read_contacts_snapshot(adb_path, serial, *, deadline=None):
    """Return private data or structured error; no model calls or mutations.

    A normal one-contact/name/phone/email fixture uses 23 read-only queries.
    Default overall deadline is 60 seconds; callers may pass a finite absolute
    monotonic deadline. Plain CLI text does not expose SQLite storage types.
    """
    report = {"operations": []}
    started = datetime.now(timezone.utc).isoformat()
    common = {"source_authority": AUTHORITY, "scope": "contacts_provider_readonly_evidence", "model_calls": 0}
    try:
        reader = ContactsProviderReader(serial, adb_path, report=report, deadline=deadline)
        return {**common, **reader.inventory(), "status": "ok", "operations": report["operations"]}
    except Exception as exc:
        return {**common, "status": "error", "reason": str(exc), "error_type": type(exc).__name__,
                "query_started_at": started, "query_finished_at": datetime.now(timezone.utc).isoformat(),
                "operations": report["operations"]}
