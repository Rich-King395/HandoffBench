"""Immutable, explicitly calibrated contracts for dedicated emulator baselines.

Schema 1 remains the original three-task pilot.  Schema 2 binds a named
catalog profile to its complete app versions and business-state verification;
adding task IDs alone cannot extend an accepted snapshot's scope.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re

PILOT_TASK_IDS = (2001, 2002, 2013)
RAM_PAYLOAD_NAMES = frozenset({"ram.bin", "ram.img"})
PACKAGES = {2001: "com.google.android.deskclock", 2002: "com.android.contacts", 2013: "net.gsantner.markor"}
APP_VERSIONS = {PACKAGES[2001]: "6.2.1", PACKAGES[2002]: "1.7.33", PACKAGES[2013]: "2.10.9"}
ENVIRONMENT = {"android_api": 31, "width": 1080, "height": 2400, "density": 420,
               "locale": "en-US", "orientation": "portrait", "timezone": "Asia/Shanghai"}
VERIFICATION = {"clock": "two_original_disabled_collapsed_alarms", "contacts": "all_provider_tables_empty",
                "clock_music_onboarding_version": 7,
                "android_animations": "window_transition_animator_scales_zero",
                "markor_task_root": "absent", "markor_manage_external_storage": "allow",
                "time_policy": "host_wall_clock_no_fixed_calendar_date"}
CATALOG_PROFILES = ("catalog_v1", "catalog_v2", "catalog_v3", "catalog_v4", "catalog_v5", "catalog_v6", "catalog_v7", "catalog_v8", "catalog_v9", "catalog_v10", "catalog_v11", "catalog_v12", "catalog_v13", "catalog_v14", "catalog_v15")
ONLINE_PROFILES = ("online_v1", "online_v2", "online_v3")
BROWSER_PODCAST_PROFILES = ("browser_podcast_v1", "browser_podcast_v2", "browser_podcast_v3", "browser_podcast_v4", "browser_podcast_v5")
READING_TRANSLATION_PROFILES = ("reading_translation_offline_v1", "reading_translation_offline_v2",
                                "reading_translation_offline_v3", "reading_translation_offline_v4")
HABIT_WEATHER_PROFILES = ("habit_weather_v1", "habit_weather_v2", "habit_weather_v3", "habit_weather_v4", "habit_weather_v5", "habit_weather_v6", "habit_weather_v7", "habit_weather_v8")
FULL_SUITE_PROFILES = ("full_suite_v1", "full_suite_v2", "full_suite_v3", "full_suite_v4", "full_suite_v5", "full_suite_v6")
FULL_SUITE_COMPONENT_PROFILES = ("catalog_v13", "online_v3", "browser_podcast_v4",
                                 "reading_translation_offline_v4", "habit_weather_v7")
HABIT_WEATHER_TASK_IDS = (2102, 2103, 2104, 2105)
HABIT_WEATHER_V2_TASK_IDS = (*HABIT_WEATHER_TASK_IDS, 2110, 2111, 2112, 2113)
HABIT_WEATHER_V3_TASK_IDS = (*HABIT_WEATHER_V2_TASK_IDS, 2118, 2119, 2120, 2121)
HABIT_WEATHER_V4_TASK_IDS = (*HABIT_WEATHER_V3_TASK_IDS, 2134, 2135)
HABIT_WEATHER_V5_TASK_IDS = (*HABIT_WEATHER_V4_TASK_IDS, 2161)
HABIT_WEATHER_V6_TASK_IDS = (*HABIT_WEATHER_V5_TASK_IDS, 2170, 2171, 2172)
HABIT_WEATHER_V7_TASK_IDS = (*HABIT_WEATHER_V6_TASK_IDS, 2197, 2198, 2199, 2200)
HABIT_WEATHER_V8_TASK_IDS = (*HABIT_WEATHER_V7_TASK_IDS, *range(2217, 2224))
READING_TRANSLATION_TASK_IDS = (2098, 2099, 2100, 2101)
READING_TRANSLATION_V2_TASK_IDS = (*READING_TRANSLATION_TASK_IDS, 2106, 2107, 2108, 2109)
READING_TRANSLATION_V3_TASK_IDS = (*READING_TRANSLATION_V2_TASK_IDS, 2114, 2115, 2116, 2117)
READING_TRANSLATION_V4_TASK_IDS = (*READING_TRANSLATION_V3_TASK_IDS, 2130, 2131, 2132, 2133)
BROWSER_PODCAST_TASK_IDS = (2082, 2083, 2084, 2085)
BROWSER_PODCAST_V2_TASK_IDS = (*BROWSER_PODCAST_TASK_IDS, 2086, 2087, 2088, 2089)
BROWSER_PODCAST_V3_TASK_IDS = (*BROWSER_PODCAST_V2_TASK_IDS, 2090, 2091, 2092, 2093)
BROWSER_PODCAST_V4_TASK_IDS = (*BROWSER_PODCAST_V3_TASK_IDS, 2094, 2095, 2096, 2097)
BROWSER_PODCAST_V5_TASK_IDS = (*BROWSER_PODCAST_V4_TASK_IDS, *range(2210,2217))
ONLINE_V1_TASK_IDS = (2054, 2055, 2056, 2057)
ONLINE_V2_TASK_IDS = (*ONLINE_V1_TASK_IDS, 2058, 2059, 2060, 2061)
ONLINE_V3_TASK_IDS = (*ONLINE_V2_TASK_IDS, 2062, 2063, 2064, 2065, 2066, 2067, 2068, 2069)
BASELINE_PROFILES = ("pilot_v1", *CATALOG_PROFILES, *ONLINE_PROFILES, *BROWSER_PODCAST_PROFILES,
                     *READING_TRANSLATION_PROFILES, *HABIT_WEATHER_PROFILES, *FULL_SUITE_PROFILES)
CATALOG_PACKAGES = {
    **{task: "com.google.android.apps.maps" for task in (157, 2007, 2011)},
    **{task: "com.google.android.deskclock" for task in (2001, 2005, 2008)},
    **{task: "com.android.contacts" for task in (2002, 2004, 2009)},
    **{task: "com.google.android.calendar" for task in (2003, 2006, 2010)},
    **{task: "net.gsantner.markor" for task in (2012, 2013)},
    **{task: "org.fossify.filemanager" for task in (2014, 2015)},
    **{task: "org.tasks" for task in (2016, 2017, 2020, 2021)},
    **{task: "org.fossify.gallery" for task in (2018, 2019, 2022, 2023)},
    **{task: "org.videolan.vlc" for task in (2024, 2025)},
    **{task: "org.wikipedia" for task in (2026, 2027)},
}
CATALOG_TASK_IDS = tuple(sorted(CATALOG_PACKAGES))
# Never grow catalog_v1 in place: its manifests and scores retain their scope.
CATALOG_V2_PACKAGES = {
    **CATALOG_PACKAGES,
    **{task: "org.videolan.vlc" for task in (2028, 2029, 2030)},
    **{task: "org.wikipedia" for task in (2031, 2032, 2033)},
}
CATALOG_V2_TASK_IDS = tuple(sorted(CATALOG_V2_PACKAGES))
# Frozen first parameter-instance release. Future additions need a new profile.
CATALOG_V3_PACKAGES = {
    **CATALOG_V2_PACKAGES,
    **{task: "com.google.android.deskclock" for task in (2034, 2035)},
    **{task: "com.android.contacts" for task in (2036, 2037)},
    **{task: "net.gsantner.markor" for task in (2038, 2039)},
    **{task: "org.fossify.filemanager" for task in (2040, 2041)},
    **{task: "org.tasks" for task in (2042, 2043)},
    **{task: "org.fossify.gallery" for task in (2044, 2045)},
}
CATALOG_V3_TASK_IDS = tuple(sorted(CATALOG_V3_PACKAGES))
CATALOG_V4_PACKAGES = {
    **CATALOG_V3_PACKAGES,
    **{task: "com.google.android.apps.maps" for task in (2046, 2047)},
    **{task: "com.google.android.calendar" for task in (2048, 2049)},
    **{task: "org.videolan.vlc" for task in (2050, 2051)},
    **{task: "org.wikipedia" for task in (2052, 2053)},
}
CATALOG_V4_TASK_IDS = tuple(sorted(CATALOG_V4_PACKAGES))
CATALOG_V5_PACKAGES = {
    **CATALOG_V4_PACKAGES,
    **{task: "com.google.android.deskclock" for task in (2070, 2071)},
    **{task: "com.android.contacts" for task in (2072, 2073)},
    **{task: "com.google.android.calendar" for task in (2074, 2075)},
    **{task: "net.gsantner.markor" for task in (2076, 2077)},
    **{task: "org.fossify.filemanager" for task in (2078, 2079)},
    **{task: "org.tasks" for task in (2080, 2081)},
}
CATALOG_V5_TASK_IDS = tuple(sorted(CATALOG_V5_PACKAGES))
CATALOG_V6_PACKAGES = {
    **CATALOG_V5_PACKAGES,
    **{task: "net.gsantner.markor" for task in (2122, 2123)},
    **{task: "com.android.contacts" for task in (2124, 2125)},
    **{task: "com.google.android.deskclock" for task in (2126, 2127)},
    **{task: "com.google.android.calendar" for task in (2128, 2129)},
}
CATALOG_V6_TASK_IDS = tuple(sorted(CATALOG_V6_PACKAGES))
CATALOG_V7_PACKAGES = {
    **CATALOG_V6_PACKAGES,
    **{tid: "org.fossify.gallery" for tid in (2136, 2137)},
    **{tid: "org.videolan.vlc" for tid in (2138, 2139)},
    **{tid: "org.wikipedia" for tid in (2140, 2141)},
}
CATALOG_V7_TASK_IDS = tuple(sorted(CATALOG_V7_PACKAGES))
CATALOG_V8_PACKAGES = {
    **CATALOG_V7_PACKAGES,
    2142: "net.gsantner.markor",
    2143: "org.fossify.filemanager", 2144: "org.fossify.filemanager",
    2145: "org.fossify.gallery",
}
CATALOG_V8_TASK_IDS = tuple(sorted(CATALOG_V8_PACKAGES))
CATALOG_V9_PACKAGES = {
    **CATALOG_V8_PACKAGES,
    **{tid: "com.android.contacts" for tid in (2146, 2147)},
    **{tid: "com.google.android.calendar" for tid in (2148, 2149, 2154, 2155, 2156, 2157)},
    **{tid: "net.gsantner.markor" for tid in (2150, 2151)},
    **{tid: "com.google.android.deskclock" for tid in (2152, 2153)},
}
CATALOG_V9_TASK_IDS = tuple(sorted(CATALOG_V9_PACKAGES))
CATALOG_V10_PACKAGES = {**CATALOG_V9_PACKAGES, 2158: "org.fossify.filemanager",
                       2159: "org.tasks", 2160: "org.tasks", 2162: "org.wikipedia"}
CATALOG_V10_TASK_IDS = tuple(sorted(CATALOG_V10_PACKAGES))
CATALOG_V11_PACKAGES = {
    **CATALOG_V10_PACKAGES,
    **{tid: "org.fossify.filemanager" for tid in (2163, 2164)},
    **{tid: "org.tasks" for tid in (2165, 2166, 2167, 2168, 2169)},
    **{tid: "org.wikipedia" for tid in (2173, 2174)},
}
CATALOG_V11_TASK_IDS = tuple(sorted(CATALOG_V11_PACKAGES))
CATALOG_V12_PACKAGES = {
    **CATALOG_V11_PACKAGES,
    **{tid: "com.android.contacts" for tid in range(2175, 2180)},
    **{tid: "com.google.android.calendar" for tid in (2180, 2181, 2182)},
    2183: "com.google.android.deskclock",
    **{tid: "org.wikipedia" for tid in (2184, 2185, 2186)},
}
CATALOG_V12_TASK_IDS = tuple(sorted(CATALOG_V12_PACKAGES))
CATALOG_V13_PACKAGES = {
    **CATALOG_V12_PACKAGES,
    **{tid: "net.gsantner.markor" for tid in (2187, 2188)},
    **{tid: "org.wikipedia" for tid in range(2189, 2193)},
    **{tid: "org.tasks" for tid in range(2193, 2197)},
}
CATALOG_V13_TASK_IDS = tuple(sorted(CATALOG_V13_PACKAGES))
CATALOG_V14_TASK_IDS = (*CATALOG_V13_TASK_IDS, 2201, 2202)
CATALOG_V15_TASK_IDS = (*CATALOG_V14_TASK_IDS, *range(2203,2210))
CATALOG_APP_VERSIONS = {
    **APP_VERSIONS,
    "com.google.android.apps.maps": "11.129.0103",
    "com.google.android.calendar": "2021.23.2-379299120-release",
    "org.fossify.filemanager": "1.6.1",
    "org.tasks": "13.6.3",
    "org.fossify.gallery": "1.13.1",
    "org.videolan.vlc": "3.7.1",
    "org.wikipedia": "50608-r-2026-09-15",
}
CATALOG_VERIFICATION = {
    **VERIFICATION,
    "time_policy": {"kind": "fixed_before_trial", "utc": "2026-09-20T04:00:00Z", "tolerance_seconds": 120,
                    "auto_time": 0, "auto_time_zone": 0},
    "maps": {"distance_units": "miles", "signed_in": False, "location_mode": 3,
             "location_permissions": ["ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION"],
             "fine_location_appop": "allow_or_foreground",
             "location": {"latitude": 37.7749, "longitude": -122.4194, "tolerance_m": 100}},
    "calendar": {"account": "resumebench.local", "account_type": "LOCAL", "display_name": "ResumeBench",
                 "timezone": "Asia/Shanghai", "events": "empty", "calendar": "absent_or_single_owned"},
    "shared_storage": {"root": "/sdcard/ResumeBench", "state": "absent_or_empty"},
    "filemanager_manage_external_storage": "allow",
    "tasks": {"tasks": "empty", "lists": "builtin_only", "default_list": "Default list", "remote_accounts": "absent"},
    "gallery": {"media": "empty", "favorites": "empty", "recycle_bin": "empty", "database_schema": 10,
                "recycle_root": "/data/user/0/org.fossify.gallery/files/storage"},
    "vlc": {"playlists": "empty", "playlist_members": "empty", "task_media": "absent", "playback": "stopped"},
    "wikipedia": {"pages": "empty", "lists": "default_only", "default_list_id": 1,
                  "default_list_title": "", "default_list_description": "Default collection for your saved articles",
                  "default_list_remote_id": 0},
}
FIELDS = {"schema_version", "backend", "baseline_id", "device_serial", "avd_name", "snapshot_name",
          "allowed_task_ids", "avd_dir", "emulator_binary", "created_at", "dedicated_for_resumebench",
          "identity", "environment", "app_versions", "verification", "snapshot_files", "integrity_scope",
          "creation_evidence", "manifest_sha256"}
IDENTITY_FIELDS = {"avd_name", "avd_config_sha256", "image_sysdir", "android_fingerprint", "emulator_version"}
INTEGRITY_SCOPE = "snapshot_directory_payloads_excluding_mutable_snapshot_pb_and_active_qcow2"


class BaselineError(ValueError):
    pass


def profile_contract(profile="pilot_v1"):
    """Return independent manifest fields for a fixed, versioned profile.

    Profiles specify public baseline state before task-specific fixture seeding,
    not a task's prepared state.  Legacy manifests deliberately gain no fields.
    """
    if profile in FULL_SUITE_PROFILES:
        if profile == "full_suite_v6":
            # Live TLS must use current time; date-bound catalog fixtures stay fixed.
            contract = profile_contract("full_suite_v5")
            contract["profile"] = profile
            contract["verification"]["online_catalog_clock"] = {
                "task_ids": sorted([task for task, package in CATALOG_V13_PACKAGES.items()
                    if package in {"com.google.android.apps.maps", "org.wikipedia"}] + [2201, 2202]),
                "time_policy": {"kind": "host_before_trial", "tolerance_seconds": 120,
                                "auto_time": 0, "auto_time_zone": 0}}
            return contract
        components = {name: profile_contract(name) for name in full_suite_components(profile)}
        return deepcopy({"schema_version": 2, "profile": profile,
            "allowed_task_ids": sorted(task for item in components.values() for task in item["allowed_task_ids"]),
            "environment": ENVIRONMENT,
            "app_versions": {package: version for item in components.values()
                             for package, version in item["app_versions"].items()},
            "verification": {"components": components, "default_component": full_suite_components(profile)[0],
                "runtime_policy": "task_component_before_trial",
                "network_policy": "reading_translation_offline_other_components_wifi_proxy",
                "offline_apps_online_policy": {
                    "com.google.android.apps.translate": "force_stop_before_enabling_network"},
                "translate_startup_policy": "offline_known_history_backup_cancel_once_preserve_business",
                "scope": "all_eighteen_apps_single_snapshot_component_inputs_before_trial"}})
    if profile == "pilot_v1":
        return deepcopy({"schema_version": 1, "allowed_task_ids": list(PILOT_TASK_IDS),
                         "environment": ENVIRONMENT, "app_versions": APP_VERSIONS,
                         "verification": VERIFICATION})
    if profile in HABIT_WEATHER_PROFILES:
        # Independent immutable seed release; the two candidate installations
        # alone do not admit tasks, and no prior manifest changes scope.
        task_ids = {"habit_weather_v1": HABIT_WEATHER_TASK_IDS,
                    "habit_weather_v2": HABIT_WEATHER_V2_TASK_IDS,
                    "habit_weather_v3": HABIT_WEATHER_V3_TASK_IDS, "habit_weather_v4": HABIT_WEATHER_V4_TASK_IDS, "habit_weather_v5": HABIT_WEATHER_V5_TASK_IDS, "habit_weather_v6": HABIT_WEATHER_V6_TASK_IDS, "habit_weather_v7": HABIT_WEATHER_V7_TASK_IDS, "habit_weather_v8": HABIT_WEATHER_V8_TASK_IDS}[profile]
        return deepcopy({"schema_version": 2, "profile": profile,
            "allowed_task_ids": list(task_ids), "environment": ENVIRONMENT,
            "app_versions": {"org.isoron.uhabits": "2.3.1", "org.breezyweather": "6.2.2"},
            "verification": {"android_animations": "window_transition_animator_scales_zero",
                "time_policy": {"kind": "host_before_trial", "tolerance_seconds": 120,
                                "auto_time": 0, "auto_time_zone": 0},
                "accounts": "no_android_accounts",
                "network": {"airplane_mode_on": "0", "wifi_on": "1", "mobile_data": "0",
                            "active_default_network": "present", "scope": "target_android_only"},
                "proxy": {"http_proxy": "10.0.2.2:7890", "global_http_proxy_host": "10.0.2.2",
                          "global_http_proxy_port": "7890", "global_http_proxy_exclusion_list": "",
                          "global_proxy_pac_url": ""},
                "breezy_location_permissions": "fine_coarse_background_all_denied",
                "loop": {"initialized_page": "habits_list", "habits": [
                    {"name": "ResumeBench Read Daily", "question": "Did you read today?", "completed_records": 1},
                    {"name": "Water Plants", "question": "Did you water the plants?", "completed_records": 0},
                    {"name": "Evening Walk", "question": "Did you walk this evening?", "completed_records": 2}],
                    "habit_type": "yes_no", "frequency": "every_day", "reminders": "off",
                    "task_result_names": "absent"},
                "breezy": {"initialized_page": "london_weather", "locations": "london_only",
                           "forecast_source": "metno", "temperature_unit": "f",
                           "current_location": False, "remote_forecast_values": "not_pinned"},
                "scope": "habit_weather_apps_only_task_fixtures_prepared_after_restore"}})
    if profile in READING_TRANSLATION_PROFILES:
        from resumebench.schemas.readera import MATERIALS
        from resumebench.schemas.translate import PROTECTED
        from scripts.translate.environment import offline_assets
        task_ids = {"reading_translation_offline_v1": READING_TRANSLATION_TASK_IDS,
                    "reading_translation_offline_v2": READING_TRANSLATION_V2_TASK_IDS,
                    "reading_translation_offline_v3": READING_TRANSLATION_V3_TASK_IDS,
                    "reading_translation_offline_v4": READING_TRANSLATION_V4_TASK_IDS}[profile]
        # Independent offline state, never a promotion of the online setup
        # snapshot or an extension of an existing task family's manifest.
        return deepcopy({"schema_version": 2, "profile": profile,
            "allowed_task_ids": list(task_ids), "environment": ENVIRONMENT,
            "app_versions": {"org.readera": "26.05.20+2300",
                             "com.google.android.apps.translate": "10.36.61.982514042.1-release"},
            "verification": {"android_animations": "window_transition_animator_scales_zero",
                "time_policy": "host_wall_clock_no_fixed_calendar_date",
                "accounts": "no_android_accounts",
                "network": {"airplane_mode_on": "1", "wifi_on": "0", "mobile_data": "0",
                            "active_default_network": "none", "scope": "target_android_only"},
                "readera": {"initialized_page": "reading_now_or_books_and_documents", "memberships": "empty",
                            "collections": "empty", "documents": list(MATERIALS.values())},
                "translate": {"initialized_page": "empty_english_to_spanish_home", "saved": [PROTECTED],
                              "history": "protection_phrase_only_or_empty", "cloud": "empty",
                              "offline_assets": offline_assets()},
                "scope": "reading_translation_apps_only_task_fixtures_prepared_after_restore"}})
    if profile in BROWSER_PODCAST_PROFILES:
        # A promoted manifest admits explicit instances without changing the
        # seed profile or the common pre-fixture snapshot state contract.
        task_ids = {"browser_podcast_v1": BROWSER_PODCAST_TASK_IDS,
                    "browser_podcast_v2": BROWSER_PODCAST_V2_TASK_IDS,
                    "browser_podcast_v3": BROWSER_PODCAST_V3_TASK_IDS,
                    "browser_podcast_v4": BROWSER_PODCAST_V4_TASK_IDS,
                    "browser_podcast_v5": BROWSER_PODCAST_V5_TASK_IDS}[profile]
        return deepcopy({"schema_version": 2, "profile": profile,
            "allowed_task_ids": list(task_ids), "environment": ENVIRONMENT,
            "app_versions": {"com.android.chrome": "91.0.4472.114",
                             "de.danoeh.antennapod": "3.12.2"},
            "verification": {"android_animations": "window_transition_animator_scales_zero",
                "time_policy": {"kind": "host_before_trial", "tolerance_seconds": 120,
                                "auto_time": 0, "auto_time_zone": 0},
                "accounts": "no_android_accounts",
                "chrome": "initialized_browser_without_resumebench_bookmarks",
                "antennapod": {"initialized": True, "subscribed_feeds": "empty",
                    "queue": "empty", "favorites": "empty", "fixture_feeds": "absent",
                    "cached_remote_preview_feeds": "allowed", "playback": "inactive"},
                "proxy": {"http_proxy": "10.0.2.2:7890", "global_http_proxy_host": "10.0.2.2",
                          "global_http_proxy_port": "7890", "global_http_proxy_exclusion_list": "",
                          "global_proxy_pac_url": ""},
                "scope": "browser_podcast_apps_only_task_assets_prepared_after_restore"}})
    if profile in ONLINE_PROFILES:
        # Keep the seed release frozen. A new manifest is required even when
        # the new tasks use the same guest snapshot and App versions.
        task_ids = {"online_v1": ONLINE_V1_TASK_IDS, "online_v2": ONLINE_V2_TASK_IDS,
                    "online_v3": ONLINE_V3_TASK_IDS}[profile]
        return deepcopy({"schema_version": 2, "profile": profile,
            "allowed_task_ids": list(task_ids), "environment": ENVIRONMENT,
            "app_versions": {"com.amazon.mShop.android.shopping": "32.17.0.100",
                             "com.google.android.youtube": "20.10.41"},
            "verification": {"android_animations": "window_transition_animator_scales_zero",
                "time_policy": {"kind": "host_before_trial", "tolerance_seconds": 120,
                                "auto_time": 0, "auto_time_zone": 0},
                "accounts": "no_android_accounts_and_guest_app_ui",
                "amazon": "initialized_amazon_com_guest_home",
                "youtube": "initialized_guest_home_no_active_player",
                "youtube_accessibility": {"accessibility_player": True,
                                          "hide_player_controls": "Never"},
                "scope": "online_guest_apps_only_not_other_app_business_inventories"}})
    if profile in CATALOG_PROFILES:
        task_ids = {"catalog_v1": CATALOG_TASK_IDS, "catalog_v2": CATALOG_V2_TASK_IDS,
                    "catalog_v3": CATALOG_V3_TASK_IDS, "catalog_v4": CATALOG_V4_TASK_IDS,
                    "catalog_v5": CATALOG_V5_TASK_IDS, "catalog_v6": CATALOG_V6_TASK_IDS, "catalog_v7": CATALOG_V7_TASK_IDS, "catalog_v8": CATALOG_V8_TASK_IDS, "catalog_v9": CATALOG_V9_TASK_IDS, "catalog_v10": CATALOG_V10_TASK_IDS, "catalog_v11": CATALOG_V11_TASK_IDS, "catalog_v12": CATALOG_V12_TASK_IDS, "catalog_v13": CATALOG_V13_TASK_IDS, "catalog_v14": CATALOG_V14_TASK_IDS, "catalog_v15": CATALOG_V15_TASK_IDS}[profile]
        # Both versions start with empty business inventories. New media and
        # reading preferences are explicitly established by each task prepare.
        return deepcopy({"schema_version": 2, "profile": profile, "allowed_task_ids": list(task_ids),
                         "environment": ENVIRONMENT, "app_versions": CATALOG_APP_VERSIONS,
                         "verification": CATALOG_VERIFICATION})
    raise BaselineError("Unknown dedicated baseline profile")


def full_suite_components(profile="full_suite_v1"):
    if profile not in FULL_SUITE_PROFILES:
        raise BaselineError("Unknown full-suite profile")
    if profile in {"full_suite_v5", "full_suite_v6"}:
        return ("catalog_v15", "online_v3", "browser_podcast_v5", "reading_translation_offline_v4", "habit_weather_v8")
    if profile == "full_suite_v4":
        return ("catalog_v15", "online_v3", "browser_podcast_v5", *FULL_SUITE_COMPONENT_PROFILES[3:])
    return (({"full_suite_v2":"catalog_v14", "full_suite_v3":"catalog_v15"}[profile], *FULL_SUITE_COMPONENT_PROFILES[1:])
            if profile != "full_suite_v1" else FULL_SUITE_COMPONENT_PROFILES)


def full_suite_component_for_task(task_id, profile="full_suite_v1"):
    """Resolve the frozen legacy task identity, never a public display number."""
    if type(task_id) is not int:
        raise BaselineError("Full-suite task context requires an integer legacy task ID")
    for component in full_suite_components(profile):
        if task_id in profile_contract(component)["allowed_task_ids"]:
            return component
    raise BaselineError("Requested task is outside the full-suite baseline profile")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def manifest_digest(value):
    return digest({key: item for key, item in value.items() if key != "manifest_sha256"})


def _name(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value):
        raise BaselineError(f"Invalid {label}")


def validate_baseline(value, *, device=None, task_ids=None):
    if (not isinstance(value, dict) or type(value.get("schema_version")) is not int
            or value["schema_version"] not in (1, 2) or value.get("backend") != "android_emulator_snapshot"
            or value.get("dedicated_for_resumebench") is not True):
        raise BaselineError("Unsupported or incomplete dedicated baseline manifest")
    schema = value["schema_version"]
    if set(value) != (FIELDS if schema == 1 else FIELDS | {"profile"}):
        raise BaselineError("Unsupported or incomplete dedicated baseline manifest")
    if schema == 2 and value["profile"] not in (*CATALOG_PROFILES, *ONLINE_PROFILES, *BROWSER_PODCAST_PROFILES,
                                                    *READING_TRANSLATION_PROFILES, *HABIT_WEATHER_PROFILES,
                                                    *FULL_SUITE_PROFILES):
        raise BaselineError("Unsupported baseline profile")
    contract = profile_contract("pilot_v1" if schema == 1 else value["profile"])
    for key in ("baseline_id", "avd_name", "snapshot_name"):
        _name(value[key], key)
    serial = value["device_serial"]
    if not isinstance(serial, str) or not re.fullmatch(r"emulator-[0-9]{4,5}", serial):
        raise BaselineError("A named Android emulator serial is required")
    if device is not None and device != serial:
        raise BaselineError("Baseline belongs to another device")
    if (value["allowed_task_ids"] != contract["allowed_task_ids"]
            or any(type(n) is not int for n in value["allowed_task_ids"])):
        raise BaselineError("Task scope differs from the accepted baseline profile")
    if task_ids is not None and any(type(n) is not int or n not in contract["allowed_task_ids"] for n in task_ids):
        raise BaselineError("Requested task is outside the accepted baseline profile")
    for key in ("avd_dir", "emulator_binary", "creation_evidence"):
        if not isinstance(value[key], str) or not Path(value[key]).is_absolute():
            raise BaselineError(f"{key} must be an absolute host path")
    if not value["avd_dir"].endswith(".avd"):
        raise BaselineError("AVD directory must identify a dedicated .avd directory")
    try:
        created = datetime.fromisoformat(value["created_at"])
        if created.tzinfo is None:
            raise ValueError("timezone missing")
    except (TypeError, ValueError) as exc:
        raise BaselineError("Invalid baseline creation timestamp") from exc
    identity = value["identity"]
    if (not isinstance(identity, dict) or set(identity) != IDENTITY_FIELDS
            or identity["avd_name"] != value["avd_name"]
            or any(not isinstance(v, str) or not v.strip() for v in identity.values())
            or not re.fullmatch(r"[a-f0-9]{64}", identity["avd_config_sha256"])):
        raise BaselineError("Incomplete AVD/image/emulator identity")
    if any(value[key] != contract[key] for key in ("environment", "app_versions", "verification")):
        raise BaselineError("Baseline verification contract differs from the calibrated profile")
    if schema == 2 and any(digest(value[key]) != digest(contract[key])
                           for key in ("environment", "app_versions", "verification")):
        raise BaselineError("Catalog verification contract contains noncanonical field types")
    if value["integrity_scope"] != INTEGRITY_SCOPE:
        raise BaselineError("Unknown snapshot integrity policy")
    files = value["snapshot_files"]
    if not isinstance(files, list) or not files:
        raise BaselineError("Snapshot payload evidence is required")
    seen = set()
    for item in files:
        if not isinstance(item, dict) or set(item) != {"path", "size", "sha256"}:
            raise BaselineError("Invalid snapshot payload record")
        name = item["path"]
        if (not isinstance(name, str) or name in seen or PurePosixPath(name).is_absolute()
                or any(p in ("", ".", "..") for p in name.split("/")) or name == "snapshot.pb"
                or type(item["size"]) is not int or item["size"] < 0
                or not isinstance(item["sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", item["sha256"])):
            raise BaselineError("Unsafe or incomplete snapshot payload binding")
        seen.add(name)
    ram = [item for item in files if item["path"] in RAM_PAYLOAD_NAMES]
    if len(ram) != 1 or ram[0]["size"] <= 0 or value["manifest_sha256"] != manifest_digest(value):
        raise BaselineError("Missing RAM snapshot or altered baseline manifest")
    return deepcopy(value)


def load_baseline(path, *, device=None, task_ids=None):
    """Pure local validation; no device, session, subprocess or mutation."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4_194_304:
        raise BaselineError("Baseline must be an existing regular JSON manifest")
    def unique_object(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise BaselineError("Duplicate baseline JSON field: " + key)
            result[key] = item
        return result

    def invalid_constant(value):
        raise BaselineError("Non-finite baseline JSON value: " + value)

    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                           parse_constant=invalid_constant)
    except (OSError, ValueError) as exc:
        raise BaselineError("Cannot read baseline manifest") from exc
    return validate_baseline(value, device=device, task_ids=task_ids)


def write_baseline(path, value):
    """Exclusive, fsynced and read-only publication; never replace a baseline."""
    value = {**deepcopy(value), "manifest_sha256": manifest_digest(value)}
    validate_baseline(value)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
        os.fchmod(stream.fileno(), 0o444)
    parent = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(parent)
    finally:
        os.close(parent)
    return value
