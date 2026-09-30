"""Durable environment boundaries outside GUI Agent execution.

The batch/controller owns the exclusive device lock and stops its control
processes before calling restore.  This manager never executes an Agent or
changes scores: it seals host evidence, records dirty intent, delegates whole
emulator restoration, and only then issues a new environment generation.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

from resumebench.environments.journal import DurableJournal, JournalError, atomic_write_json, read_json

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_VERSION = 1
JOURNAL_SCOPE = "environment_host_journal"
RESET_SCOPE = "environment_reset"
BINDING_SCOPE = "environment_fixture_binding"
SEAL_SCOPE = "environment_result_seal"
COMPACT_SEAL_SCOPE = "environment_compact_result_seal"
MAX_COMPACT_RESULT_BYTES = 64 * 1024
BASELINE_PHASES = {"BASELINE_READY", "BASELINE_VERIFIED"}
VERIFICATION_LEVELS = {"light", "full"}
PHASES = {"UNINITIALIZED", "RESTORING", "RESTORE_FAILED", *BASELINE_PHASES, "PREPARING", "READY", "RUNNING", "RESULT_SAVED"}


class EnvironmentError(RuntimeError):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def _fingerprint(value):
    try:
        payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (ValueError, TypeError) as exc:
        raise EnvironmentError("Environment metadata must be strict JSON") from exc
    return hashlib.sha256(payload).hexdigest()


def _file_evidence(path, *, sync=False):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise EnvironmentError(f"Evidence must be an existing regular non-symlink file: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
        if sync:
            os.fsync(stream.fileno())
        after = os.fstat(stream.fileno())
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise EnvironmentError(f"Evidence changed while being sealed: {path}")
    return {"path": str(path.resolve()), "sha256": digest.hexdigest(), "bytes": after.st_size}


def _collect_evidence(paths, *, exclude=()):
    exclusions = {Path(path).resolve() for path in exclude}
    files = set()
    for value in paths:
        path = Path(value)
        if path.is_symlink() or not path.exists():
            raise EnvironmentError(f"Evidence path is missing or is a symbolic link: {path}")
        candidates = path.rglob("*") if path.is_dir() else [path]
        for candidate in candidates:
            if candidate.is_symlink():
                raise EnvironmentError(f"Symbolic link in sealed evidence: {candidate}")
            if candidate.is_file() and candidate.resolve() not in exclusions:
                files.add(candidate.resolve())
            if len(files) > 100_000:
                raise EnvironmentError("Too many evidence files to seal safely")
    evidence = [_file_evidence(path, sync=True) for path in sorted(files)]
    for directory in sorted({path.parent for path in files}):
        fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    return evidence


class EnvironmentManager:
    """Track one canonical host journal per device.

    Production batch and maintenance commands always use the default device
    journal. ``journal_path`` remains an injection point for isolated tests or
    embedding callers that enforce the same unique per-device journal across
    every controller; changing it must never bypass an unfinished trial. The
    journal belongs outside the replaceable AVD directory, even for injection.
    """

    def __init__(self, manifest, *, backend, journal_path=None):
        if not isinstance(manifest, dict):
            raise EnvironmentError("An offline-validated baseline manifest is required")
        for key in ("baseline_id", "device_serial"):
            if not isinstance(manifest.get(key), str) or not manifest[key].strip():
                raise EnvironmentError(f"Baseline manifest is missing {key}")
        self.manifest = deepcopy(manifest)
        self.backend = backend
        self.baseline_id = manifest["baseline_id"]
        self.device_serial = manifest["device_serial"]
        self.baseline_sha256 = _fingerprint(manifest)
        default = ROOT / ".runtime/environment-state" / (hashlib.sha256(self.device_serial.encode()).hexdigest() + ".json")
        candidate = Path(journal_path) if journal_path is not None else default
        avd_dir = manifest.get("avd_dir")
        if avd_dir is not None:
            if not isinstance(avd_dir, str) or not Path(avd_dir).is_absolute():
                raise EnvironmentError("Baseline AVD directory must be an absolute host path")
            if candidate.resolve().is_relative_to(Path(avd_dir).resolve()):
                raise EnvironmentError("Environment journal must be outside the replaceable AVD directory")
        # Keep the original path: DurableJournal must still reject a symlink
        # at the file itself, rather than silently opening its resolved target.
        self.journal = DurableJournal(candidate)
        self.journal_path = self.journal.path
        self._controller_id = uuid.uuid4().hex
        self._verified_generation = None
        self._state = self._read_state()

    @property
    def generation(self):
        return self._read_state().get("generation")

    @property
    def state(self):
        return deepcopy(self._read_state())

    def _blank(self):
        return {"schema_version": SCHEMA_VERSION, "scope": JOURNAL_SCOPE, "device_serial": self.device_serial,
                "baseline_id": self.baseline_id, "baseline_sha256": self.baseline_sha256,
                "generation": None, "phase": "UNINITIALIZED", "needs_recovery": True, "trial": None,
                "controller_id": None, "updated_at": _now()}

    def _read_state(self):
        state = self.journal.read()
        if state is None:
            return self._blank()
        if (type(state.get("schema_version")) is not int or state["schema_version"] != SCHEMA_VERSION
                or state.get("scope") != JOURNAL_SCOPE or state.get("device_serial") != self.device_serial
                or state.get("phase") not in PHASES or type(state.get("needs_recovery")) is not bool
                or not isinstance(state.get("baseline_id"), str) or not isinstance(state.get("baseline_sha256"), str)
                or (state.get("generation") is not None and not isinstance(state["generation"], str))
                or (state.get("trial") is not None and not isinstance(state["trial"], dict))):
            raise EnvironmentError("Host journal is malformed or belongs to a different device")
        level = state.get("verification_level", "full")  # Journals written before levels used full verification.
        if (not isinstance(level, str) or level not in VERIFICATION_LEVELS
                or (state["phase"] == "BASELINE_READY" and level != "light")
                or (state["phase"] == "BASELINE_VERIFIED" and level != "full")):
            raise EnvironmentError("Host journal has an invalid baseline verification level")
        if not state["needs_recovery"] and (state["phase"] not in BASELINE_PHASES or not state.get("generation") or state.get("trial") is not None):
            raise EnvironmentError("Host journal claims clean without a restored empty trial boundary")
        if state["baseline_id"] == self.baseline_id and state["baseline_sha256"] != self.baseline_sha256:
            raise EnvironmentError("Immutable baseline ID was reused with different configuration")
        if state["needs_recovery"] and (state["baseline_id"] != self.baseline_id or state["baseline_sha256"] != self.baseline_sha256):
            raise EnvironmentError("Another baseline owns this dirty device; recover that baseline first")
        trial = state.get("trial")
        if trial is not None:
            if (not isinstance(trial.get("trial_id"), str) or not trial["trial_id"]
                    or ("compact_result" not in trial and (
                        not isinstance(trial.get("directory"), str) or not Path(trial["directory"]).is_absolute()))
                    or ("compact_result" in trial and trial.get("result_saved") is not True)
                    or type(trial.get("result_saved")) is not bool
                    or trial.get("generation") != state.get("generation")
                    or trial.get("baseline_id") != state["baseline_id"]):
                raise EnvironmentError("Host journal has an invalid active-trial binding")
        return state

    def _commit(self, state):
        value = deepcopy(state)
        value["updated_at"] = _now()
        self.journal.write(value)
        self._state = value
        return deepcopy(value)

    def _binding(self, state):
        return {"baseline_id": self.baseline_id, "device_serial": self.device_serial,
                "generation": state["generation"], "trial_id": state["trial"]["trial_id"]}

    def _active_trial(self, phases):
        state = self._read_state()
        if (state.get("phase") not in phases or state.get("trial") is None
                or state.get("controller_id") != self._controller_id
                or self._verified_generation != state.get("generation")):
            raise EnvironmentError("Operation requires this controller's current prepared trial/generation")
        return state

    def begin_trial(self, trial_id, *, directory):
        if not isinstance(trial_id, str) or not trial_id.strip():
            raise EnvironmentError("An explicit trial ID is required")
        state = self._read_state()
        if (state["phase"] not in BASELINE_PHASES or state["needs_recovery"] or state.get("trial") is not None
                or state.get("controller_id") != self._controller_id
                or self._verified_generation != state.get("generation")):
            raise EnvironmentError("Restore and verify the baseline in this process before starting a trial")
        directory = Path(directory).resolve()
        state.update(phase="PREPARING", needs_recovery=True,
                     trial={"trial_id": trial_id, "directory": str(directory), "baseline_id": self.baseline_id,
                            "generation": state["generation"], "result_saved": False, "began_at": _now()})
        self._commit(state)  # Intent is durable before any caller preparation mutation.
        return self._binding(state)

    def mark_prepared(self, manifest_path):
        state = self._active_trial({"PREPARING"})
        if manifest_path is None:
            raise EnvironmentError("Preparation must retain its original fixture ownership manifest")
        evidence = _file_evidence(manifest_path, sync=True)
        binding_path = Path(state["trial"]["directory"]) / "environment/fixture-binding.json"
        if binding_path.exists():
            raise EnvironmentError("This trial already has an immutable fixture binding")
        binding = {"schema_version": 1, "scope": BINDING_SCOPE, **self._binding(state),
                   "manifest_path": evidence["path"], "manifest_sha256": evidence["sha256"],
                   "binding_path": str(binding_path), "prepared_at": _now()}
        atomic_write_json(binding_path, binding)
        state["trial"]["fixture_binding"] = binding
        state["phase"] = "READY"
        self._commit(state)
        return deepcopy(binding)

    def assert_manifest(self, binding):
        state = self._active_trial({"READY", "RUNNING"})
        if not isinstance(binding, dict) or binding != state["trial"].get("fixture_binding"):
            raise EnvironmentError("Fixture binding does not belong to this trial/generation")
        if any(binding.get(key) != value for key, value in self._binding(state).items()):
            raise EnvironmentError("Fixture binding belongs to a previous environment generation")
        on_disk = read_json(binding.get("binding_path", ""))
        if on_disk != binding or _file_evidence(binding["manifest_path"])["sha256"] != binding.get("manifest_sha256"):
            raise EnvironmentError("Fixture ownership or its immutable generation binding changed")
        return deepcopy(binding)

    def mark_running(self):
        state = self._active_trial({"READY"})
        self.assert_manifest(state["trial"]["fixture_binding"])
        state["phase"] = "RUNNING"
        self._commit(state)
        return self._binding(state)

    def _verify_seal(self, state):
        trial = state.get("trial")
        if trial is None or trial.get("result_saved") is not True:
            raise EnvironmentError("Active trial evidence has not been durably sealed")
        if "compact_result" in trial:
            seal = trial["compact_result"]
            if (not isinstance(seal, dict) or type(seal.get("schema_version")) is not int
                    or seal["schema_version"] != 1 or seal.get("scope") != COMPACT_SEAL_SCOPE
                    or seal.get("binding") != self._binding(state) or not isinstance(seal.get("result"), dict)
                    or not isinstance(seal.get("source_seal_sha256"), str)
                    or len(seal["source_seal_sha256"]) != 64
                    or any(char not in "0123456789abcdef" for char in seal["source_seal_sha256"])
                    or not isinstance(seal.get("sealed_at"), str)):
                raise EnvironmentError("Compact result seal belongs to another trial/generation or is malformed")
            self._check_compact_size(seal)
            if _fingerprint(seal) != trial.get("compact_result_sha256"):
                raise EnvironmentError("Compact result seal changed; preserve the device for audit")
            self._assert_compact_identity(seal["result"], self._binding(state))
            return deepcopy(seal)
        seal_path = trial.get("result_seal")
        evidence = _file_evidence(seal_path)
        if evidence["sha256"] != trial.get("result_seal_sha256"):
            raise EnvironmentError("Sealed trial result changed; preserve the device for audit")
        seal = read_json(seal_path)
        if seal.get("scope") != SEAL_SCOPE or seal.get("binding") != self._binding(state):
            raise EnvironmentError("Result seal belongs to another trial/generation")
        for expected in seal.get("evidence", []):
            if _file_evidence(expected["path"]) != expected:
                raise EnvironmentError("Sealed evidence changed; do not overwrite the remaining device state")
        return seal

    @staticmethod
    def _check_compact_size(value):
        # Never truncate scores or errors to fit the bounded device journal.
        _fingerprint(value)
        if len(json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")) > MAX_COMPACT_RESULT_BYTES:
            raise EnvironmentError("Compact result exceeds the 64 KiB journal record limit")

    @staticmethod
    def _compact_receipt(trial):
        return {"schema_version": 1, "scope": COMPACT_SEAL_SCOPE,
                "binding": deepcopy(trial["compact_result"]["binding"]),
                "sha256": trial["compact_result_sha256"], "storage": JOURNAL_SCOPE}

    @staticmethod
    def _assert_compact_identity(result, binding):
        if "id" in result and result["id"] != binding["trial_id"]:
            raise EnvironmentError("Compact result belongs to another trial")
        environment = result.get("environment", {})
        if isinstance(environment, dict) and any(
                key in environment and environment[key] != binding[key]
                for key in ("baseline_id", "device_serial", "generation")):
            raise EnvironmentError("Compact result belongs to another environment generation")

    @staticmethod
    def _assert_compact_result(original, result, binding):
        EnvironmentManager._assert_compact_identity(result, binding)
        # Embedding callers may seal an already minimal score/error object.
        if _fingerprint(original) == _fingerprint(result):
            return
        from resumebench.batch.retention import compact_trial
        expected = compact_trial(original)
        # Terminal reporting happens after the original seal. Only these
        # controller facts may be added; identity, scores, diagnostics, errors,
        # stage outcomes, and the environment generation remain immutable.
        if (expected.get("status") == "RUNNING" and result.get("status") == "COMPLETE"
                and isinstance(original.get("run"), dict) and not original.get("error")):
            expected["status"] = "COMPLETE"
        for key in ("started_at", "finished_at"):
            if key not in expected and isinstance(result.get(key), str) and result[key]:
                expected[key] = result[key]
        if ("error_disposition" not in expected and expected.get("status") == "FAILED"
                and result.get("error_disposition") in {"skip_trial", "stop_batch"}):
            expected["error_disposition"] = result["error_disposition"]
        timings = result.get("timings")
        if isinstance(timings, dict) and "total_seconds" not in expected.get("timings", {}):
            total = timings.get("total_seconds")
            if type(total) in {int, float} and total >= 0:
                expected.setdefault("timings", {})["total_seconds"] = total
        expected_environment = expected.get("environment")
        environment = result.get("environment")
        if isinstance(expected_environment, dict) and isinstance(environment, dict):
            for key in ("result_saved", "restore_deferred"):
                if environment.get(key) is True:
                    expected_environment[key] = True
        if _fingerprint(expected) != _fingerprint(result):
            raise EnvironmentError("Compact result does not preserve the immutable sealed trial result")

    def compact_result(self, result):
        """Replace a verified full seal with one bounded journal record.

        Callers hold the device lock, durably publish the compact summary first,
        and may remove raw trial evidence only after this method returns. This
        method does not delete evidence, restore the device, or change a score.
        Repeating the call with the same record is safe across process restarts.
        """
        if not isinstance(result, dict):
            raise EnvironmentError("A compact result/error object is required")
        self._check_compact_size(result)
        state = self._read_state()
        trial = state.get("trial")
        if state.get("phase") != "RESULT_SAVED" or trial is None or trial.get("result_saved") is not True:
            raise EnvironmentError("Only a durably sealed terminal trial can be compacted")
        sealed = self._verify_seal(state)
        if "compact_result" in trial:
            if _fingerprint(sealed["result"]) != _fingerprint(result):
                raise EnvironmentError("An immutable compact trial result cannot be replaced")
            # Re-sync an already matching record too: a prior atomic replacement
            # might have succeeded immediately before directory fsync failed.
            self._commit(state)
            return self._compact_receipt(trial)
        self._assert_compact_result(sealed["result"], result, self._binding(state))
        compact = {"schema_version": 1, "scope": COMPACT_SEAL_SCOPE,
                   "binding": self._binding(state), "result": deepcopy(result),
                   "source_seal_sha256": trial["result_seal_sha256"], "sealed_at": sealed["sealed_at"]}
        self._check_compact_size(compact)
        trial["compact_result"] = compact
        trial["compact_result_sha256"] = _fingerprint(compact)
        for key in ("directory", "fixture_binding", "result_seal", "result_seal_sha256"):
            trial.pop(key, None)
        # One atomic, fsynced replacement changes the authoritative verification
        # source. Until it succeeds the caller retains all original evidence.
        self._commit(state)
        return self._compact_receipt(trial)

    def seal_result(self, result, *, evidence_paths=()):
        if not isinstance(result, dict):
            raise EnvironmentError("A result/error object is required; missing evidence is not a model score")
        state = self._read_state()
        if state.get("trial") is None:
            raise EnvironmentError("No active trial can be sealed")
        if state["trial"]["result_saved"]:
            sealed = self._verify_seal(state)
            if sealed.get("result") != result:
                raise EnvironmentError("An immutable trial result cannot be replaced after sealing")
            return deepcopy(sealed)
        # Recovery in a new controller is allowed to seal the previous trial,
        # but never to execute it or reuse its Agent history.
        directory = Path(state["trial"]["directory"])
        seal_path = directory / "environment/result-seal.json"
        if seal_path.exists():
            # Atomic seal creation can finish just before the process dies and
            # before its journal commit. Re-bind only that exact trial seal;
            # never replace its score with a newly inferred interrupted result.
            sealed = read_json(seal_path)
            if (sealed.get("scope") != SEAL_SCOPE or sealed.get("binding") != self._binding(state)
                    or sealed.get("result") != result or not isinstance(sealed.get("evidence"), list)):
                raise EnvironmentError("Existing uncommitted seal does not match this trial/result")
            for expected in sealed["evidence"]:
                if not isinstance(expected, dict) or _file_evidence(expected.get("path", ""), sync=True) != expected:
                    raise EnvironmentError("Existing uncommitted seal has changed evidence")
            state["trial"].update(result_saved=True, result_seal=str(seal_path),
                                  result_seal_sha256=_file_evidence(seal_path, sync=True)["sha256"])
            state["phase"] = "RESULT_SAVED"
            self._commit(state)
            return deepcopy(sealed)
        paths = list(evidence_paths)
        if not paths and directory.exists():
            paths = [directory]
        evidence = _collect_evidence(paths, exclude=(seal_path, self.journal_path))
        seal = {"schema_version": 1, "scope": SEAL_SCOPE, "binding": self._binding(state),
                "result": deepcopy(result), "evidence": evidence, "sealed_at": _now(), "path": str(seal_path)}
        atomic_write_json(seal_path, seal)
        state["trial"].update(result_saved=True, result_seal=str(seal_path), result_seal_sha256=_file_evidence(seal_path)["sha256"])
        state["phase"] = "RESULT_SAVED"
        self._commit(state)
        return deepcopy(seal)

    def _seal_interrupted(self, output, state):
        existing = Path(state["trial"]["directory"]) / "environment/result-seal.json"
        if existing.exists():
            sealed = read_json(existing)
            if not isinstance(sealed.get("result"), dict):
                raise EnvironmentError("Uncommitted result seal has no structured original result")
            return self.seal_result(sealed["result"])
        capture = None
        try:
            capture = self.backend.capture_evidence(output / "interrupted-capture")
        except (OSError, JournalError):
            # A failed host write is not proof that evidence has been saved.
            raise
        except Exception as exc:
            capture = {"passed": False, "status": "error", "error": {"type": type(exc).__name__, "message": str(exc)}}
        if not isinstance(capture, dict):
            raise EnvironmentError("Recovery capture did not return structured evidence")
        capture_receipt = output / "interrupted-capture-receipt.json"
        atomic_write_json(capture_receipt, capture)
        paths = [capture_receipt]
        if (output / "interrupted-capture").exists():
            paths.append(output / "interrupted-capture")
        previous_directory = Path(state["trial"]["directory"])
        if previous_directory.exists():
            paths.append(previous_directory)
        return self.seal_result({"scope": "interrupted_trial_evidence", "status": "interrupted",
                                 "task_success": None, "recovery_success": None,
                                 "previous_phase": state["phase"], "capture": capture,
                                 "reason": "Previous trial was not sealed; no task score was inferred"},
                                evidence_paths=paths)

    def restore(self, output_dir, *, reason, verification_level="full"):
        if not isinstance(reason, str) or not reason.strip():
            raise EnvironmentError("An explicit restoration reason is required")
        if not isinstance(verification_level, str) or verification_level not in VERIFICATION_LEVELS:
            raise EnvironmentError("Restoration verification_level must be light or full")
        state = self._read_state()
        output = Path(output_dir).resolve()
        output.mkdir(parents=True, exist_ok=True)
        if any(output.iterdir()):
            raise EnvironmentError("Each restore attempt requires a new empty output directory")
        old_generation = state.get("generation")
        prior_trial = deepcopy(state.get("trial"))
        started = time.monotonic()
        report = {"schema_version": 1, "scope": RESET_SCOPE, "baseline_id": self.baseline_id,
                  "device_serial": self.device_serial, "reason": reason, "verification_level": verification_level,
                  "generation_before": old_generation,
                  "generation": old_generation, "passed": False, "status": "error", "needs_recovery": True,
                  "started_at": _now(), "directory": str(output), "result_path": str(output / "result.json")}
        # Changing baselines is only legal when the old journal is clean.
        if state["baseline_id"] != self.baseline_id:
            state = self._blank()
        state.update(needs_recovery=True, restore_intent={"reason": reason, "output": str(output),
                    "verification_level": verification_level,
                    "at": _now(), "previous_phase": state["phase"]})
        self._commit(state)
        self._verified_generation = None
        try:
            if state.get("trial") is not None:
                if not state["trial"]["result_saved"]:
                    report["interrupted_seal"] = self._seal_interrupted(output, state)["path"]
                    state = self._read_state()
                self._verify_seal(state)
            state.update(phase="RESTORING", needs_recovery=True, controller_id=self._controller_id)
            self._commit(state)
            # The default call also supports older injected full-only backends.
            # A light request must be explicitly implemented, never silently downgraded.
            result = (self.backend.restore(output / "backend") if verification_level == "full" else
                      self.backend.restore(output / "backend", verification_level=verification_level))
            report["backend"] = result
            if (not isinstance(result, dict) or result.get("passed") is not True or result.get("status") != "ok"
                    or result.get("scope") != "whole_emulator_baseline"
                    or result.get("baseline_id") != self.baseline_id or result.get("device_serial") != self.device_serial
                    or result.get("verification_level", "full") != verification_level):
                raise EnvironmentError("Whole-emulator backend did not independently verify this baseline/device")
            if verification_level == "light":
                verification = result.get("verification")
                if (not isinstance(verification, dict) or verification.get("passed") is not True
                        or verification.get("scope") != "emulator_runtime_ready"):
                    raise EnvironmentError("Light restoration lacks fresh runtime readiness evidence")
            generation = uuid.uuid4().hex
            report.update(passed=True, status="ok", needs_recovery=False, generation=generation,
                          finished_at=_now(), seconds=round(time.monotonic() - started, 6))
            atomic_write_json(output / "result.json", report)
            state.update(phase="BASELINE_VERIFIED" if verification_level == "full" else "BASELINE_READY",
                         verification_level=verification_level, needs_recovery=False, generation=generation, trial=None,
                         controller_id=self._controller_id, baseline_id=self.baseline_id, baseline_sha256=self.baseline_sha256,
                         last_restore={"path": str(output / "result.json"), "sha256": _file_evidence(output / "result.json")["sha256"],
                                       "generation": generation, "verification_level": verification_level}, previous_trial=prior_trial)
            state.pop("restore_intent", None)
            self._commit(state)
            self._verified_generation = generation
            return deepcopy(report)
        except (OSError, JournalError):
            # The old dirty journal remains authoritative. Do not report clean
            # when the receipt or the final host commit could not be saved.
            self._verified_generation = None
            raise
        except Exception as exc:
            report.update(passed=False, status="error", needs_recovery=True,
                          error={"type": type(exc).__name__, "message": str(exc)},
                          finished_at=_now(), seconds=round(time.monotonic() - started, 6))
            atomic_write_json(output / "result.json", report)
            state = self._read_state()
            state.update(phase="RESTORE_FAILED", needs_recovery=True,
                         last_restore={"path": str(output / "result.json"), "sha256": _file_evidence(output / "result.json")["sha256"]})
            self._commit(state)
            return deepcopy(report)
