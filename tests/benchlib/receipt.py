"""Opt-in ordinary direct-sample receipts, deliberately not a performance qualifier.

Only explicitly known files are snapshotted at rest. No dependency discovery, loader
inspection, inherited environment capture, or raw output content is retained.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .measure import Sample


def _rooted(path: str | Path, root: Path) -> Path:
    value = Path(path)
    return value if value.is_absolute() else root / value


def _interpreter(command: str, root: Path) -> Path | None:
    if os.path.dirname(command):
        return _rooted(command, root)
    # Relative PATH entries resolve against the child's cwd, not necessarily ours.
    # Leave ambiguous lookup unobserved rather than inventing interpreter identity.
    if any(not os.path.isabs(part) for part in os.get_exec_path()):
        return None
    found = shutil.which(command)
    return Path(found) if found else None


def _file_identity(path: Path | None) -> dict:
    if path is None:
        return {"state": "unknown"}
    try:
        resolved = path.resolve(strict=True)
        # Only one declared file is read; never traverse payload directories.
        if not resolved.is_file():
            return {"state": "not_regular"}
        with resolved.open("rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode):
                return {"state": "not_regular"}
            sha = hashlib.sha256()
            size = 0
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                sha.update(block)
                size += len(block)
            after = os.fstat(handle.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns) or size != after.st_size:
            return {"state": "unstable"}
        return {"state": "observed_at_rest", "path": str(resolved),
                "size_bytes": size, "sha256": sha.hexdigest()}
    except FileNotFoundError:
        return {"state": "missing"}
    except (OSError, RuntimeError):
        return {"state": "unreadable"}


def _stream(value: bytes | None) -> dict | None:
    if not isinstance(value, bytes):
        return None
    return {"size_bytes": len(value), "sha256": hashlib.sha256(value).hexdigest()}


class DiagnosticCase:
    def __init__(self, run: DiagnosticRun, *, name: str, role: str, backend: str, native: bool,
                 root: Path, source: Path, cli: Path, interpreter: str, warmup: int, runs: int,
                 with_cpython: bool):
        self.run = run
        self.root = root
        self.source = _rooted(source, root)
        self.cli = _rooted(cli, root)
        self.interpreter = interpreter
        self.entry: Path | None = None
        self.data = {
            "name": name, "role": role, "backend": backend, "native": native,
            "warmup": warmup, "runs": runs, "with_cpython": with_cpython,
            "status": "incomplete", "attempts": [], "identity": {},
            "identity_capture_ms": 0.0,
        }
        run.cases.append(self.data)
        self._snapshot("source", self.source, "before")
        self._snapshot("cli", self.cli, "before")
        self._snapshot("interpreter", _interpreter(interpreter, root), "before")

    def _snapshot(self, label: str, path: Path | None, stage: str) -> None:
        start = time.perf_counter()
        entry = self.data["identity"].setdefault(label, {})
        entry[stage] = _file_identity(path)
        self.data["identity_capture_ms"] += (time.perf_counter() - start) * 1000

    def set_entry(self, path: Path) -> None:
        self.entry = _rooted(path, self.root)
        self._snapshot("entry", self.entry, "before")

    def finish(self, status: str) -> None:
        self.data["status"] = status
        if "entry" not in self.data["identity"]:
            self._snapshot("entry", None, "before")
        self._snapshot("source", self.source, "after")
        self._snapshot("cli", self.cli, "after")
        self._snapshot("interpreter", _interpreter(self.interpreter, self.root), "after")
        self._snapshot("entry", self.entry, "after")
        for identity in self.data["identity"].values():
            before, after = identity["before"], identity["after"]
            identity["comparison"] = (
                "unknown" if any(item["state"] != "observed_at_rest" for item in (before, after))
                else "same_at_rest" if before == after else "changed_at_rest"
            )

    def capture(self, runner, command: list[str], env: dict[str, str], cwd: Path, *,
                phase: str, round_index: int | None, position: int, arm: str,
                expected: tuple[bytes, bytes] | None) -> Sample:
        # This bookkeeping and all digesting occur outside run_once's child timer.
        start = time.perf_counter()
        attempt = {
            "sequence": self.run.next_sequence(), "phase": phase, "round": round_index,
            "position": position, "arm": arm, "status": "attempted",
            "exit_code": None, "wall_ms": None, "maxrss_bytes": None,
            "stdout": None, "stderr": None, "oracle_exact": None,
            "receipt_overhead_ms": 0.0,
        }
        self.data["attempts"].append(attempt)
        attempt["receipt_overhead_ms"] = (time.perf_counter() - start) * 1000

        def launch_error():
            attempt["status"] = "launch-error"

        try:
            # Only the actual Popen failure site marks launch-error.
            sample = runner(command, env, cwd, None, on_launch_error=launch_error)
        except subprocess.TimeoutExpired as error:
            start = time.perf_counter()
            attempt["status"] = "timeout"
            attempt["stdout"] = _stream(error.output)
            attempt["stderr"] = _stream(error.stderr)
            attempt["receipt_overhead_ms"] += (time.perf_counter() - start) * 1000
            raise
        except BaseException:
            start = time.perf_counter()
            if attempt["status"] != "launch-error":
                attempt["status"] = "observation-error"
            attempt["receipt_overhead_ms"] += (time.perf_counter() - start) * 1000
            raise
        start = time.perf_counter()
        attempt["exit_code"] = sample.exit_code
        attempt["wall_ms"] = sample.wall_ms
        attempt["maxrss_bytes"] = sample.max_rss_bytes
        attempt["stdout"] = _stream(sample.stdout)
        attempt["stderr"] = _stream(sample.stderr)
        if sample.exit_code != 0:
            attempt["status"] = "exit-failed"
        else:
            if expected is not None:
                attempt["oracle_exact"] = (sample.stdout, sample.stderr) == expected
            attempt["status"] = "mismatch" if attempt["oracle_exact"] is False else "ok"
        attempt["receipt_overhead_ms"] += (time.perf_counter() - start) * 1000
        return sample


class DiagnosticRun:
    def __init__(self):
        self.cases: list[dict] = []
        self._sequence = 0

    def next_sequence(self) -> int:
        sequence = self._sequence
        self._sequence += 1
        return sequence

    def start_case(self, **kwargs) -> DiagnosticCase:
        return DiagnosticCase(self, **kwargs)

    def to_json(self) -> dict:
        return {
            "schema_version": 1,
            "protocol": "direct-wall-v3-diagnostic-receipt-v1",
            "qualification": "unqualified",
            "limitations": ["declared_files_at_rest_only", "loaded_runtime_unverified",
                            "host_natural_dose_unverified", "no_speed_qualification"],
            "cases": self.cases,
        }

    def save(self, path: Path) -> None:
        # Separate, explicit destination; never replace a legacy result or old receipt.
        payload = json.dumps(self.to_json(), ensure_ascii=False, indent=1, allow_nan=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as handle:
            handle.write(payload)
            handle.write("\n")
        print(f"诊断回执已保存至：{path}（不具备性能资格）")

    @contextmanager
    def persist(self, path: Path):
        try:
            yield
        except BaseException:
            # Preserve the original execution exception even if receipt persistence fails.
            try:
                self.save(path)
            except Exception as error:
                print(f"诊断回执保存失败：{type(error).__name__}", file=sys.stderr)
            raise
        else:
            self.save(path)
