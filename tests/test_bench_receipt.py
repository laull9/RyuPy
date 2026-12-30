"""Ordinary opt-in receipt unit tests; mocked benchmark arms never execute text payloads."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from benchlib import measure, report
from benchlib.receipt import DiagnosticRun
from benchlib.suite import Benchmark, Variant
import run_benchmarks


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def files(root: Path) -> dict[str, Path]:
    paths = {name: root / name for name in ("source.py", "cli.txt", "entry.txt", "python.txt")}
    for name, path in paths.items():
        path.write_text("declared harmless text fixture: " + name, encoding="utf-8")
    return paths


def begin(run: DiagnosticRun, root: Path, paths: dict[str, Path], interpreter: str | None = None):
    case = run.start_case(name="tiny", role="requested", backend="jit", native=True,
                          root=root, source=paths["source.py"], cli=paths["cli.txt"],
                          interpreter=interpreter or str(paths["python.txt"]), warmup=0, runs=0,
                          with_cpython=False)
    case.set_entry(paths["entry.txt"])
    return case


def env_for(result: measure.Result) -> dict:
    return {"backend": result.backend, "native": result.native, "measurement_protocol": "direct-wall-v3"}


class TestBenchDiagnosticReceipt(unittest.TestCase):
    def test_actual_small_process_raw_exit_stream_digest_and_no_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = files(root)
            run = DiagnosticRun()
            case = begin(run, root, paths, interpreter=sys.executable)
            for code in (0, 7):
                program = ("import sys;sys.stdout.buffer.write(b'ledger-stdout\\n');"
                           "sys.stderr.buffer.write(b'ledger-stderr\\n');"
                           f"sys.exit({code})")
                sample = case.capture(measure.run_once, [sys.executable, "-B", "-c", program],
                                      {"PYTHONNOUSERSITE": "1", "PRIVATE_MARKER": "secret-fixture"},
                                      root, phase="oracle", round_index=None, position=0, arm="cpython",
                                      expected=None)
                attempt = case.data["attempts"][-1]
                self.assertEqual(attempt["exit_code"], code)
                self.assertEqual(attempt["status"], "ok" if code == 0 else "exit-failed")
                self.assertEqual(attempt["wall_ms"], sample.wall_ms)
                self.assertEqual(attempt["maxrss_bytes"], sample.max_rss_bytes)
                self.assertEqual(attempt["stdout"], {"size_bytes": 14, "sha256": digest(b"ledger-stdout\n")})
                self.assertEqual(attempt["stderr"], {"size_bytes": 14, "sha256": digest(b"ledger-stderr\n")})
                self.assertGreaterEqual(attempt["receipt_overhead_ms"], 0)
                self.assertIsNone(attempt["oracle_exact"])
            case.finish("cpython-failed")
            payload = run.to_json()
            raw = json.dumps(payload)
            self.assertEqual(payload["qualification"], "unqualified")
            self.assertNotIn("secret-fixture", raw)
            self.assertNotIn("ledger-stdout", raw)
            self.assertNotIn("ledger-stderr", raw)
            self.assertEqual([a["sequence"] for a in case.data["attempts"]], [0, 1])

    def test_observed_launch_error_timeout_and_other_exception_no_invented_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = DiagnosticRun()
            case = begin(run, root, files(root))
            with self.assertRaises(FileNotFoundError):
                case.capture(measure.run_once, [str(root / "does-not-exist")], {}, root,
                             phase="measured", round_index=0, position=0, arm="ryupy", expected=None)
            self.assertEqual(case.data["attempts"][0]["status"], "launch-error")
            def timeout(*args, **kwargs):
                raise subprocess.TimeoutExpired("fixture", 1, output=b"partial", stderr=b"err")
            with self.assertRaises(subprocess.TimeoutExpired):
                case.capture(timeout, [], {}, root, phase="measured", round_index=0, position=1,
                             arm="cpython", expected=None)
            self.assertEqual(case.data["attempts"][1]["status"], "timeout")
            self.assertEqual(case.data["attempts"][1]["stdout"], {"size_bytes": 7, "sha256": digest(b"partial")})
            self.assertEqual(case.data["attempts"][1]["stderr"], {"size_bytes": 3, "sha256": digest(b"err")})
            def other(*args, **kwargs):
                raise OSError("fixture non-launch observation")
            with self.assertRaises(OSError):
                case.capture(other, [], {}, root, phase="oracle", round_index=None, position=0,
                             arm="cpython", expected=None)
            self.assertEqual(case.data["attempts"][2]["status"], "observation-error")
            for attempt in case.data["attempts"]:
                for name in ("exit_code", "wall_ms", "maxrss_bytes", "oracle_exact"):
                    self.assertIsNone(attempt[name])
            self.assertIsNone(case.data["attempts"][0]["stdout"])
            case.finish("aborted")

    def test_distinct_mock_rotations_and_default_v3_json_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = files(root)
            bench = Benchmark("ledger", paths["source.py"], variants=[
                Variant("z", {"RYUPY_PIC": "0"}), Variant("a", {"RYUPY_PIC": "1"}),
            ])
            first = ["cpython", "ryupy", "variant:z", "variant:a"]
            expected_order = [first[i:] + first[:i] for i in range(4)]
            bases = {label: (i + 1) * 100 for i, label in enumerate(first)}
            def execute(receipt):
                counts = dict.fromkeys(first, 0)
                calls = []
                def sample(command, env, cwd, stats_env, **kwargs):
                    is_cp = command[0] == str(paths["python.txt"])
                    harness = str(measure.HARNESS) in command
                    label = ("variant:z" if env.get("RYUPY_PIC") == "0" else
                             "variant:a" if env.get("RYUPY_PIC") == "1" else
                             "cpython" if is_cp else "ryupy")
                    ordinal = len(calls)
                    calls.append((label, stats_env, harness, bool(kwargs)))
                    if stats_env or harness:
                        self.assertFalse(kwargs)
                        return measure.Sample(999, 999, {"main_ms": 77}, b"same\n", b"", 0)
                    self.assertEqual(bool(kwargs), receipt is not None)
                    if ordinal <= 4:
                        return measure.Sample(1, 2, {}, b"same\n", b"", 0)
                    counts[label] += 1
                    number = bases[label] + counts[label]
                    return measure.Sample(number, number * 1024, {}, b"same\n", b"", 0)
                plan = measure.Plan(root, str(paths["python.txt"]), 1, 4, True, False,
                                    root, "aot", diagnostic_receipt=receipt)
                with patch.object(measure, "build_case", return_value=(paths["entry.txt"], 4, "", "ok")), \
                     patch.object(measure, "run_once", side_effect=sample):
                    result = measure.measure_bench(plan, paths["cli.txt"], None, bench)
                self.assertEqual(result.status, "ok")
                self.assertEqual(result.sampling_order, expected_order)
                self.assertEqual([label for label, _, _, _ in calls[5:21]], sum(expected_order, []))
                self.assertEqual(len(calls), 23)
                return result
            default = execute(None)
            receipt = DiagnosticRun()
            observed = execute(receipt)
            default_path, observed_path = root / "default.json", root / "observed.json"
            report.save(default_path, env_for(default), [default])
            original = default_path.read_bytes()
            report.save(observed_path, env_for(observed), [observed])
            self.assertEqual(observed_path.read_bytes(), original)
            _, rows = report.load(default_path)
            self.assertNotIn("ledger", rows["ledger"])
            case = receipt.cases[0]
            attempts = case["attempts"]
            self.assertEqual(len(attempts), 21)
            self.assertEqual([a["phase"] for a in attempts], ["oracle"] + ["warmup"]*4 + ["measured"]*16)
            self.assertEqual([a["sequence"] for a in attempts], list(range(21)))
            for index, attempt in enumerate(attempts[5:]):
                round_index, position = divmod(index, 4)
                arm = expected_order[round_index][position]
                self.assertEqual((attempt["round"], attempt["position"], attempt["arm"]),
                                 (round_index, position, arm))
                self.assertEqual(attempt["wall_ms"], bases[arm] + round_index + 1)
                self.assertEqual(attempt["maxrss_bytes"], (bases[arm] + round_index + 1) * 1024)
                self.assertTrue(attempt["oracle_exact"])
            self.assertEqual(case["status"], "ok")
            self.assertEqual(receipt.to_json()["qualification"], "unqualified")

    def test_partial_failure_and_stderr_mismatch_keep_chronological_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = files(root)
            for failed, status, receipt_status in (
                (measure.Sample(1, 2, {}, b"wrong\n", b"exit7\n", 7), "variant-failed", "exit-failed"),
                (measure.Sample(1, 2, {}, b"same\n", b"warning\n", 0), "mismatch", "mismatch"),
            ):
                run = DiagnosticRun()
                bench = Benchmark("partial", paths["source.py"], variants=[Variant("z", {"RYUPY_PIC": "0"})])
                plan = measure.Plan(root, str(paths["python.txt"]), 0, 3, True, False,
                                    root, "aot", diagnostic_receipt=run)
                calls = []
                def sample(command, env, cwd, stats_env, **kwargs):
                    calls.append(command)
                    return failed if len(calls) == 6 else measure.Sample(1, 2, {}, b"same\n", b"", 0)
                with patch.object(measure, "build_case", return_value=(paths["entry.txt"], 4, "", "ok")), \
                     patch.object(measure, "run_once", side_effect=sample):
                    result = measure.measure_bench(plan, paths["cli.txt"], None, bench)
                case = run.cases[0]
                self.assertEqual(result.status, status)
                self.assertEqual(case["status"], status)
                self.assertEqual(len(case["attempts"]), 6)
                last = case["attempts"][-1]
                self.assertEqual((last["phase"], last["round"], last["position"], last["arm"]),
                                 ("measured", 1, 1, "variant:z"))
                self.assertEqual(last["status"], receipt_status)
                self.assertEqual(last["exit_code"], failed.exit_code)
                self.assertEqual(last["stderr"]["sha256"], digest(failed.stderr))
                self.assertEqual([len(result.cpython.wall_ms), len(result.ryupy.wall_ms),
                                  len(result.variants["z"].wall_ms)], [1,2,1])

    def test_no_cpython_timed_oracle_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = files(root)
            run = DiagnosticRun()
            bench = Benchmark("no_cp", paths["source.py"])
            plan = measure.Plan(root, str(paths["python.txt"]), 0, 2, False, False,
                                root, "aot", diagnostic_receipt=run)
            def sample(command, env, cwd, stats_env, **kwargs):
                return measure.Sample(1, 2, {"main_ms": 1} if stats_env else {}, b"same\n", b"", 0)
            with patch.object(measure, "build_case", return_value=(paths["entry.txt"], 4, "", "ok")), \
                 patch.object(measure, "run_once", side_effect=sample):
                result = measure.measure_bench(plan, paths["cli.txt"], None, bench)
            self.assertIsNone(result.cpython)
            self.assertIsNone(report.speedup(result))
            self.assertEqual([(a["phase"], a["arm"]) for a in run.cases[0]["attempts"]],
                             [("oracle", "cpython"), ("measured", "ryupy"), ("measured", "ryupy")])
            self.assertEqual(run.to_json()["qualification"], "unqualified")

    def test_declared_file_changes_and_missing_identity_remain_unqualified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = files(root)
            run = DiagnosticRun()
            case = begin(run, root, paths)
            before = case.data["identity"]
            self.assertEqual(before["source"]["before"]["sha256"], digest(paths["source.py"].read_bytes()))
            self.assertEqual(before["interpreter"]["before"]["sha256"], digest(paths["python.txt"].read_bytes()))
            paths["source.py"].write_text("changed harmless source", encoding="utf-8")
            paths["entry.txt"].unlink()
            case.finish("aborted")
            self.assertEqual(before["source"]["comparison"], "changed_at_rest")
            self.assertEqual(before["entry"]["after"]["state"], "missing")
            self.assertEqual(before["entry"]["comparison"], "unknown")
            self.assertEqual(before["cli"]["comparison"], "same_at_rest")
            self.assertEqual(run.to_json()["qualification"], "unqualified")
            self.assertIn("loaded_runtime_unverified", run.to_json()["limitations"])

    def test_separate_persistence_no_overwrite_and_cli_opt_in_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "receipt.json"
            run = DiagnosticRun()
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "fixture"):
                    with run.persist(path):
                        raise RuntimeError("fixture")
            original = path.read_bytes()
            self.assertEqual(json.loads(original)["qualification"], "unqualified")
            with self.assertRaises(FileExistsError):
                run.save(path)
            self.assertEqual(path.read_bytes(), original)
            self.assertIsNone(run_benchmarks.parse_args([]).diagnostic_receipt)
            self.assertEqual(run_benchmarks.parse_args(["--diagnostic-receipt", str(path)]).diagnostic_receipt, str(path))
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                run_benchmarks.parse_args(["--diagnostic-receipt", str(path), "--profile"])
            other = root / "new.json"
            with patch.object(run_benchmarks.suite, "discover", return_value=[Benchmark("hello", root / "hello.py")]), \
                 patch.object(measure, "build_cli") as build, redirect_stderr(io.StringIO()):
                self.assertEqual(run_benchmarks.main(["--diagnostic-receipt", str(other), "--save", str(other)]), 2)
                build.assert_not_called()
            self.assertFalse(other.exists())


if __name__ == "__main__":
    unittest.main()
