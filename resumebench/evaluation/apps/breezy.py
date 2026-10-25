"""Read-only complete Breezy city/settings evidence, with stable projections.

SQLite inventory is read in a transaction. Preferences are read independently;
two equal combined projections are required. Collection neither navigates UI,
stops the app, performs HTTP requests nor writes application state.
"""
from __future__ import annotations
from datetime import datetime, timezone
import math
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

from resumebench.schemas.breezy import (
    PACKAGE, SOURCE, DATABASE, PREFERENCES, SCHEMA_VERSION, SCHEMA, REQUIRED,
    ORDER_BY, VOLATILE_PREFERENCES, LONDON, PARIS, contract, contract_sha256,
)

SCOPE = 'breezy_complete_cities_sources_and_preferences'
CONSISTENCY = 'two_equal_readonly_city_and_preference_projections'
MAX_ROWS, MAX_OUTPUT = 2000, 2_000_000


class BreezyEvidenceError(ValueError):
    pass


def inventory_sql():
    lines = ['.bail on', '.headers off', '.mode list', 'PRAGMA query_only=ON;', 'BEGIN;',
             "SELECT 'VERSION|'||user_version FROM pragma_user_version;"]
    for table, fields in SCHEMA.items():
        values = []
        for field in fields:
            col = '"' + field + '"'
            values.append("CASE typeof(" + col + ") WHEN 'null' THEN 'N' "
                "WHEN 'integer' THEN 'I'||CAST(" + col + " AS TEXT) "
                "WHEN 'real' THEN 'R'||printf('%!.17g'," + col + ") "
                "WHEN 'text' THEN 'T'||hex(CAST(" + col + " AS BLOB)) ELSE 'UNSUPPORTED' END")
        order = ','.join('"' + key + '"' for key in ORDER_BY[table])
        lines += [f"SELECT 'TABLE|{table}|'||COUNT(*) FROM \"{table}\";",
            'SELECT ' + "||'|'||".join(values) + f' FROM "{table}" ORDER BY {order} LIMIT {MAX_ROWS + 1};']
    return '\n'.join(lines + ["SELECT 'END|BREEZY';", 'COMMIT;', ''])


def _decode(value):
    if value == 'N':
        return None
    if re.fullmatch(r'I-?(?:0|[1-9][0-9]*)', value):
        number = int(value[1:])
        if -(2**63) <= number < 2**63:
            return number
    if re.fullmatch(r'R-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', value):
        number = float(value[1:])
        if math.isfinite(number):
            return number
    if re.fullmatch(r'T(?:[0-9A-F]{2})*', value):
        try:
            return bytes.fromhex(value[1:]).decode('utf-8', errors='strict')
        except UnicodeError as exc:
            raise BreezyEvidenceError('invalid_breezy_utf8') from exc
    raise BreezyEvidenceError('invalid_breezy_typed_value')


def parse_preferences(xml):
    if not isinstance(xml, str) or len(xml.encode()) > MAX_OUTPUT or '<!DOCTYPE' in xml or '<!ENTITY' in xml:
        raise BreezyEvidenceError('invalid_breezy_preferences_size_or_declaration')
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise BreezyEvidenceError('invalid_breezy_preferences_xml') from exc
    if root.tag != 'map' or root.attrib or len(root) > MAX_ROWS:
        raise BreezyEvidenceError('invalid_breezy_preferences_root')
    result, seen = {}, set()
    for node in root:
        name = node.get('name')
        if not name or name in seen:
            raise BreezyEvidenceError('duplicate_or_missing_breezy_preference_name')
        seen.add(name)
        if node.tag in ('string', 'set'):
            if set(node.attrib) != {'name'}:
                raise BreezyEvidenceError('invalid_breezy_preference_attributes')
            if node.tag == 'string':
                if len(node):
                    raise BreezyEvidenceError('invalid_breezy_preference_string')
                value = node.text or ''
            else:
                if any(child.tag != 'string' or child.attrib or len(child) for child in node):
                    raise BreezyEvidenceError('invalid_breezy_preference_set')
                value = sorted(child.text or '' for child in node)
                if len(set(value)) != len(value):
                    raise BreezyEvidenceError('duplicate_breezy_set_value')
        else:
            if set(node.attrib) != {'name', 'value'} or len(node):
                raise BreezyEvidenceError('invalid_breezy_preference_attributes')
            raw = node.get('value')
            if node.tag in ('int', 'long') and re.fullmatch(r'-?(?:0|[1-9][0-9]*)', raw or ''):
                value = int(raw)
                if not -(2**63) <= value < 2**63:
                    raise BreezyEvidenceError('breezy_preference_integer_overflow')
            elif node.tag == 'boolean' and raw in ('true', 'false'):
                value = raw == 'true'
            elif node.tag == 'float':
                try:
                    value = float(raw)
                except (ValueError, TypeError) as exc:
                    raise BreezyEvidenceError('invalid_breezy_preference_float') from exc
                if not math.isfinite(value):
                    raise BreezyEvidenceError('invalid_breezy_preference_float')
            else:
                raise BreezyEvidenceError('unsupported_breezy_preference_type')
        if name not in VOLATILE_PREFERENCES:
            result[name] = {'type': node.tag, 'value': value}
    return dict(sorted(result.items()))


def parse_inventory(output, preferences_xml, task_id):
    contract(task_id)
    if not isinstance(output, str) or len(output.encode()) > MAX_OUTPUT:
        raise BreezyEvidenceError('invalid_breezy_inventory_size')
    lines, tables = output.splitlines(), {}
    if not lines or lines.pop(0) != f'VERSION|{SCHEMA_VERSION}':
        raise BreezyEvidenceError('unsupported_breezy_schema')
    for table, fields in SCHEMA.items():
        header = lines.pop(0).split('|') if lines else []
        if len(header) != 3 or header[:2] != ['TABLE', table] or not header[2].isdigit():
            raise BreezyEvidenceError('invalid_breezy_inventory_header')
        count = int(header[2])
        if count > MAX_ROWS or len(lines) < count:
            raise BreezyEvidenceError('truncated_or_oversized_breezy_inventory')
        rows = []
        for _ in range(count):
            values = lines.pop(0).split('|')
            if len(values) != len(fields):
                raise BreezyEvidenceError('invalid_breezy_inventory_projection')
            rows.append(dict(zip(fields, map(_decode, values))))
        tables[table] = rows
    if lines != ['END|BREEZY']:
        raise BreezyEvidenceError('invalid_breezy_inventory_trailer')
    snapshot = {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task_id,
        'schema_version': SCHEMA_VERSION, 'contract_sha256': contract_sha256(task_id),
        'scope': SCOPE, 'consistency': CONSISTENCY, 'tables': tables,
        'preferences': parse_preferences(preferences_xml), 'model_calls': 0}
    spec = contract(task_id)
    if 'parameters_sha256' in spec:
        snapshot['parameters_sha256'] = spec['parameters_sha256']
    validate_breezy_snapshot(snapshot)
    return snapshot


def validate_breezy_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get('status') != 'ok'
            or snapshot.get('source') != SOURCE or snapshot.get('package') != PACKAGE
            or snapshot.get('schema_version') != SCHEMA_VERSION or snapshot.get('scope') != SCOPE
            or snapshot.get('consistency') != CONSISTENCY
            or not isinstance(snapshot.get('tables'), dict) or set(snapshot['tables']) != set(SCHEMA)):
        raise BreezyEvidenceError('missing_or_invalid_breezy_evidence')
    if snapshot.get('contract_sha256') != contract_sha256(snapshot.get('task_id')):
        raise BreezyEvidenceError('breezy_contract_binding_mismatch')
    spec = contract(snapshot['task_id'])
    if ('parameters_sha256' in spec
            and snapshot.get('parameters_sha256') != spec['parameters_sha256']):
        raise BreezyEvidenceError('breezy_parameters_binding_mismatch')
    tables = snapshot['tables']
    for table, fields in SCHEMA.items():
        rows, keys = tables[table], []
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise BreezyEvidenceError('invalid_breezy_table')
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(fields):
                raise BreezyEvidenceError('invalid_breezy_columns')
            for field, typ in fields.items():
                value = row[field]
                if value is None and field not in REQUIRED[table]:
                    continue
                if ((typ is float and (type(value) not in (int, float) or not math.isfinite(value)))
                        or (typ is not float and type(value) is not typ)
                        or (typ is int and not -(2**63) <= value < 2**63)):
                    raise BreezyEvidenceError('invalid_breezy_field_type')
            key = tuple(row[field] for field in ORDER_BY[table])
            if any(value is None or value == '' or type(value) is int and value < 1 for value in key):
                raise BreezyEvidenceError('invalid_breezy_row_identity')
            keys.append(key)
        if keys != sorted(set(keys)):
            raise BreezyEvidenceError('duplicate_or_unordered_breezy_identity')
    locations = tables['locations']
    ids = {row['formatted_id'] for row in locations}
    orders = [row['list_order'] for row in locations]
    if (len(set(orders)) != len(orders) or any(value < 0 for value in orders)
            or any(not -90 <= row['latitude'] <= 90 or not -180 <= row['longitude'] <= 180
                   or row['current_position'] not in (0, 1) for row in locations)):
        raise BreezyEvidenceError('invalid_breezy_city_coordinates_or_order')
    parameters = tables['location_parameters']
    semantic_keys = [(r['location_formatted_id'], r['source'], r['parameter']) for r in parameters]
    if (any(row['location_formatted_id'] not in ids for row in parameters)
            or len(set(semantic_keys)) != len(semantic_keys)):
        raise BreezyEvidenceError('orphan_or_duplicate_breezy_city_parameter')
    prefs = snapshot.get('preferences')
    if not isinstance(prefs, dict) or len(prefs) > MAX_ROWS:
        raise BreezyEvidenceError('missing_breezy_preferences')
    for key, row in prefs.items():
        if (not isinstance(key, str) or not key or key in VOLATILE_PREFERENCES
                or not isinstance(row, dict) or set(row) != {'type', 'value'}):
            raise BreezyEvidenceError('invalid_breezy_preference_projection')
        typ, value = row['type'], row['value']
        if not ((typ == 'string' and type(value) is str)
                or (typ in ('int', 'long') and type(value) is int and -(2**63) <= value < 2**63)
                or (typ == 'boolean' and type(value) is bool)
                or (typ == 'float' and type(value) in (int, float) and math.isfinite(value))
                or (typ == 'set' and isinstance(value, list) and all(type(v) is str for v in value)
                    and value == sorted(set(value)))):
            raise BreezyEvidenceError('invalid_breezy_preference_value')
    return tables


def business_projection(snapshot):
    validate_breezy_snapshot(snapshot)
    return {'tables': snapshot['tables'], 'preferences': snapshot['preferences']}


def read_breezy_snapshot(adb_path, serial, task_id=2104, *, deadline=None):
    contract(task_id)
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise BreezyEvidenceError('explicit_breezy_device_required')
    deadline = time.monotonic() + 40 if deadline is None else deadline
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= time.monotonic():
        raise BreezyEvidenceError('invalid_breezy_read_deadline')
    started, previous = datetime.now(timezone.utc).isoformat(), None
    def run(args, stdin=None):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise BreezyEvidenceError('expired_breezy_read_deadline')
        try:
            result = subprocess.run([str(adb_path), '-s', serial, 'shell', shlex.join(args)],
                input=stdin, capture_output=True, text=True, timeout=min(15, remaining), check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            raise BreezyEvidenceError('breezy_read_command_failed') from exc
        if result.returncode or result.stderr.strip() or len(result.stdout.encode()) > MAX_OUTPUT:
            raise BreezyEvidenceError('breezy_read_failed_or_oversized')
        return result.stdout
    for _ in range(4):
        snapshot = parse_inventory(
            run(['su', '0', '/system/bin/sqlite3', '-readonly', DATABASE], inventory_sql()),
            run(['su', '0', 'cat', PREFERENCES]), task_id)
        current = business_projection(snapshot)
        if current == previous:
            return {**snapshot, 'query_started_at': started,
                    'query_finished_at': datetime.now(timezone.utc).isoformat()}
        previous = current
    raise BreezyEvidenceError('breezy_business_state_changed_during_read')


def matches_city(row, identity):
    if not identity:
        raise BreezyEvidenceError('breezy_city_identity_not_calibrated')
    return all(row.get(key) == value for key, value in identity.items())


def temperature_unit(snapshot):
    row = snapshot['preferences'].get('temperature_unit')
    return row['value'] if isinstance(row, dict) and row.get('type') == 'string' else None


def app_dark_mode(snapshot):
    row = snapshot['preferences'].get('dark_mode')
    return row['value'] if isinstance(row, dict) and row.get('type') == 'string' else None


def fixture_valid(snapshot, task_id, *, checkpoint=False):
    spec = contract(task_id)
    tables = validate_breezy_snapshot(snapshot)
    if spec.get('source_task_id') == 2104:
        from resumebench.evaluation.apps.breezy_takeover import city_fixture_valid
        return city_fixture_valid(snapshot, spec, checkpoint=checkpoint)
    london = [row for row in tables['locations'] if matches_city(row, LONDON)]
    paris = [row for row in tables['locations'] if matches_city(row, PARIS)]
    if 'source_task_id' in spec:
        unit = spec['initial_temperature_unit']
        if spec['operation'] == 'temperature_unit' and checkpoint:
            unit = spec['goal_temperature_unit']
        return (snapshot['task_id'] == task_id and len(london) == 1
                and london[0]['weather_source'] == 'metno' and not paris
                and temperature_unit(snapshot) == unit
                and (spec['operation'] != 'app_dark_mode' or app_dark_mode(snapshot)
                     == spec['goal_dark_mode' if checkpoint else 'initial_dark_mode']))
    if task_id in (2112, 2113):
        return (snapshot['task_id'] == task_id and len(london) == 1
                and london[0]['weather_source'] == 'metno'
                and temperature_unit(snapshot) == 'f'
                and (len(paris) == 1 if task_id == 2112 else not paris)
                and (task_id != 2113 or app_dark_mode(snapshot) == ('dark' if checkpoint else 'light')))
    expected_unit = 'c' if task_id == 2105 and checkpoint else 'f'
    return (snapshot['task_id'] == task_id and len(london) == 1
            and london[0]['weather_source'] == 'metno' and not paris
            and temperature_unit(snapshot) == expected_unit)


def protected_inventory(snapshot, *, omit_city=None, omit_temperature=False):
    tables = snapshot['tables']
    cities = sorted((row for row in tables['locations'] if row['formatted_id'] != omit_city),
                    key=lambda row: row['list_order'])
    # Insertion may renumber list_order; original cities must retain relative order.
    cities = [{key: value for key, value in row.items() if key != 'list_order'} for row in cities]
    params = [row for row in tables['location_parameters'] if row['location_formatted_id'] != omit_city]
    prefs = {key: value for key, value in snapshot['preferences'].items()
             if not (omit_temperature and key == 'temperature_unit')}
    return {'cities_in_order': cities, 'parameters': params, 'preferences': prefs}


def round2_protected_inventory(snapshot, *, omit_city=None, omit_dark_mode=False):
    """Complete task-2112/2113 business state, excluding SQLite parameter row IDs.

    Breezy 6.2.2 reinserts parameter rows on a unique business-key conflict;
    `_id` can change without any parameter changing. Keep raw IDs in the
    evidence, validate the full raw inventory first (including duplicate and
    orphan rejection), then compare every business field and row count.
    Location identities and absolute list_order remain protected.
    """
    tables = validate_breezy_snapshot(snapshot)
    if snapshot['task_id'] not in (2112, 2113):
        raise BreezyEvidenceError('round2_breezy_projection_requires_round2_task')
    parameters = [{key: value for key, value in row.items() if key != '_id'}
                  for row in tables['location_parameters']
                  if row['location_formatted_id'] != omit_city]
    parameters.sort(key=lambda row: (row['location_formatted_id'], row['source'], row['parameter']))
    return {'tables': {
        'locations': [row for row in tables['locations'] if row['formatted_id'] != omit_city],
        'location_parameters': parameters},
        'preferences': {key: value for key, value in snapshot['preferences'].items()
                        if not (omit_dark_mode and key == 'dark_mode')}}


def round2_business_projection(snapshot):
    """Public complete business projection for new-task persistence audits.

    Raw collection still uses business_projection, including _id, to require
    two identical transactional reads. Old tasks keep their original scoring.
    """
    return round2_protected_inventory(snapshot)


def evaluate_round2(snapshot, initial, task_id, kind):
    if task_id == 2113:
        expected = 'light' if kind == 'handoff' else 'dark'
        return [('explicit_app_dark_mode', app_dark_mode(snapshot) == expected),
            ('all_other_preferences_and_complete_city_inventory_preserved',
             round2_protected_inventory(snapshot, omit_dark_mode=True)
             == round2_protected_inventory(initial, omit_dark_mode=True))]
    targets = [row for row in initial['tables']['locations'] if matches_city(row, PARIS)]
    if len(targets) != 1:
        raise BreezyEvidenceError('breezy_removal_initial_target_not_unique')
    target = targets[0]
    if kind in ('checkpoint', 'handoff'):
        return [('complete_cities_sources_parameters_and_preferences_unchanged',
                 round2_business_projection(snapshot) == round2_business_projection(initial))]
    expected = round2_protected_inventory(initial, omit_city=target['formatted_id'])
    return [('original_french_paris_identity_removed',
             not any(row['formatted_id'] == target['formatted_id'] or matches_city(row, PARIS)
                     for row in snapshot['tables']['locations'])),
            ('exact_remaining_cities_parameters_and_preferences_preserved',
             round2_protected_inventory(snapshot) == expected)]



def instance_protected_inventory(snapshot, *, omit_setting=False):
    """Strict instance projection: only synthetic SQLite parameter IDs are omitted.

    Raw IDs remain present and validated in evidence. Locations, absolute order,
    source identities, parameter keys/values/counts and every other preference
    remain protected; seed tasks continue using their original projections.
    """
    tables = validate_breezy_snapshot(snapshot)
    spec = contract(snapshot['task_id'])
    if 'source_task_id' not in spec:
        raise BreezyEvidenceError('breezy_instance_projection_requires_instance')
    field = 'temperature_unit' if spec['operation'] == 'temperature_unit' else 'dark_mode'
    parameters = [{key: value for key, value in row.items() if key != '_id'}
                  for row in tables['location_parameters']]
    parameters.sort(key=lambda row: (row['location_formatted_id'], row['source'], row['parameter']))
    return {'tables': {'locations': tables['locations'], 'location_parameters': parameters},
            'preferences': {key: value for key, value in snapshot['preferences'].items()
                            if not (omit_setting and key == field)}}


def evaluate_instance(snapshot, initial, task_id, kind):
    spec = contract(task_id)
    if spec['operation'] == 'temperature_unit':
        expected = spec['initial_temperature_unit' if kind == 'handoff' else 'goal_temperature_unit']
        result = ('explicit_temperature_unit', temperature_unit(snapshot) == expected)
    else:
        expected = spec['initial_dark_mode' if kind == 'handoff' else 'goal_dark_mode']
        result = ('explicit_app_dark_mode', app_dark_mode(snapshot) == expected)
    return [result, ('all_other_preferences_and_complete_city_inventory_preserved',
                     instance_protected_inventory(snapshot, omit_setting=True)
                     == instance_protected_inventory(initial, omit_setting=True))]


def validate_breezy_rule(rule):
    required = {'source', 'package', 'task_id', 'kind'}
    if (not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {'ui_check'})
            or rule['source'] != SOURCE or rule['package'] != PACKAGE
            or rule['kind'] not in ('initial', 'checkpoint', 'handoff', 'goal')
            or 'ui_check' in rule and (not isinstance(rule['ui_check'], str) or not rule['ui_check'])):
        raise BreezyEvidenceError('invalid_breezy_rule')
    contract(rule['task_id'])


def evaluate_breezy(rule, state):
    validate_breezy_rule(rule)
    if not isinstance(state, dict):
        raise BreezyEvidenceError('missing_breezy_state')
    snapshot = state.get('breezy_snapshot')
    tables = validate_breezy_snapshot(snapshot)
    task_id, kind = rule['task_id'], rule['kind']
    if snapshot['task_id'] != task_id:
        raise BreezyEvidenceError('breezy_snapshot_task_mismatch')
    if kind == 'initial' or kind == 'checkpoint' and 'initial_breezy_snapshot' not in state:
        conditions = [('task_fixture_'+kind, fixture_valid(snapshot, task_id, checkpoint=kind == 'checkpoint'))]
    else:
        initial = state.get('initial_breezy_snapshot')
        validate_breezy_snapshot(initial)
        if initial['task_id'] != task_id or not (fixture_valid(initial, task_id)
                or fixture_valid(initial, task_id, checkpoint=True)):
            raise BreezyEvidenceError('invalid_breezy_initial_binding')
        if contract(task_id).get('source_task_id') == 2104:
            from resumebench.evaluation.apps.breezy_takeover import evaluate_city
            conditions = evaluate_city(snapshot, initial, contract(task_id), kind, state)
        elif 'source_task_id' in contract(task_id):
            conditions = evaluate_instance(snapshot, initial, task_id, kind)
        elif task_id in (2112, 2113):
            conditions = evaluate_round2(snapshot, initial, task_id, kind)
        elif task_id == 2104:
            targets = [row for row in tables['locations'] if matches_city(row, PARIS)]
            expected = 1 if kind == 'goal' else 0
            omit = targets[0]['formatted_id'] if len(targets) == 1 and expected == 1 else None
            conditions = [('unique_correct_french_paris_count', len(targets) == expected),
                ('all_existing_cities_sources_order_and_preferences_preserved',
                 protected_inventory(snapshot, omit_city=omit) == protected_inventory(initial))]
        else:
            expected = 'f' if kind == 'handoff' else 'c'
            conditions = [('explicit_temperature_unit', temperature_unit(snapshot) == expected),
                ('all_other_preferences_cities_sources_and_order_preserved',
                 protected_inventory(snapshot, omit_temperature=True)
                 == protected_inventory(initial, omit_temperature=True))]
    return {'source': SOURCE, 'status': 'true' if all(passed for _, passed in conditions) else 'false',
        'conditions': [{'name': name, 'status': 'true' if passed else 'false'} for name, passed in conditions]}
