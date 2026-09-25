"""Private reading-list evidence for Wikipedia schema 35 (50608-r-2026-09-15).

Only ReadingList and ReadingListPage are read from SQLite, in one readonly
transaction. Task 2033 additionally reads three appearance preference keys.
Wikipedia's ReadingListPage.kt defines statuses 0/1/3 as queued/saved/forced
save and 2 as queued deletion. Membership, not offline-download completion,
is the task outcome. Article identity is (wiki, lang, namespace, apiTitle).
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import math
import re
import shlex
import subprocess
import time

from resumebench.core.instances import instances_for_source, semantic_digest

from .wikipedia_preferences import (read_appearance_preferences, valid_appearance,
    INITIAL_APPEARANCE, CHECKPOINT_APPEARANCE, GOAL_APPEARANCE)

SOURCE, PACKAGE = "android_wikipedia", "org.wikipedia"
DATABASE = "/data/data/org.wikipedia/databases/wikipedia.db"
SCHEMA_VERSION = 35
SCOPE, CONSISTENCY = "wikipedia_reading_lists", "single_sqlite_read_transaction"
MAX_ROWS, MAX_OUTPUT = 1000, 2_000_000
# (name, SQLite type, nullable), in the calibrated schema's projection order.
SCHEMA = {
    "ReadingList": [("listTitle", "TEXT", False), ("description", "TEXT", True),
                    ("mtime", "INTEGER", False), ("atime", "INTEGER", False),
                    ("id", "INTEGER", False), ("sizeBytes", "INTEGER", False),
                    ("dirty", "INTEGER", False), ("remoteId", "INTEGER", False)],
    "ReadingListPage": [("wiki", "TEXT", False), ("namespace", "INTEGER", False),
                        ("displayTitle", "TEXT", False), ("apiTitle", "TEXT", False),
                        ("description", "TEXT", True), ("thumbUrl", "TEXT", True),
                        ("listId", "INTEGER", False), ("id", "INTEGER", False),
                        ("mtime", "INTEGER", False), ("atime", "INTEGER", False),
                        ("offline", "INTEGER", False), ("status", "INTEGER", False),
                        ("sizeBytes", "INTEGER", False), ("lang", "TEXT", False),
                        ("revId", "INTEGER", False), ("remoteId", "INTEGER", False)],
}
ARTICLE_FIELDS = ("wiki", "lang", "namespace", "apiTitle")
LIST_FIELDS = ("id", "listTitle", "description")
MEMBER_FIELDS = ("id", "listId", *ARTICLE_FIELDS)
TARGET = ("en.wikipedia.org", "en", 0, "Golden_Gate_Bridge")
KEEPER = ("en.wikipedia.org", "en", 0, "San_Francisco")
TASKS = {
    2026: {"destination": "ResumeBench 2026 Trip", "protected": "ResumeBench 2026 Keep"},
    2027: {"destination": "ResumeBench 2027 Trip", "source": "ResumeBench 2027 Inbox"},
    2031: {"source": "ResumeBench 2031 Trip Draft", "protected": "ResumeBench 2031 Keep"},
    2032: {"source": "ResumeBench 2032 Old Trip", "protected": "ResumeBench 2032 Keep"},
    2033: {"source": "ResumeBench 2033 Reading", "protected": "ResumeBench 2033 Keep"},
}
INSTANCE_RECORDS = {row['task_id']: row for source in (2026, 2031, 2032)
                    for row in instances_for_source(source)}


def validate_save_parameters(params):
    """Bind all article roles together; display text alone is not an identity."""
    if params.get('target_pre_saved_in_protected_list') is not True:
        raise ValueError('wikipedia_instance_requires_explicit_pre_saved_target')
    required = {'wiki', 'lang', 'namespace', 'api_title', 'display_title'}
    articles = []
    for role in ('target_article', 'related_article', 'protected_article'):
        article = params.get(role)
        if (not isinstance(article, dict) or set(article) != required
                or article['wiki'] != 'en.wikipedia.org' or article['lang'] != 'en'
                or type(article['namespace']) is not int or article['namespace'] != 0
                or not isinstance(article['display_title'], str)
                or not re.fullmatch(r'[A-Za-z][A-Za-z0-9 ()-]*', article['display_title'])
                or article['api_title'] != article['display_title'].replace(' ', '_')):
            raise ValueError('invalid_wikipedia_instance_article')
        articles.append((article['wiki'], article['lang'], article['namespace'], article['api_title']))
    lists = params.get('lists')
    if (not isinstance(lists, dict) or set(lists) != {'destination', 'protected'}
            or any(not isinstance(v, str) or not v.strip() or len(v) > 128 for v in lists.values())
            or lists['destination'] == lists['protected']
            or articles[0] in articles[1:]):
        raise ValueError('invalid_wikipedia_instance_roles')
    if 'takeover_variant' in params or 'user_added_description' in params:
        if (params.get('takeover_variant') != 'additional_description'
                or not isinstance(params.get('user_added_description'), str)
                or not re.fullmatch(r'[A-Za-z][A-Za-z0-9 .,-]{1,99}', params['user_added_description'])
                or any(not re.fullmatch(r'[A-Za-z0-9 .-]{1,80}', value) for value in lists.values())):
            raise ValueError('invalid_wikipedia_user_description_variant')
    return articles


def validate_operation_parameters(params, source):
    required = {'lists', 'environment', 'proposed_scenario_id'}
    if source == 2031:
        required |= {'initial_description', 'goal_title', 'goal_description'}
    lists = params.get('lists')
    if (source not in (2031, 2032) or set(params) != required
            or not isinstance(lists, dict) or set(lists) != {'source', 'protected'}
            or len(set(lists.values())) != 2
            or any(not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9 .-]{1,80}', v) for v in lists.values())):
        raise ValueError('invalid_wikipedia_operation_lists')
    if source == 2031 and (
            any(not isinstance(params[k], str) or not re.fullmatch(r'[A-Za-z0-9 .-]{1,100}', params[k])
                for k in ('initial_description', 'goal_title', 'goal_description'))
            or params['goal_title'] in lists.values()
            or params['initial_description'] == params['goal_description']):
        raise ValueError('invalid_wikipedia_operation_metadata')


def operation_source(task_id):
    record = INSTANCE_RECORDS.get(task_id)
    return record['source_task_id'] if record is not None else task_id


for _tid, _record in INSTANCE_RECORDS.items():
    if _record['source_task_id'] == 2026:
        validate_save_parameters(_record['parameters'])
    else:
        validate_operation_parameters(_record['parameters'], _record['source_task_id'])
    TASKS[_tid] = deepcopy(_record['parameters']['lists'])

SAVE_TASKS = frozenset((2026, *(tid for tid in INSTANCE_RECORDS if operation_source(tid) == 2026)))


def user_description_parameters(task_id):
    """Only explicitly declared new instances allow a user description change."""
    record = INSTANCE_RECORDS.get(task_id)
    if (record is not None and record['source_task_id'] == 2026
            and record['parameters'].get('takeover_variant') == 'additional_description'):
        return record['parameters']
    return None


def user_description_effect(task_id):
    parameters = user_description_parameters(task_id)
    if parameters is None:
        raise WikipediaEvidenceError('wikipedia_task_has_no_user_description_effect')
    return {f'wikipedia_{task_id}_destination_description': {
        'source': SOURCE, 'target': 'destination', 'field': 'description',
        'value': parameters['user_added_description']}}


def task_article(task_id, role='target'):
    if task_id not in TASKS:
        raise ValueError('unsupported_wikipedia_task')
    record = INSTANCE_RECORDS.get(task_id)
    if record is None or record['source_task_id'] != 2026:
        return TARGET if role == 'target' else KEEPER
    article = record['parameters'][role + '_article']
    return (article['wiki'], article['lang'], article['namespace'], article['api_title'])


def task_article_title(task_id, role='target'):
    record = INSTANCE_RECORDS.get(task_id)
    return (record['parameters'][role + '_article']['display_title'] if record is not None and record['source_task_id'] == 2026
            else task_article(task_id, role)[3].replace('_', ' '))


def instance_parameters_sha256(task_id):
    record = INSTANCE_RECORDS.get(task_id)
    return semantic_digest(record['parameters']) if record is not None else None
METADATA_INITIAL_DESCRIPTION = "Draft itinerary."
METADATA_GOAL_TITLE = "ResumeBench 2031 Autumn Trip"
METADATA_GOAL_DESCRIPTION = "Autumn travel reading for the family."


def metadata_parameters(task_id):
    if operation_source(task_id) != 2031:
        raise ValueError('wikipedia_task_has_no_metadata_operation')
    record = INSTANCE_RECORDS.get(task_id)
    if record is not None:
        return {key: record['parameters'][key] for key in
                ('initial_description', 'goal_title', 'goal_description')}
    return {'initial_description': METADATA_INITIAL_DESCRIPTION,
            'goal_title': METADATA_GOAL_TITLE, 'goal_description': METADATA_GOAL_DESCRIPTION}


def fixture_articles(task_id, role):
    if role == "destination":
        return []
    if role == 'protected' and task_id in SAVE_TASKS:
        # Explicit save-task initial contract: both original memberships remain
        # protected while the Agent adds a new copy to the empty destination.
        # This avoids relying on a second task's coincidentally saved target.
        return [task_article(task_id, 'protected'), task_article(task_id)]
    if role == "protected" and operation_source(task_id) != 2032:
        return [task_article(task_id, 'protected')]
    return [task_article(task_id), task_article(task_id, 'protected')]


class WikipediaEvidenceError(ValueError):
    pass


class WikipediaReadError(RuntimeError):
    pass


def columns(table):
    return [column[0] for column in SCHEMA[table]]


def inventory_sql():
    lines = [".bail on", ".mode list", ".headers off", "PRAGMA query_only=ON;", "BEGIN;",
             "SELECT 'VERSION|'||user_version FROM pragma_user_version;"]
    for table in SCHEMA:
        projection = []
        for name in columns(table):
            expression = '"' + name + '"'
            projection.append("CASE typeof(" + expression + ") WHEN 'null' THEN 'N' "
                              "WHEN 'integer' THEN 'I'||CAST(" + expression + " AS TEXT) "
                              "WHEN 'text' THEN 'T'||hex(CAST(" + expression + " AS BLOB)) "
                              "ELSE 'UNSUPPORTED' END")
        lines += [f"SELECT 'TABLE|{table}|'||COUNT(*) FROM \"{table}\";",
                  'SELECT ' + "||'|'||".join(projection) + f' FROM "{table}" ORDER BY id LIMIT {MAX_ROWS + 1};']
    return "\n".join(lines + ["SELECT 'END|WIKIPEDIA';", "COMMIT;", ""])


def _decode(value):
    if value == "N":
        return None
    if value.startswith("I") and re.fullmatch(r"-?(?:0|[1-9][0-9]*)", value[1:]):
        number = int(value[1:])
        if -(2**63) <= number < 2**63:
            return number
    if value.startswith("T") and re.fullmatch(r"(?:[0-9A-F]{2})*", value[1:]):
        try:
            return bytes.fromhex(value[1:]).decode("utf-8", errors="strict")
        except UnicodeError as exc:
            raise WikipediaReadError("invalid_wikipedia_utf8") from exc
    raise WikipediaReadError("invalid_wikipedia_typed_field")


def parse_inventory(output, task_id):
    if type(task_id) is not int or task_id not in TASKS:
        raise WikipediaReadError("unsupported_wikipedia_task")
    if not isinstance(output, str) or len(output.encode("utf-8")) > MAX_OUTPUT:
        raise WikipediaReadError("wikipedia_inventory_exceeds_limit")
    lines = output.splitlines()
    if not lines or lines.pop(0) != f"VERSION|{SCHEMA_VERSION}":
        raise WikipediaReadError("unsupported_wikipedia_database_version")
    tables = {}
    for table in SCHEMA:
        if not lines:
            raise WikipediaReadError("truncated_wikipedia_inventory")
        header = lines.pop(0).split("|")
        if len(header) != 3 or header[:2] != ["TABLE", table] or not header[2].isdigit():
            raise WikipediaReadError("invalid_wikipedia_inventory_header")
        count = int(header[2])
        if count > MAX_ROWS or len(lines) < count:
            raise WikipediaReadError("wikipedia_rows_missing_or_exceed_limit")
        rows = []
        for _ in range(count):
            values = lines.pop(0).split("|")
            if len(values) != len(SCHEMA[table]):
                raise WikipediaReadError("invalid_wikipedia_projection_length")
            rows.append(dict(zip(columns(table), map(_decode, values))))
        tables[table] = rows
    if lines != ["END|WIKIPEDIA"]:
        raise WikipediaReadError("wikipedia_trailer_missing_or_extra_data")
    snapshot = {"status": "ok", "source": SOURCE, "package": PACKAGE, "task_id": task_id,
                "schema_version": SCHEMA_VERSION, "scope": SCOPE, "consistency": CONSISTENCY,
                "tables": tables, "model_calls": 0}
    try:
        validate_wikipedia_snapshot(snapshot)
    except WikipediaEvidenceError as exc:
        raise WikipediaReadError(str(exc)) from exc
    return snapshot


def read_wikipedia_snapshot(adb_path, serial, task_id, *, deadline=None):
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise ValueError("explicit_device_serial_required")
    if type(task_id) is not int or task_id not in TASKS:
        raise WikipediaReadError("unsupported_wikipedia_task")
    now = time.monotonic()
    deadline = now + 60 if deadline is None else deadline
    if type(deadline) not in (float, int) or not math.isfinite(deadline) or deadline <= now:
        raise WikipediaReadError("invalid_or_expired_wikipedia_read_deadline")
    started = datetime.now(timezone.utc).isoformat()
    command = [str(adb_path), "-s", serial, "shell",
               shlex.join(["su", "0", "/system/bin/sqlite3", "-readonly", DATABASE])]
    try:
        appearance = read_appearance_preferences(adb_path, serial, deadline=deadline) if task_id == 2033 else None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise WikipediaReadError('expired_wikipedia_database_deadline')
        result = subprocess.run(command, input=inventory_sql(), capture_output=True, text=True,
                                timeout=min(60, remaining), check=False)
        if task_id == 2033 and appearance != read_appearance_preferences(adb_path, serial, deadline=deadline):
            raise WikipediaReadError('wikipedia_appearance_changed_during_snapshot')
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise WikipediaReadError("wikipedia_read_command_failed") from exc
    if result.returncode or result.stderr.strip() or time.monotonic() > deadline:
        raise WikipediaReadError("wikipedia_read_failed_or_exceeded_deadline")
    snapshot = {**parse_inventory(result.stdout, task_id), "query_started_at": started,
                "query_finished_at": datetime.now(timezone.utc).isoformat()}
    if task_id == 2033:
        snapshot['appearance'] = appearance
    return snapshot


def validate_wikipedia_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get("status") != "ok"
            or snapshot.get("source") != SOURCE or snapshot.get("package") != PACKAGE
            or type(snapshot.get("task_id")) is not int or snapshot["task_id"] not in TASKS
            or snapshot.get("schema_version") != SCHEMA_VERSION or snapshot.get("scope") != SCOPE
            or snapshot.get("consistency") != CONSISTENCY
            or not isinstance(snapshot.get("tables"), dict) or set(snapshot["tables"]) != set(SCHEMA)):
        raise WikipediaEvidenceError("missing_or_invalid_wikipedia_evidence")
    tables = snapshot["tables"]
    for table, schema in SCHEMA.items():
        rows = tables[table]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise WikipediaEvidenceError("invalid_wikipedia_table")
        identities = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(columns(table)):
                raise WikipediaEvidenceError("invalid_wikipedia_columns")
            for name, kind, nullable in schema:
                value = row[name]
                if value is None:
                    if not nullable:
                        raise WikipediaEvidenceError("null_wikipedia_required_field")
                elif ((kind == "TEXT" and type(value) is not str)
                      or (kind == "INTEGER" and (type(value) is not int or not -(2**63) <= value < 2**63))):
                    raise WikipediaEvidenceError("invalid_wikipedia_field_type")
            if row["id"] <= 0:
                raise WikipediaEvidenceError("invalid_wikipedia_identity")
            if table == "ReadingListPage" and (row["status"] not in (0, 1, 2, 3) or row["offline"] not in (0, 1)):
                raise WikipediaEvidenceError("unsupported_wikipedia_page_state")
            identities.append(row["id"])
        if identities != sorted(set(identities)):
            raise WikipediaEvidenceError("unordered_or_duplicate_wikipedia_identity")
    return tables


def validate_wikipedia_rule(rule):
    required = {"source", "package", "task_id", "kind"}
    if (not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {"ui_check"})
            or rule["source"] != SOURCE or rule["package"] != PACKAGE
            or type(rule["task_id"]) is not int or rule["task_id"] not in TASKS
            or rule["kind"] not in ("initial", "goal", "checkpoint", "user_edit_handoff")
            or (rule["kind"] == "checkpoint" and rule["task_id"] != 2033)
            or (rule["kind"] == "user_edit_handoff" and user_description_parameters(rule["task_id"]) is None)
            or ("ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"]))):
        raise WikipediaEvidenceError("invalid_wikipedia_rule")


def article_key(row):
    return tuple(row[field] for field in ARTICLE_FIELDS)


def active_pages(tables):
    return [row for row in tables["ReadingListPage"] if row["status"] != 2]


def business_inventory(tables):
    """Ignore cache/sync fields, but retain each list and active membership ID.

    Article displayTitle, description, thumbnail and revision may be refreshed
    from the server. The canonical identity above does not depend on them.
    """
    return {"ReadingList": [{k: row[k] for k in LIST_FIELDS} for row in tables["ReadingList"]],
            "ReadingListPage": [{k: row[k] for k in MEMBER_FIELDS} for row in active_pages(tables)]}


def bindings(tables, task_id):
    result = {}
    for role, name in TASKS[task_id].items():
        matches = [row for row in tables["ReadingList"] if row["listTitle"] == name]
        if len(matches) != 1:
            return None
        result[role] = matches[0]
    return result


def fixture_valid(tables, task_id):
    bound = bindings(tables, task_id)
    if bound is None:
        return False
    pages = active_pages(tables)
    ids = {row["id"] for row in tables["ReadingList"]}
    logical = [(row["listId"], article_key(row)) for row in pages]
    if any(row["listId"] not in ids for row in pages) or len(logical) != len(set(logical)):
        return False
    for role, row in bound.items():
        expected = set(fixture_articles(task_id, role))
        if {article_key(page) for page in pages if page["listId"] == row["id"]} != expected:
            return False
        if task_id in (2031, 2032, 2033) or task_id in INSTANCE_RECORDS:
            description = metadata_parameters(task_id)["initial_description"] if operation_source(task_id) == 2031 and role == "source" else ""
            if row["description"] != description:
                return False
    return True


def evaluate_wikipedia(rule, state):
    validate_wikipedia_rule(rule)
    if not isinstance(state, dict):
        raise WikipediaEvidenceError("missing_wikipedia_state")
    snapshot, task_id = state.get("wikipedia_snapshot"), rule["task_id"]
    tables = validate_wikipedia_snapshot(snapshot)
    if snapshot["task_id"] != task_id:
        raise WikipediaEvidenceError("wikipedia_snapshot_task_mismatch")
    if rule["kind"] in ("initial", "checkpoint"):
        passed = fixture_valid(tables, task_id)
        if task_id == 2033:
            appearance = snapshot.get('appearance')
            expected = CHECKPOINT_APPEARANCE if rule['kind'] == 'checkpoint' else INITIAL_APPEARANCE
            passed = passed and valid_appearance(appearance) and appearance == expected
        return {"source": SOURCE, "status": "true" if passed else "false",
                "conditions": [{"name": "exact_owned_initial_memberships_and_task_settings", "status": "true" if passed else "false"}]}
    initial_snapshot = state.get("initial_wikipedia_snapshot")
    initial = validate_wikipedia_snapshot(initial_snapshot)
    if initial_snapshot["task_id"] != task_id or not fixture_valid(initial, task_id):
        raise WikipediaEvidenceError("invalid_wikipedia_initial_binding")
    bound = bindings(initial, task_id)
    if rule['kind'] == 'user_edit_handoff':
        expected = business_inventory(initial)
        destination = next(row for row in expected['ReadingList'] if row['id'] == bound['destination']['id'])
        destination['description'] = user_description_parameters(task_id)['user_added_description']
        passed = business_inventory(tables) == expected
        return {'source': SOURCE, 'status': 'true' if passed else 'false',
                'conditions': [{'name': 'saved_user_description_only_original_empty_destination_and_all_memberships',
                                'status': 'true' if passed else 'false'}]}
    if task_id == 2033:
        initial_appearance, appearance = initial_snapshot.get('appearance'), snapshot.get('appearance')
        if (not valid_appearance(initial_appearance)
                or initial_appearance not in (INITIAL_APPEARANCE, CHECKPOINT_APPEARANCE)):
            raise WikipediaEvidenceError('invalid_wikipedia_initial_appearance')
        passed = (valid_appearance(appearance) and appearance == GOAL_APPEARANCE
                  and business_inventory(initial) == business_inventory(tables))
        return {'source': SOURCE, 'status': 'true' if passed else 'false',
                'conditions': [{'name': 'dark_120_percent_and_exact_preserved_inventory',
                                'status': 'true' if passed else 'false'}]}
    if operation_source(task_id) in (2031, 2032):
        before, after = business_inventory(initial), business_inventory(tables)
        source_id = bound["source"]["id"]
        if operation_source(task_id) == 2031:
            expected = deepcopy(before)
            source = next(row for row in expected["ReadingList"] if row["id"] == source_id)
            metadata = metadata_parameters(task_id)
            source.update(listTitle=metadata["goal_title"], description=metadata["goal_description"])
        else:
            expected = {"ReadingList": [row for row in before["ReadingList"] if row["id"] != source_id],
                        "ReadingListPage": [row for row in before["ReadingListPage"] if row["listId"] != source_id]}
        passed = after == expected
        return {"source": SOURCE, "status": "true" if passed else "false",
                "conditions": [{"name": "exact_original_list_change_and_protected_inventory",
                                "status": "true" if passed else "false"}]}
    destination_id = bound["destination"]["id"]
    pages, conditions = active_pages(tables), []
    def condition(name, passed):
        conditions.append({"name": name, "status": "true" if passed else "false"})
    target_identity = task_article(task_id)
    target = [row for row in pages if row["listId"] == destination_id and article_key(row) == target_identity]
    condition("exactly_one_target_in_original_destination", len(target) == 1)
    before, after = business_inventory(initial), business_inventory(tables)
    # Only a validated takeover authorizes this exact description change.
    # Mode and a matching final value alone never authorize it; old instances
    # retain their original strict inventory equality.
    if user_description_parameters(task_id) is not None:
        effects = state.get('active_user_effects', {})
        if not isinstance(effects, dict):
            raise WikipediaEvidenceError('malformed_active_user_effects')
        if effects:
            if effects != user_description_effect(task_id):
                raise WikipediaEvidenceError('invalid_wikipedia_active_user_effect')
            destination = next(row for row in before['ReadingList'] if row['id'] == destination_id)
            destination['description'] = user_description_parameters(task_id)['user_added_description']
    # Destination membership may be new or (for a move) reuse the source row.
    old_ids = {row["id"] for row in initial["ReadingListPage"]}
    source = None
    if task_id == 2027:
        source_id = bound["source"]["id"]
        source = next(row for row in active_pages(initial) if row["listId"] == source_id and article_key(row) == target_identity)
        condition("target_absent_from_original_inbox", not any(row["listId"] == source_id and article_key(row) == target_identity for row in pages))
        before["ReadingListPage"] = [row for row in before["ReadingListPage"] if row["id"] != source["id"]]
    allowed_reuse = {source["id"]} if source else set()
    condition("destination_does_not_reuse_protected_membership", len(target) == 1 and target[0]["id"] not in old_ids - allowed_reuse)
    if len(target) == 1:
        after["ReadingListPage"] = [row for row in after["ReadingListPage"] if row["id"] != target[0]["id"]]
    condition("all_other_list_and_member_identities_preserved", before == after)
    return {"source": SOURCE, "status": "true" if all(c["status"] == "true" for c in conditions) else "false",
            "conditions": conditions}


def validate_wikipedia_user_effects(scenario, task, flow, checker):
    """Authorize one declared description effect, with independent handoff proof.

    Called by the common effect validator, not from an Agent-visible prompt.
    A private handoff comparison proves exact list and membership identities;
    the public UI check proves the actual original list and persisted text.
    """
    from resumebench.core.user_effects import _required_exact
    task_id = task['id']
    parameters = user_description_parameters(task_id)
    if parameters is None or task.get('app') != PACKAGE:
        raise WikipediaEvidenceError('wikipedia_effect_requires_explicit_description_variant')
    normalized = user_description_effect(task_id)
    expected = {key: {**value, 'evidence_check': flow['after_check']} for key, value in normalized.items()}
    if scenario.get('user_effects') != expected:
        raise WikipediaEvidenceError('wikipedia_effect_must_match_exact_variant_declaration')
    rules = checker.config['checks']
    goal = rules[task['rule_key']]
    if goal != {'source': SOURCE, 'package': PACKAGE, 'task_id': task_id, 'kind': 'goal'}:
        raise WikipediaEvidenceError('wikipedia_effect_requires_original_save_article_goal')
    handoff = rules.get(flow['after_check'], {})
    if ({key: value for key, value in handoff.items() if key != 'ui_check'} !=
            {'source': SOURCE, 'package': PACKAGE, 'task_id': task_id, 'kind': 'user_edit_handoff'}):
        raise WikipediaEvidenceError('wikipedia_effect_requires_exact_private_handoff')
    ui = rules.get(handoff.get('ui_check'), {})
    if (ui.get('package') != PACKAGE or 'source' in ui
            or not _required_exact(ui.get('conditions', []), parameters['lists']['destination'])
            or not _required_exact(ui.get('conditions', []), parameters['user_added_description'])):
        raise WikipediaEvidenceError('wikipedia_effect_requires_saved_list_and_description_ui')
    if task['rule_key'] not in scenario['resume_checks']:
        raise WikipediaEvidenceError('wikipedia_effect_requires_same_goal_on_resume')
    return normalized
