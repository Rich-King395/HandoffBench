"""Explicit parameter instances; operation inheritance never substitutes identity.

The sidecar is private benchmark configuration, not an Agent observation. Old
tasks need no metadata and retain their existing code paths. Unknown IDs do not
inherit an operation by numeric range or by a matching display name.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from resumebench.paths import CONFIG_DIR
from resumebench.core.numbering import retired_instances

INSTANCE_PATH = CONFIG_DIR / "instances.json"
TEMPLATES = {
    2011: ("task_2011.v1", "com.google.android.apps.maps"),
    2110: ('loop.archive_habit.v1', 'org.isoron.uhabits'),
    2111: ('loop.delete_habit.v1', 'org.isoron.uhabits'),
    2018: ('task_2018.v1', 'org.fossify.gallery'),
    2022: ('task_2022.v1', 'org.fossify.gallery'),
    2028: ('task_2028.v1', 'org.videolan.vlc'),
    2031: ('task_2031.v1', 'org.wikipedia'),
    2032: ('task_2032.v1', 'org.wikipedia'),

    2001: ("task_2001.v1", "com.google.android.deskclock"),
    2002: ("task_2002.v1", "com.android.contacts"),
    2003: ("task_2003.v1", "com.google.android.calendar"),
    2004: ("task_2004.v1", "com.android.contacts"),
    2005: ("task_2005.v1", "com.google.android.deskclock"),
    2006: ("task_2006.v1", "com.google.android.calendar"),

    2012: ("task_2012.v1", "net.gsantner.markor"),
    2102: ("loop.create_habit.v1", "org.isoron.uhabits"),
    2103: ("loop.rename_habit.v1", "org.isoron.uhabits"),
    2104: ("breezy.add_city.v1", "org.breezyweather"),
    2105: ("breezy.temperature_unit.v1", "org.breezyweather"),
    2113: ("breezy.app_dark_mode.v1", "org.breezyweather"),
    2098: ("readera.favorite_document.v1", "org.readera"),
    2099: ("readera.to_read_document.v1", "org.readera"),
    2100: ("translate.save_offline_phrase.v1", "com.google.android.apps.translate"),
    2101: ("translate.remove_saved_phrase.v1", "com.google.android.apps.translate"),
    2106: ("readera.unfavorite_document.v1", "org.readera"),
    2107: ("readera.have_read_document.v1", "org.readera"),
    2108: ("translate.copy_translation.v1", "com.google.android.apps.translate"),
    2109: ("translate.delete_local_history.v1", "com.google.android.apps.translate"),
    157: ("maps.plan_driving_route.v1", "com.google.android.apps.maps"),
    2010: ("calendar.delete_event_preserve_other.v1", "com.google.android.calendar"),
    2025: ("vlc.playback_speed.v1", "org.videolan.vlc"),
    2026: ("wikipedia.save_article.v1", "org.wikipedia"),
    2008: ("clock.delete_obsolete_alarm.v1", "com.google.android.deskclock"),
    2009: ("contacts.favorite_existing_contact.v1", "com.android.contacts"),
    2013: ("markor.append_note.v1", "net.gsantner.markor"),
    2015: ("filemanager.rename_file.v1", "org.fossify.filemanager"),
    2143: ("filemanager.create_directory.v1", "org.fossify.filemanager"),
    2016: ("task_2016.v1", "org.tasks"),
    2017: ("tasks.complete_existing_items.v1", "org.tasks"),
    2023: ("gallery.rename_image.v1", "org.fossify.gallery"),
    2055: ("amazon.search_sort.v1", "com.amazon.mShop.android.shopping"),
    2058: ("amazon.search_brand_filter.v1", "com.amazon.mShop.android.shopping"),
    2059: ("amazon.product_color.v1", "com.amazon.mShop.android.shopping"),
    2057: ("youtube.playback_speed.v1", "com.google.android.youtube"),
    2060: ("youtube.search_type_filter.v1", "com.google.android.youtube"),
    2061: ("youtube.autoplay_setting.v1", "com.google.android.youtube"),
    2082: ("chrome.save_bookmark.v1", "com.android.chrome"),
    2083: ("chrome.delete_bookmark.v1", "com.android.chrome"),
    2084: ("antennapod.favorite_episode.v1", "de.danoeh.antennapod"),
    2085: ("antennapod.enqueue_episode.v1", "de.danoeh.antennapod"),
    2090: ("chrome.rename_bookmark.v1", "com.android.chrome"),
    2091: ("chrome.move_bookmark.v1", "com.android.chrome"),
    2092: ("antennapod.unfavorite_episode.v1", "de.danoeh.antennapod"),
    2093: ("antennapod.remove_queue_episode.v1", "de.danoeh.antennapod"),
}
TEMPLATE_SCENARIOS = {
    2011: "maps_2011_set_kilometers",
    2110: 'loop_2110_complete_archive',
    2111: 'loop_2111_cancel_delete',
    2018: 'gallery_2018_browse_weekend',
    2022: 'gallery_2022_undo_first_favorite',
    2028: 'vlc_2028_user_deletes_then_views_keep',
    2031: 'wikipedia_2031_fill_description',
    2032: 'wikipedia_2032_inspect_keep_before_delete',

    2001: "clock_2001_label_alarm",
    2002: "contacts_2002_fill_phone",
    2003: "calendar_2003_add_description",
    2004: "contacts_2004_fill_email",
    2005: "clock_2005_set_weekdays",
    2006: "calendar_2006_set_start",

    2012: "markor_2012_write_first_item",
    2102: "loop_2102_complete_creation",
    2103: "loop_2103_discard_rename",
    2104: "breezy_2104_view_london",
    2105: "breezy_2105_revert_fahrenheit",
    2113: "breezy_2113_revert_light",
    2098: "readera_2098_view_weekend",
    2099: "readera_2099_complete_to_read",
    2100: "translate_2100_unsave_completed_phrase",
    2101: "translate_2101_complete_remove_phrase",
    2106: "readera_2106_refavorite_sample",
    2107: "readera_2107_view_sample",
    2108: "translate_2108_copy_another_phrase",
    2109: "translate_2109_complete_delete_history",
    157: "maps_157_inspect_place",
    2010: "calendar_2010_protect_review_note",
    2025: "vlc_2025_finish_playback_settings",
    2026: "wikipedia_2026_inspect_related_article",
    2008: "clock_2008_delete_obsolete_alarm",
    2009: "contacts_2009_view_taylor",
    2013: "markor_2013_browse_weekend",
    2015: "filemanager_2015_finish_rename",
    2143: "filemanager_2143_fill_folder_name",
    2016: "tasks_2016_supply_due_date",
    2017: "tasks_2017_reopen_completed_item",
    2023: "gallery_2023_finish_rename",
    2055: "amazon_2055_revert_sort",
    2058: "amazon_2058_compare_five_star",
    2059: "amazon_2059_compare_black",
    2057: "youtube_2057_restore_normal_speed",
    2060: "youtube_2060_browse_channels",
    2061: "youtube_2061_finish_autoplay_off",
    2082: "chrome_2082_inspect_other_tab",
    2083: "chrome_2083_finish_delete_bookmark",
    2084: "antennapod_2084_view_weekend",
    2085: "antennapod_2085_remove_queued_travel",
    2090: "chrome_2090_inspect_reading_bookmark",
    2091: "chrome_2091_move_bookmark_back",
    2092: "antennapod_2092_complete_unfavorite_view_protected",
    2093: "antennapod_2093_requeue_removed_target",
}
# Stable report identities for original seeds. Only entries also declared in
# TEMPLATES with a maintained renderer and fixture contract authorize children.
SEED_TEMPLATE_IDS = {
    2142: "markor.rename_note.v1",
    2143: "filemanager.create_directory.v1",
    2144: "filemanager.copy_file.v1",
    2145: "gallery.trash_image.v1",
    2110: "loop.archive_habit.v1",
    2111: "loop.delete_habit.v1",
    2112: "breezy.remove_city.v1",
    2113: "breezy.app_dark_mode.v1",
    2106: "readera.unfavorite_document.v1",
    2107: "readera.have_read_document.v1",
    2108: "translate.copy_translation.v1",
    2109: "translate.delete_local_history.v1",
    2102: "loop.create_habit.v1",
    2103: "loop.rename_habit.v1",
    2104: "breezy.add_city.v1",
    2105: "breezy.temperature_unit.v1",
    2098: "readera.favorite_document.v1",
    2099: "readera.to_read_document.v1",
    2100: "translate.save_offline_phrase.v1",
    2101: "translate.remove_saved_phrase.v1",
    2090: "chrome.rename_bookmark.v1",
    2091: "chrome.move_bookmark.v1",
    2092: "antennapod.unfavorite_episode.v1",
    2093: "antennapod.remove_queue_episode.v1",
    2082: "chrome.save_bookmark.v1",
    2083: "chrome.delete_bookmark.v1",
    2084: "antennapod.favorite_episode.v1",
    2085: "antennapod.enqueue_episode.v1",
    2054: "amazon.product_detail.v1",
    2055: "amazon.search_sort.v1",
    2056: "youtube.find_paused_video.v1",
    2057: "youtube.playback_speed.v1",
    2058: "amazon.search_brand_filter.v1",
    2059: "amazon.product_color.v1",
    2060: "youtube.search_type_filter.v1",
    2061: "youtube.autoplay_setting.v1",
}
SUITE_BINDINGS_FILE = "suite_bindings.json"
SUITE_SECTIONS = ("tasks", "scenarios", "flows", "locators", "checks", "recipes")


class InstanceError(ValueError):
    pass


def _pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise InstanceError(f"Duplicate instance configuration key: {key}")
        value[key] = item
    return value


def load_instances(path=None):
    path = Path(path) if path is not None else INSTANCE_PATH
    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
    if (not isinstance(value, dict) or set(value) != {"version", "instances"}
            or type(value["version"]) is not int or value["version"] != 1
            or not isinstance(value["instances"], list)):
        raise InstanceError("Invalid instance sidecar version/shape")
    result, scenarios = {}, set()
    retired = retired_instances()
    fields = {"task_id", "source_task_id", "template_id", "app", "scenario_id",
              "source_scenario_id", "parameters", "description"}
    for row in value["instances"]:
        if not isinstance(row, dict) or set(row) != fields:
            raise InstanceError("Instance has missing or unknown fields")
        tid, source = row["task_id"], row["source_task_id"]
        if type(tid) is int and tid in retired:
            raise InstanceError(f"Instance task {tid} is retired and cannot be registered")
        if (type(tid) is not int or tid <= 2033 or tid in result
                or tid in TEMPLATES or tid in SEED_TEMPLATE_IDS
                or type(source) is not int or source not in TEMPLATES
                or (row["template_id"], row["app"]) != TEMPLATES[source]):
            raise InstanceError("Instance identity or template binding is invalid")
        for key in ("scenario_id", "source_scenario_id", "description"):
            if not isinstance(row[key], str) or not row[key].strip():
                raise InstanceError(f"Instance {key} must be a nonempty string")
        prefix = TEMPLATE_SCENARIOS[source].split("_", 1)[0] + f"_{tid}_"
        if (row["source_scenario_id"] != TEMPLATE_SCENARIOS[source]
                or not row["scenario_id"].startswith(prefix)):
            raise InstanceError("Instance takeover does not match its explicit source and task namespace")
        if row["scenario_id"] in scenarios:
            raise InstanceError("Duplicate instance scenario identity")
        params = row["parameters"]
        if not isinstance(params, dict) or not params:
            raise InstanceError("Instance parameters must be a nonempty object")
        if params.get("proposed_scenario_id") != row["scenario_id"]:
            raise InstanceError("Parameter/scenario identity mismatch")
        if source in (2012, 2013, 2015, 2143, 2018, 2022, 2023, 2025, 2028) and params.get("root") != f"/sdcard/ResumeBench/{tid}":
            raise InstanceError("Instance storage must use its own exact task root")
        scenarios.add(row["scenario_id"])
        result[tid] = deepcopy(row)
    return result


def get_instance(task_id):
    if type(task_id) is not int:
        raise InstanceError("Task identity must be an integer")
    return load_instances().get(task_id)


def instances_for_source(source_task_id):
    if type(source_task_id) is not int:
        raise InstanceError("Source identity must be an integer")
    return tuple(row for row in load_instances().values() if row["source_task_id"] == source_task_id)


def source_task_id(task_id):
    """Select an operation only. Keep the real ID in rules, files and receipts."""
    row = get_instance(task_id)
    return row["source_task_id"] if row is not None else task_id


def instance_metadata(task_id):
    retired = retired_instances().get(task_id)
    if retired is not None:
        return {key: retired[key] for key in ("template_id", "source_task_id", "parameters_sha256")}
    row = get_instance(task_id)
    if row is None:
        return {"template_id": SEED_TEMPLATE_IDS.get(task_id, TEMPLATES.get(task_id, (f"task_{task_id}.v1", ""))[0]),
                "source_task_id": task_id, "parameters_sha256": None}
    digest = hashlib.sha256(json.dumps(row["parameters"], ensure_ascii=False,
                                      sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"template_id": row["template_id"], "source_task_id": row["source_task_id"],
            "parameters_sha256": digest}


def semantic_digest(value):
    """Stable semantic digest; formatting and object-key order are immaterial."""
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def suite_instance_fragment(documents, task_id):
    """Collect an instance's actual six-file contract, excluding legacy tasks.

    Task and recipe identity, all owned entries/scenarios, and every namespaced
    rule/flow/locator are sealed. References to shared legacy controls remain
    protected by the existing whole-source freeze; this is a stale-parameter
    check, not a signature or a replacement for batch source verification.
    """
    try:
        if not documents or set(documents) - set(SUITE_SECTIONS):
            raise InstanceError("Unknown or missing instance configuration sections")
        result = {}
        for name, identity in (("tasks", "id"), ("recipes", "task_id")):
            if name in documents:
                selected = [row for row in documents[name][name] if row[identity] == task_id]
                if len(selected) != 1:
                    raise InstanceError(f"Instance binding needs exactly one {name} record")
                result[name] = selected
        if "scenarios" in documents:
            entries = {key: value for key, value in documents["scenarios"]["entries"].items()
                       if value["task_id"] == task_id}
            scenarios = [row for row in documents["scenarios"]["scenarios"] if row["entry_id"] in entries]
            if not entries or not scenarios:
                raise InstanceError("Instance binding needs its owned entries and scenarios")
            result["scenarios"] = {"entries": entries, "scenarios": scenarios}
        pattern = re.compile(r"(?:^|_)" + str(task_id) + r"(?:_|$)")
        for name in ("flows", "locators", "checks"):
            if name in documents:
                result[name] = {key: value for key, value in documents[name][name].items() if pattern.search(key)}
        return result
    except (KeyError, TypeError, AttributeError) as exc:
        raise InstanceError("Malformed configuration in instance binding") from exc


def build_suite_bindings(documents, records):
    """Build receipts only after rendering the declared parameter records."""
    if set(documents) != set(SUITE_SECTIONS):
        raise InstanceError("Creating a binding needs all six configuration documents")
    return {"version": 1, "instances": {
        str(tid): {"record_sha256": semantic_digest(record),
                   "parameters_sha256": semantic_digest(record["parameters"]),
                   "sections_sha256": {name: semantic_digest(value) for name, value in
                                        suite_instance_fragment(documents, tid).items()}}
        for tid, record in sorted(records.items())}}


def validate_suite_bindings(documents, bindings, records, task_ids):
    """Fail before device mutation if sidecar or derived configuration is stale."""
    if (not isinstance(bindings, dict) or set(bindings) != {"version", "instances"}
            or type(bindings["version"]) is not int or bindings["version"] != 1
            or not isinstance(bindings["instances"], dict)):
        raise InstanceError("Invalid parameter-instance suite binding manifest")
    for tid in task_ids:
        if tid not in records:
            raise InstanceError(f"No declared parameter record for instance {tid}")
        declared = bindings["instances"].get(str(tid))
        if (not isinstance(declared, dict)
                or set(declared) != {"record_sha256", "parameters_sha256", "sections_sha256"}
                or declared["record_sha256"] != semantic_digest(records[tid])
                or declared["parameters_sha256"] != semantic_digest(records[tid]["parameters"])
                or not isinstance(declared["sections_sha256"], dict)
                or set(declared["sections_sha256"]) != set(SUITE_SECTIONS)
                or any(not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None
                       for value in declared["sections_sha256"].values())
                or any(declared["sections_sha256"][name] != semantic_digest(value)
                       for name, value in suite_instance_fragment(documents, tid).items())):
            raise InstanceError(f"Instance {tid} parameters or derived configuration differ from suite_bindings.json; rebuild the instance suite")
