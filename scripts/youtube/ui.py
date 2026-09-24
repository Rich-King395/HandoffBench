"""Calibrated public controls shared by YouTube preparation and configuration."""
from resumebench.evaluation.apps import youtube_evidence as yt

ENVIRONMENT = {"android_api": 31, "app_version": yt.VERSION, "width": 1080, "height": 2400,
               "density": 420, "locale": "en-US", "orientation": "portrait"}


def condition(name, resource=None, *, count=1, prefixes=None, regex=None, **attributes):
    if resource:
        attributes["resource-id"] = yt.PREFIX + resource
    row = {"name": name, "exactly": count}
    if attributes:
        row["equals"] = attributes
    if prefixes:
        row["prefixes"] = prefixes
    if regex:
        row["regex"] = regex
    return row


def rule(*conditions):
    return {"activity": yt.ACTIVITY, "package": yt.PACKAGE, "conditions": list(conditions)}


def selector(resource=None, *, description=None, xpath=None):
    if xpath:
        return {"by": "xpath", "value": xpath}
    if resource:
        return {"by": "id", "value": yt.PREFIX + resource}
    return {"by": "accessibility_id", "value": description}


RESULT_PREFIX = yt.TITLE + " - 10 minutes, 35 seconds - Go to channel Blender - Blender - "
RESULT_REGEX = RESULT_PREFIX.replace(".", r"\.") + r".* - play video"
TARGET_SELECTOR = selector(xpath="//*[@package='" + yt.PACKAGE + "' and @clickable='true' and starts-with(@content-desc, '"
                            + RESULT_PREFIX + "')]")


def speed_rule_name(speed):
    if type(speed) is not float or speed not in {1.0, 1.25, 1.5, 2.0}:
        raise ValueError("unsupported_youtube_speed_control")
    return "speed_normal" if speed == 1.0 else "speed_" + str(round(speed * 100))


def speed_choice(speed):
    speed_rule_name(speed)
    return "1.0, Normal, " if speed == 1.0 else str(speed) + ", "


def rules(*, target_speed=1.5):
    target = condition("exact_target_video_and_channel", prefixes={"content-desc": RESULT_PREFIX}, clickable="true")
    watch = [condition("full_watch_player", "watch_player", **{"content-desc": "Video player"}),
             condition("full_watch_panel", "watch_panel"),
             condition("not_search_results", "search_query", count=0),
             condition("target_channel", prefixes={"content-desc": "Blender "}, clickable="true")]
    paused = condition("paused", "player_control_play_pause_replay_button", **{"content-desc": "Play video"})
    playing = condition("playing", "player_control_play_pause_replay_button", **{"content-desc": "Pause video"})
    no_player = condition("no_full_watch_player", "watch_player", count=0)
    result = {
        "home": rule(condition("home_selected", **{"content-desc": "Home", "selected": "true"}),
                     condition("search_button", **{"content-desc": "Search"}),
                     condition("no_search_editor", "search_edit_text", count=0),
                     condition("not_results", "search_query", count=0), no_player),
        "editor": rule(condition("search_editor", "search_edit_text")),
        "results": rule(condition("submitted_query", "search_query", text=yt.QUERY), target, no_player),
        "watch": rule(*watch),
        "controls_hidden": rule(*watch, condition("controls_not_visible", "player_control_play_pause_replay_button", count=0)),
        "playing": rule(*watch, playing, condition("content_duration", "time_bar_total_time", text=" / 10:35")),
        "paused": rule(*watch, paused, condition("content_duration", "time_bar_total_time", text=" / 10:35")),
        "paused_autoplay_off": rule(*watch, paused,
                                   condition("content_duration", "time_bar_total_time", text=" / 10:35"),
                                   condition("autoplay_disabled", "autonav_toggle_button", **{"content-desc": "Autoplay is off"})),
        "paused_autoplay_on": rule(*watch, paused,
                                  condition("autoplay_enabled", "autonav_toggle_button", **{"content-desc": "Autoplay is on"})),
        "settings": rule(condition("settings_panel", "design_bottom_sheet"),
                         condition("semantic_playback_setting", prefixes={"content-desc": "Playback speed "}, clickable="true"),
                         condition("no_speed_slider", "slider_seek_bar", count=0)),
    }
    for label, speed, value in (("normal", "1.00x", "15.0"), ("150", "1.50x", "25.0")):
        result["speed_" + label] = rule(condition("speed_panel", "design_bottom_sheet"),
            condition("selected_speed", "slider_seek_bar", text=value, **{"content-desc": speed}),
            condition("normal_choice", **{"content-desc": "1.0, Normal, ", "clickable": "true"}),
            condition("target_choice", **{"content-desc": "1.5, ", "clickable": "true"}))
    if target_speed != 1.5:
        # Shortcut labels were observed in the prior menu. Each new selected
        # value still requires its own real-device calibration and acceptance.
        result[speed_rule_name(target_speed)] = rule(condition("speed_panel", "design_bottom_sheet"),
            condition("selected_speed", "slider_seek_bar", **{"content-desc": f"{target_speed:.2f}x"}),
            condition("normal_choice", **{"content-desc": speed_choice(1.0), "clickable": "true"}),
            condition("target_choice", **{"content-desc": speed_choice(target_speed), "clickable": "true"}))
    return result
