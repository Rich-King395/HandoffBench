"""Read-only YouTube session evidence, scoped on Android before crossing ADB.

Only package, playback state, title, channel and diagnostic speed are retained.
No account, URL, queue, launch intent or another application's metadata leaves
the device. For 20.10.41 only, real-device 1.00x/1.50x slider selections and
paused sessions were cross-checked. Its session speed is the current setting;
that assertion is never generalized to VLC or another YouTube version.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

SOURCE, PACKAGE, VERSION = "android_youtube", "com.google.android.youtube", "20.10.41"
TASK_IDS = frozenset({2056, 2057})  # Legacy seeds; child authorization comes from the sidecar.
TITLE = "Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film"
CHANNEL, QUERY = "Blender", "Big Buck Bunny Blender"
PREFIX = PACKAGE + ":id/"
ACTIVITY = PACKAGE + "/com.google.android.youtube.app.honeycomb.Shell$HomeActivity"
SCOPE = "youtube_package_playback_projection"
CONSISTENCY = "two_matching_youtube_session_projections"
MAX_OUTPUT = 32768


class YoutubeEvidenceError(ValueError):
    pass


class YoutubeReadError(RuntimeError):
    pass


def playback_contract(task_id):
    from scripts.youtube.instance_config import task_contract
    try:
        source, parameters = task_contract(task_id)
    except ValueError as exc:
        raise YoutubeEvidenceError("invalid_youtube_playback_instance") from exc
    if source not in {2056, 2057}:
        raise YoutubeEvidenceError("unsupported_youtube_playback_task")
    return source, parameters


def validate_youtube_rule(rule):
    required = {"source", "package", "task_id", "kind"}
    if (not isinstance(rule, dict) or not required <= set(rule)
            or set(rule) - required - {"ui_check"} or rule.get("source") != SOURCE
            or rule.get("package") != PACKAGE or type(rule.get("task_id")) is not int
            or type(rule.get("kind")) is not str
            or rule["kind"] not in {"initial", "goal", "checkpoint"}
            or (rule["kind"] == "checkpoint" and rule["task_id"] == 2056)
            or ("ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()))):
        raise YoutubeEvidenceError("invalid_youtube_rule")
    playback_contract(rule["task_id"])


def _validate_session(session):
    if session is None:
        return None
    if (not isinstance(session, dict)
            or set(session) != {"package", "active", "state", "title", "channel", "reported_speed"}
            or session["package"] != PACKAGE or session["active"] is not True
            or type(session["state"]) is not int or not 0 <= session["state"] <= 11
            or any(not isinstance(session[k], str) or not session[k] or len(session[k]) > 1024
                   for k in ("title", "channel"))
            or type(session["reported_speed"]) not in (int, float)
            or not math.isfinite(session["reported_speed"]) or not 0 <= session["reported_speed"] <= 8):
        raise YoutubeEvidenceError("invalid_youtube_media_session")
    return session


def parse_session_projection(output):
    """Parse the bounded package projection produced by the device filter."""
    if not isinstance(output, str) or len(output.encode("utf-8")) > MAX_OUTPUT:
        raise YoutubeReadError("invalid_youtube_session_projection")
    lines = output.splitlines()
    if not lines or lines.pop(0) != "BEGIN_RESUMEBENCH_YOUTUBE" or not lines or lines.pop() != "END_RESUMEBENCH_YOUTUBE":
        raise YoutubeReadError("truncated_youtube_session_projection")
    if not lines or lines.pop(0) != "MEDIA_SESSION_AVAILABLE":
        raise YoutubeReadError("missing_youtube_media_service")
    records, current = [], None
    for line in lines:
        line = line.strip()
        if line.startswith("package="):
            if line != "package=" + PACKAGE or current is not None:
                raise YoutubeReadError("foreign_or_truncated_youtube_session")
            current = {}
        elif line == "END_SESSION":
            if current is None or set(current) != {"active", "state", "metadata"}:
                raise YoutubeReadError("incomplete_youtube_session_fields")
            records.append(current)
            current = None
        elif current is not None:
            key = next((key for key in ("active", "state", "metadata")
                        if line.startswith("metadata: " if key == "metadata" else key + "=")), None)
            if key is None or key in current:
                raise YoutubeReadError("unknown_or_duplicate_youtube_session_field")
            current[key] = line[len("metadata: " if key == "metadata" else key + "="):]
        else:
            raise YoutubeReadError("unexpected_youtube_session_projection")
    if current is not None:
        raise YoutubeReadError("unterminated_youtube_session")
    active = []
    for record in records:
        if record["active"] not in {"true", "false"}:
            raise YoutubeReadError("invalid_youtube_session_active")
        if record["active"] == "false":
            continue
        playback = re.fullmatch(r"PlaybackState \{state=(\d+), position=-?\d+, buffered position=-?\d+, "
                                r"speed=([0-9]+(?:\.[0-9]+)?), updated=\d+, actions=.*\}", record["state"])
        metadata = re.fullmatch(r"size=\d+, description=([^\r\n]+), ([^,\r\n]+), ([^,\r\n]+)", record["metadata"])
        if playback is None or metadata is None or metadata[2] != metadata[3]:
            raise YoutubeReadError("unsupported_youtube_media_metadata")
        session = {"package": PACKAGE, "active": True, "state": int(playback[1]),
                   "reported_speed": float(playback[2]), "title": metadata[1], "channel": metadata[2]}
        active.append(_validate_session(session))
    if len(active) > 1:
        raise YoutubeReadError("ambiguous_active_youtube_session")
    return active[0] if active else None


# Filtering runs on Android. The exact package starts collection; any later
# package/header stops it. Only three field values are emitted. A missing queue
# boundary leaves an incomplete record and therefore fails closed.
SESSION_COMMAND = r"""printf 'BEGIN_RESUMEBENCH_YOUTUBE\n'
dumpsys media_session | while IFS= read -r rb_line; do
case "$rb_line" in
  'MEDIA SESSION SERVICE (dumpsys media_session)') printf 'MEDIA_SESSION_AVAILABLE\n' ;;
  '      package=com.google.android.youtube') rb_collect=1; printf '%s\n' "$rb_line" ;;
  '      package='*) rb_collect=0 ;;
  '      active='*|'      state='*|'      metadata: '*) if [ "$rb_collect" = 1 ]; then printf '%s\n' "$rb_line"; fi ;;
  '      queueTitle='*) if [ "$rb_collect" = 1 ]; then printf 'END_SESSION\n'; fi; rb_collect=0 ;;
  '    '[!\ ]*) rb_collect=0 ;;
esac
done
printf 'END_RESUMEBENCH_YOUTUBE\n'
"""


def read_youtube_snapshot(adb_path, serial, task_id, *, deadline=None):
    """Two equal package-scoped reads, bounded output, no GUI mutation."""
    common = {"source": SOURCE, "package": PACKAGE, "task_id": task_id, "scope": SCOPE,
              "model_calls": 0, "query_started_at": datetime.now(timezone.utc).isoformat()}
    try:
        if type(task_id) is not int:
            raise YoutubeReadError("unsupported_youtube_task")
        playback_contract(task_id)
        if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
            raise YoutubeReadError("invalid_youtube_device_serial")
        deadline = time.monotonic() + 30 if deadline is None else deadline
        if type(deadline) not in (int, float) or not math.isfinite(deadline):
            raise YoutubeReadError("invalid_youtube_read_deadline")
        def command_output(command):
            budget = min(10, deadline - time.monotonic())
            if budget <= 0:
                raise YoutubeReadError("youtube_read_deadline_expired")
            completed = subprocess.run([str(adb_path), "-s", serial, "shell", "sh", "-c", shlex.quote(command)],
                                       capture_output=True, timeout=budget, check=False)
            if completed.returncode or completed.stderr or len(completed.stdout) > MAX_OUTPUT:
                raise YoutubeReadError("youtube_session_command_failed")
            return completed.stdout.decode("utf-8", errors="strict")
        # Drain the package dump: an early `head -n 1` can close its pipe while
        # dumpsys is still writing and intermittently emit Broken pipe stderr.
        # Only the first (installed package) versionName crosses ADB; YouTube's
        # disabled factory package may be listed later in the same dump.
        version = command_output("dumpsys package " + PACKAGE
                                 + r" | sed -n 's/^ *versionName=\([^ ]*\).*$/\1/p' | sed -n '1p'").strip()
        if version != VERSION:
            raise YoutubeReadError("unsupported_youtube_app_version")
        def read():
            return parse_session_projection(command_output("{\n" + SESSION_COMMAND + "} | head -c " + str(MAX_OUTPUT + 1)))
        for attempt in range(1, 4):
            before, after = read(), read()
            if before == after:
                return {**common, "status": "ok", "schema_version": 1, "app_version": version, "consistency": CONSISTENCY,
                        "session": after, "attempts": attempt,
                        "query_finished_at": datetime.now(timezone.utc).isoformat()}
        raise YoutubeReadError("youtube_session_changed_during_read")
    except (YoutubeReadError, YoutubeEvidenceError, OSError, subprocess.SubprocessError, UnicodeError) as exc:
        return {**common, "status": "error", "reason": str(exc) if isinstance(exc, (YoutubeReadError, YoutubeEvidenceError))
                else "youtube_session_read_failed", "error_type": type(exc).__name__}


def validate_youtube_snapshot(snapshot, task_id=None):
    if (not isinstance(snapshot, dict) or snapshot.get("status") != "ok" or snapshot.get("source") != SOURCE
            or snapshot.get("package") != PACKAGE or type(snapshot.get("task_id")) is not int
            or (task_id is not None and snapshot["task_id"] != task_id)
            or type(snapshot.get("schema_version")) is not int or snapshot["schema_version"] != 1
            or snapshot.get("app_version") != VERSION or snapshot.get("scope") != SCOPE
            or snapshot.get("consistency") != CONSISTENCY or type(snapshot.get("model_calls")) is not int
            or snapshot["model_calls"] != 0 or "session" not in snapshot
            or type(snapshot.get("attempts")) is not int or not 1 <= snapshot["attempts"] <= 3):
        raise YoutubeEvidenceError("missing_or_invalid_youtube_evidence")
    _validate_session(snapshot["session"])
    playback_contract(snapshot["task_id"])
    return snapshot


def visible_nodes(xml):
    if not isinstance(xml, str) or not xml or "<!" in xml:
        raise YoutubeEvidenceError("missing_or_malformed_youtube_xml")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise YoutubeEvidenceError("missing_or_malformed_youtube_xml") from exc
    if root.tag != "hierarchy":
        raise YoutubeEvidenceError("unexpected_youtube_xml_root")
    nodes = []
    for node in root.iter():
        if node.get("package") != PACKAGE or node.get("displayed", "true") != "true":
            continue
        bounds = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
        if bounds and int(bounds[1]) < int(bounds[3]) and int(bounds[2]) < int(bounds[4]):
            nodes.append(node)
    return nodes


def playback_view(xml):
    """Require full watch page, not search autoplay or a mini player."""
    nodes = visible_nodes(xml)
    def matching(resource=None, **attributes):
        if resource:
            attributes["resource-id"] = PREFIX + resource
        return [node for node in nodes if all(node.get(k) == v for k, v in attributes.items())]
    watch = len(matching("watch_player", **{"content-desc": "Video player"})) == 1
    panel = len(matching("watch_panel")) == 1
    search = bool(matching("search_query"))
    # video_info_loading_layout is the normal content container in this build,
    # even after loading. Its name is not evidence of a buffering player.
    blocked = any(re.search(r"(?:^|_)(?:ad|ads|buffering|error)(?:_|$)",
                            node.get("resource-id", "").split(":id/")[-1])
                  or node.get("content-desc", "") in {"Skip ad", "Skip ads"}
                  for node in nodes)
    controls = matching("player_control_play_pause_replay_button")
    pause_ui = len(controls) == 1 and controls[0].get("content-desc") == "Play video"
    return {"full_watch": watch and panel and not search and not blocked, "paused_control": pause_ui,
            "blocked": blocked, "nodes": nodes}


def evaluate_youtube(rule, state):
    validate_youtube_rule(rule)
    snapshot = validate_youtube_snapshot(state.get("youtube_snapshot"), rule["task_id"])
    source_task, parameters = playback_contract(rule["task_id"])
    session = snapshot["session"]
    view = playback_view(state.get("xml"))
    identity = session is not None and session["title"] == parameters["video_title"] and session["channel"] == parameters["channel"]
    paused = identity and session["state"] == 2
    if source_task == 2056 and rule["kind"] == "initial":
        passed = not view["full_watch"] and session is None
        reason = "youtube_home_without_active_playback"
    else:
        passed = bool(paused and view["full_watch"])
        reason = "youtube_target_paused_full_watch"
        if source_task == 2057:
            expected = parameters["initial_speed"] if rule["kind"] == "initial" else parameters["target_speed"]
            speed = session["reported_speed"] if identity else None
            slider = [node for node in view["nodes"] if node.get("resource-id") == PREFIX + "slider_seek_bar"]
            if rule["kind"] == "checkpoint":
                passed = bool(paused and len(slider) == 1 and slider[0].get("content-desc") == f"{expected:.2f}x")
            else:
                passed = passed and not slider
            passed = passed and speed == expected
            reason = "youtube_calibrated_paused_speed_" + str(expected)
    return {"status": "true" if passed else "false", "reason": reason,
            "identity_matches": bool(identity), "paused": bool(paused)}
