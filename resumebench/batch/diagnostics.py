"""Small, sanitized diagnostics; never a substitute for validation evidence."""
from __future__ import annotations

import json
from pathlib import Path
import re
import stat

ERROR_LIMIT = 2000
VERDICT_REASON_LIMIT = 500
VERDICT_NODE_LIMIT = 12
VERDICT_DEPTH_LIMIT = 2
RECEIPT_BYTE_LIMIT = 1024 * 1024

_SECRET_NAME = (r"(?:[a-z0-9]+[_-])*(?:api[_-]?key|access[_-]?token|refresh[_-]?token|"
                r"id[_-]?token|token|secret|secret[_-]?key|access[_-]?key(?:[_-]?id)?|password|passwd|authorization|cookie|"
                r"client[_-]?secret|credential|signature)")
_ASSIGNMENT = re.compile(
    rf"(?i)(?P<key>\b{_SECRET_NAME}\b[\"']?\s*[:=]\s*)"
    r"(?:\[REDACTED\]|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|[^\s,;&\}\]\"']+)")
_AUTH = re.compile(r"(?i)\b(Bearer|Basic)\s+[a-z0-9._~+/=-]+")
_CREDENTIAL_URL = re.compile(r"(?i)(https?://)[^\s/@]+(?::[^\s/@]*)?@")
_KEY_TOKEN = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{20,}|"
                        r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b")
_TYPE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\Z")
_COOKIE_HEADER = re.compile(r"(?im)^([ \t]*(?:set-cookie|cookie)[ \t]*:[ \t]*)(?![ \t]*\[REDACTED\])[^\r\n]+")
_RAW_XML = re.compile(r"(?is)<(?:\?xml\b|hierarchy\b|node\b).*")
_DATA_IMAGE = re.compile(r"(?i)data:image/[^\s,;]+(?:;base64)?,[^\s\"']+")
_CHILD_FIELDS = ("checks", "results", "conditions", "children", "details", "alternatives",
                 "initial_check", "entry_check", "task_check", "resume_check")


def sanitize_text(value, limit=ERROR_LIMIT):
    """Redact common credential formats before truncating a plain diagnostic."""
    if not isinstance(value, (str, int, float, bool)):
        return ""
    text = str(value)
    text = _COOKIE_HEADER.sub(r"\1[REDACTED]", text)
    text = _AUTH.sub(lambda match: match[1] + " [REDACTED]", text)
    text = _CREDENTIAL_URL.sub(r"\1[REDACTED]@", text)
    text = _ASSIGNMENT.sub(lambda match: match["key"] + "[REDACTED]", text)
    text = _KEY_TOKEN.sub("[REDACTED]", text)
    text = _RAW_XML.sub("[UI payload omitted]", text)
    text = _DATA_IMAGE.sub("[image payload omitted]", text)
    text = " ".join(text.split())
    return text[:max(0, limit)]


def compact_error(value, *, phase=None):
    """Keep only bounded error identity/message/phase/code, including exceptions."""
    if value is None:
        return None
    if isinstance(value, BaseException):
        value = {"type": type(value).__name__, "message": str(value)}
    elif isinstance(value, str):
        value = {"message": value}
    if not isinstance(value, dict):
        return None
    result = {}
    category = value.get("type")
    if isinstance(category, str):
        result["type"] = (category if len(category) <= 120 and _TYPE.fullmatch(category)
                          else "UnspecifiedError")
    for field, limit in (("message", ERROR_LIMIT), ("phase", 120), ("code", 120)):
        item = value.get(field)
        if isinstance(item, (str, int, float, bool)):
            result[field] = sanitize_text(item, limit) if isinstance(item, str) else item
    if phase is not None and "phase" not in result:
        result["phase"] = sanitize_text(phase, 120)
    return result or None


def compact_verdict(value):
    """Bound the whole check tree and discard UI, provider and path payloads."""
    remaining = VERDICT_NODE_LIMIT

    def priority(node):
        status = node.get("status") if isinstance(node, dict) else None
        return 0 if status == "error" else 1 if status == "false" else 2

    def visit(node, depth):
        nonlocal remaining
        if not isinstance(node, dict) or remaining <= 0:
            return None
        remaining -= 1
        result = {}
        for key in ("check", "name", "status", "reason"):
            if isinstance(node.get(key), (str, bool)):
                result[key] = sanitize_text(node[key], VERDICT_REASON_LIMIT if key == "reason" else 120)
        if depth < VERDICT_DEPTH_LIMIT:
            for key in _CHILD_FIELDS:
                child = node.get(key)
                if isinstance(child, dict):
                    if key in {"checks", "results"} and "status" not in child:
                        small = []
                        for name, part in sorted(child.items(), key=lambda pair: priority(pair[1])):
                            if remaining <= 0:
                                break
                            if isinstance(part, dict):
                                compact = visit({**part, "check": name}, depth + 1)
                                if compact:
                                    small.append(compact)
                    else:
                        small = visit(child, depth + 1)
                    if small:
                        result[key] = small
                elif isinstance(child, list):
                    small = []
                    for item in sorted(child, key=priority)[:VERDICT_NODE_LIMIT]:
                        part = visit(item, depth + 1)
                        if part:
                            small.append(part)
                        if remaining <= 0:
                            break
                    if small:
                        result[key] = small
                if remaining <= 0:
                    break
        return result or None

    return visit(value, 0)


def _child_receipts(report, root):
    """Read only explicit small JSON files inside the caller's fixed stage root."""
    root = Path(root).absolute()
    if root.is_symlink():
        return
    candidates = [report.get("helper_result")]
    children = report.get("children")
    if isinstance(children, list):
        candidates.extend(child.get("result") for child in children[-4:] if isinstance(child, dict))
    for value in candidates:
        if not isinstance(value, str) or not value:
            continue
        candidate = Path(value)
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            if not candidate.is_relative_to(root) or ".." in candidate.relative_to(root).parts:
                continue
            if any(part.is_symlink() for part in (candidate, *candidate.parents)
                   if part == root or part.is_relative_to(root)):
                continue
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root.resolve()) or resolved.suffix != ".json":
                continue
            info = resolved.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > RECEIPT_BYTE_LIMIT:
                continue
            with resolved.open("rb") as stream:
                raw = stream.read(RECEIPT_BYTE_LIMIT + 1)
            if len(raw) > RECEIPT_BYTE_LIMIT:
                continue
            value = json.loads(raw)
        except (OSError, ValueError, RecursionError):
            continue
        if isinstance(value, dict):
            yield value


def failure_message(prefix, report, *, child_root=None):
    """Attach failure diagnostics without accepting any report as score evidence."""
    pieces = [sanitize_text(prefix, 500)]
    if not isinstance(report, dict):
        return pieces[0]
    reports = [report]
    errors, verdicts = [], []
    if child_root is not None:
        reports.extend(_child_receipts(report, child_root))
    for item in reports:
        error = compact_error(item.get("error"))
        if error:
            detail = ": ".join(str(error[key]) for key in ("type", "message") if error.get(key))
            if detail and detail not in errors:
                errors.append(detail)
        for key in ("audit", "verification", "persisted_check", "task_check", "resume_check"):
            verdict = compact_verdict(item.get(key))
            if verdict:
                detail = json.dumps(verdict, ensure_ascii=False, separators=(",", ":"))
                if detail not in verdicts:
                    verdicts.append(detail)
    # Prefer the deepest child cause if a wrapper already consumed the budget.
    return sanitize_text("; ".join([*pieces, *reversed(errors), *verdicts]))
