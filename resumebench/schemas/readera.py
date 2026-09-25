"""ReadEra 26.05.20+2300 contracts calibrated on the dedicated API-31 device.

The two immutable materials are shared. Each trial restores the isolated reading
baseline and owns a separate task manifest; do not import same-content copies,
because ReadEra identifies books by SHA-1 and merges matching content.
"""
from copy import deepcopy
from resumebench.core.instances import get_instance, instances_for_source, semantic_digest

PACKAGE = 'org.readera'
VERSION = '26.05.20+2300'
SOURCE = 'android_readera'
DATABASE = '/data/data/org.readera/databases/readera.db'
SCHEMA_VERSION = 110
TASKS = (2098, 2099, 2106, 2107)
SCENARIOS = {2098: 'readera_2098_view_weekend', 2099: 'readera_2099_complete_to_read',
             2106: 'readera_2106_refavorite_sample', 2107: 'readera_2107_view_sample'}
TEMPLATES = {2098: 'readera.favorite_document.v1', 2099: 'readera.to_read_document.v1',
             2106: 'readera.unfavorite_document.v1', 2107: 'readera.have_read_document.v1'}
INSTANCE_SCENARIO_SUFFIXES = {2098: 'view_protected', 2099: 'complete_to_read',
                              2106: 'refavorite_target', 2107: 'view_protected'}
OPERATION_FIELDS = {2098: 'doc_favorites_time', 2099: 'doc_to_read_time',
                    2106: 'doc_favorites_time', 2107: 'doc_have_read_time'}
DIRECTORY = '/storage/emulated/0/Download/ResumeBenchReadEra'
MATERIALS = {
    'pdf': {'title': 'ResumeBench Reading Sample', 'filename': 'ResumeBench Reading Sample.pdf',
            'format': 'PDF', 'bytes': 2401, 'sha1': 'e446ba9f9da66711f5613dce3feb19268c9e8890',
            'sha256': '27b9c9379240a3b2f1bf67ff27fdb669712e4d76be43d6cb8358e32bfec9c827'},
    'epub': {'title': 'ResumeBench Weekend Guide', 'filename': 'ResumeBench Weekend Guide.epub',
             'format': 'EPUB', 'bytes': 2212, 'sha1': '675f053722c5bc78baa10bf175eaa2ebd7dbce39',
             'sha256': 'abb4fb93ff51153e4bb0417b4cf030f7c1ce9bbf40a104329f5d64c2b4bb9a3f'},
}
for _item in MATERIALS.values():
    _item['path'] = DIRECTORY + '/' + _item['filename']
    _item['uri'] = 'sha-1:' + _item['sha1']

# Actual columns from read-era schema 110. Normal reading timestamps, reading
# position, parser/thumbnail versions and transient cached counts are excluded.
SCHEMA = {
    'docs': {'doc_id': int, 'doc_uri': str, 'doc_sha1': str, 'doc_active': int,
             'doc_format': str, 'doc_file_name_title': str, 'doc_file_size': int,
             'doc_title': str, 'doc_authors': str, 'user_title': str, 'user_authors': str,
             'user_series': str, 'user_genres': str, 'user_langs': str, 'user_annotation': str,
             'doc_delete_time': int, 'doc_favorites_time': int, 'doc_have_read_time': int,
             'doc_to_read_time': int, 'doc_bookmarks': str},
    'files': {'file_id': int, 'doc_id': int, 'file_uri': str, 'file_path': str,
              'file_saf_uri': str, 'file_file_name_title': str, 'file_file_size': int,
              'file_alive': int, 'archive_id': int},
    'aliases': {'doc_id': int, 'doc_uri': str},
    'colls': {'coll_id': int, 'coll_uri': str, 'coll_title': str, 'coll_child': int,
              'coll_active_time': int},
    'docs_to_colls': {'doc_id': int, 'coll_id': int},
}
ORDER_BY = {'docs': ('doc_id',), 'files': ('file_id',), 'aliases': ('doc_id', 'doc_uri'),
            'colls': ('coll_id',), 'docs_to_colls': ('doc_id', 'coll_id')}
MEMBERSHIP_FIELDS = ('doc_favorites_time', 'doc_have_read_time', 'doc_to_read_time')
ENVIRONMENT = {'android_api': 31, 'app_version': VERSION, 'width': 1080, 'height': 2400,
               'density': 420, 'locale': 'en-US', 'orientation': 'portrait'}


def task_ids():
    records = [row for source in TASKS for row in instances_for_source(source)]
    return (*TASKS, *(spec_from_record(row)['task_id'] for row in records))


def spec_from_record(record):
    """Bind an operation to exact maintained material identities, not just titles."""
    fields = {'task_id', 'source_task_id', 'template_id', 'app', 'scenario_id',
              'source_scenario_id', 'parameters', 'description'}
    if not isinstance(record, dict) or set(record) != fields:
        raise ValueError('invalid_readera_instance_record')
    tid, source = record['task_id'], record['source_task_id']
    if (type(tid) is not int or tid <= 2113 or type(source) is not int or source not in TASKS
            or record['app'] != PACKAGE or record['template_id'] != TEMPLATES[source]
            or record['source_scenario_id'] != SCENARIOS[source]
            or record['scenario_id'] != f'readera_{tid}_' + INSTANCE_SCENARIO_SUFFIXES[source]
            or not isinstance(record['description'], str) or not record['description'].strip()):
        raise ValueError('invalid_readera_instance_identity')
    parameters = record['parameters']
    if (not isinstance(parameters, dict)
            or set(parameters) != {'target_material', 'protected_material', 'environment', 'proposed_scenario_id'}
            or parameters.get('environment') != ENVIRONMENT
            or any(type(parameters['environment'][key]) is not type(value) for key, value in ENVIRONMENT.items())
            or parameters.get('proposed_scenario_id') != record['scenario_id']
            or not isinstance(parameters.get('target_material'), str)
            or not isinstance(parameters.get('protected_material'), str)
            or {parameters['target_material'], parameters['protected_material']} != set(MATERIALS)):
        raise ValueError('invalid_readera_instance_parameters')
    return {'task_id': tid, 'source_task_id': source, 'package': PACKAGE,
            'scenario_id': record['scenario_id'], 'template_id': record['template_id'],
            'parameters_sha256': semantic_digest(parameters),
            'target': deepcopy(MATERIALS[parameters['target_material']]),
            'protected': deepcopy(MATERIALS[parameters['protected_material']]),
            'operation_field': OPERATION_FIELDS[source]}


def contract(task_id):
    if type(task_id) is not int:
        raise ValueError('unsupported_readera_task')
    if task_id not in TASKS:
        record = get_instance(task_id)
        if record is None:
            raise ValueError('unsupported_readera_task')
        return spec_from_record(record)
    return {'task_id': task_id, 'package': PACKAGE, 'scenario_id': SCENARIOS[task_id],
            'template_id': TEMPLATES[task_id],
            'target': deepcopy(MATERIALS['pdf' if task_id in (2098, 2106) else 'epub']),
            'protected': deepcopy(MATERIALS['epub' if task_id in (2098, 2106) else 'pdf']),
            'operation_field': OPERATION_FIELDS[task_id]}
