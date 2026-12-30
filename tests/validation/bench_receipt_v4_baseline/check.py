"""Diagnostic for current v3 receipts only; no v4 product/qualifier, no real benchmark build.

All timing values in mocked round tests are synthetic labels, never performance claims.
The two genuine subprocesses are tiny handwritten stream/exit checks, not benchmark runs.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

STOCK = Path(os.environ["STOCK_ROOT"]).resolve()
BASE = "ab3815bd943ce8a3633f620846c4003a1af79020"
TREE = "92c5c3939aa431a86b5ec7af2c336a44250fb872"
PINS = {
    "tests/benchlib/__init__.py": "6866b631e59afcbbec1a72f048647d0106fb2f00",
    "tests/benchlib/artifact.py": "49b496cb0b9821f712dd6cc57d04db5327091f62",
    "tests/benchlib/measure.py": "a4a990e4179dcecff7e5f59454a8be1f59bc8858",
    "tests/benchlib/report.py": "07cb6983cfd990c489d52131acf273e148982a68",
    "tests/benchlib/suite.py": "d4e059f02e6f532f9ce34401b6a133b382f11bbb",
    "tests/benchlib/cpython_harness.py": "c51830a4f84c4694de4353cc58485d3397fcc4e6",
    "tests/benchlib/profile.py": "dc49265cd51e3a1bb6586145a3d57fe3c578cb7d",
    "tests/run_benchmarks.py": "f6d11f193d9cd90ebecba0922b233c85bdebdac6",
    "tests/test_bench_aot.py": "63e076b0ad8a01cc3debba73c01ce31ac1efacdd",
    "tests/aot/application_layout.py": "5ec1b33db6c0e8dcbad341b4a9eadb0794f49cdc",
    "tests/aot/manifest_verify.py": "bdccf24ca96c26c16fd5430543846ce2baf9920b",
    "docs/adr/0182-source-only-test-oracles.md": "b314913000fd90710b1e422207918a5676b88d53",
    "docs/adr/0052-aot-build-dist-and-bench.md": "eb43c1ff15c9a22d29ae2540851eaad7f52a9766"
}

def git(*args):
    return subprocess.check_output(["git", "-C", str(STOCK), *args], text=True).strip()

assert git("rev-parse", "HEAD") == BASE
assert git("rev-parse", "HEAD^{tree}") == TREE
assert not git("status", "--porcelain", "--untracked-files=no")
for path, sha in PINS.items():
    assert git("rev-parse", "HEAD:" + path) == sha
    assert git("hash-object", str(STOCK / path)) == sha
    print("PRODUCT_PIN", path, sha, flush=True)
assert sys.version.split()[0] == "3.12.13" and sys.implementation.name == "cpython"
sys.path.insert(0, str(STOCK / "tests"))
from benchlib import measure, report
from benchlib.suite import Benchmark, Variant

def digest(data):
    return hashlib.sha256(data).hexdigest()

def make_text_inputs(root):
    # Explicitly declared, benign text fixtures, never loaded/executed as binaries.
    paths = {
        "source": root / "source.py",
        "cli_text": root / "cli.txt",
        "entry_text": root / "payload" / "entry.txt",
        "dependency_text": root / "payload" / "dep.txt",
    }
    paths["entry_text"].parent.mkdir()
    contents = {
        "source": b'print("same")\n',
        "cli_text": b"not an executable: mock CLI only\n",
        "entry_text": b"not an executable: mock entry only\n",
        "dependency_text": b"declared harmless text dependency\n",
    }
    for name, path in paths.items():
        path.write_bytes(contents[name])
    return paths, contents

def recorded_shape(result):
    # Use existing JSON writer, not a new qualification classifier.
    env = {
        "backend": result.backend,
        "native": result.native,
        "measurement_protocol": "direct-wall-v3",
        "sampling_order": "cyclic_rotation_per_measured_round_after_independent_warmup",
    }
    return env

class CurrentV3ReceiptBaseline(unittest.TestCase):
    def test_actual_small_subprocess_raw_streams_exit_and_series_omissions(self):
        stdout = b"ledger-stdout\n"
        stderr = b"ledger-stderr\n"
        with tempfile.TemporaryDirectory(prefix="receipt-small-") as directory:
            root = Path(directory)
            for exit_code in (0, 7):
                code = (
                    "import sys;"
                    "sys.stdout.buffer.write(b'ledger-stdout\\n');"
                    "sys.stderr.buffer.write(b'ledger-stderr\\n');"
                    f"sys.exit({exit_code})"
                )
                sample = measure.run_once(
                    [sys.executable, "-B", "-c", code],
                    {"PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C.UTF-8"},
                    root, None,
                )
                self.assertEqual((sample.exit_code, sample.stdout, sample.stderr), (exit_code, stdout, stderr))
                self.assertEqual(sample.stats, {})
                print("ACTUAL_SMALL_PROCESS", exit_code, len(stdout), digest(sample.stdout),
                      len(stderr), digest(sample.stderr), "not a benchmark", flush=True)
                if exit_code == 0:
                    series = measure.Series()
                    series.add(sample)
                    saved = series.to_json()
                    self.assertEqual(set(saved), {"wall_ms", "main_ms", "maxrss", "stats"})
                    self.assertEqual(saved["wall_ms"], [sample.wall_ms])
                    self.assertEqual(saved["maxrss"], [sample.max_rss_bytes])
                    self.assertEqual(saved["main_ms"], [])
                    for field in ("stdout", "stderr", "exit_code", "stdout_sha256", "stderr_sha256", "ledger"):
                        self.assertNotIn(field, saved)

    def test_distinct_mock_rotation_and_v3_snapshot_preserved(self):
        with tempfile.TemporaryDirectory(prefix="receipt-rounds-") as directory:
            root = Path(directory)
            paths, _ = make_text_inputs(root)
            bench = Benchmark("ledger", paths["source"], variants=[
                Variant("z", {"RYUPY_PIC": "0"}), Variant("a", {"RYUPY_PIC": "1"}),
            ])
            plan = measure.Plan(root, sys.executable, 1, 4, True, False, root, "aot")
            first = ["cpython", "ryupy", "variant:z", "variant:a"]
            expected_order = [first[i:] + first[:i] for i in range(4)]
            bases = {label: 100 * (i + 1) for i, label in enumerate(first)}
            counts = {label: 0 for label in first}
            calls = []
            def sample(command, env, cwd, stats_env):
                is_harness = str(measure.HARNESS) in command
                label = ("variant:z" if env.get("RYUPY_PIC") == "0" else
                         "variant:a" if env.get("RYUPY_PIC") == "1" else
                         "cpython" if command[0] == sys.executable else "ryupy")
                ordinal = len(calls)
                calls.append((label, stats_env, is_harness))
                if stats_env or is_harness:
                    return measure.Sample(999, 999, {"main_ms": 77} if stats_env else {"main_ms": 88}, b"same\n", b"", 0)
                if ordinal <= 4:  # separate CP oracle plus complete warmup rotation
                    return measure.Sample(1, 2, {}, b"same\n", b"", 0)
                counts[label] += 1
                number = bases[label] + counts[label]
                return measure.Sample(number, number * 1024, {}, b"same\n", b"", 0)
            with patch.object(measure, "build_case", return_value=(paths["entry_text"], 4, "", "ok")), \
                 patch.object(measure, "run_once", side_effect=sample):
                result = measure.measure_bench(plan, paths["cli_text"], None, bench)
            self.assertEqual(result.status, "ok")
            self.assertEqual(result.sampling_order, expected_order)
            self.assertEqual([label for label, _, _ in calls[5:21]], sum(expected_order, []))
            self.assertTrue(all(stats is None and not harness for _, stats, harness in calls[1:21]))
            self.assertEqual(len(calls), 23)  # oracle + warmup4 + measured16 + two stats
            self.assertEqual(counts, {label: 4 for label in first})
            self.assertEqual(result.ryupy.main_ms, [77])
            self.assertEqual(result.cpython.main_ms, [])
            env = recorded_shape(result)
            env.update({"runs": 4, "warmup": 1})
            path = root / "v3.json"
            report.save(path, env, [result])
            original_bytes = path.read_bytes()
            payload = json.loads(original_bytes)
            self.assertEqual(set(payload), {"environment", "results"})
            row = payload["results"][0]
            self.assertEqual(set(row), {"name", "category", "status", "note", "backend", "native",
                                       "compile_ms", "cpython", "ryupy", "variants", "sampling_order"})
            series = {"cpython": row["cpython"], "ryupy": row["ryupy"],
                      **{"variant:" + key: value for key, value in row["variants"].items()}}
            for label, values in series.items():
                self.assertEqual(values["wall_ms"], [bases[label] + i for i in range(1, 5)])
                self.assertEqual(values["maxrss"], [(bases[label] + i) * 1024 for i in range(1, 5)])
            # Explicit recorded order survives dictionary key reordering; no historical inference.
            sorted_path = root / "v3-sorted-keys.json"
            sorted_path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
            _, sorted_rows = report.load(sorted_path)
            ordered_row = sorted_rows["ledger"]
            self.assertEqual(list(ordered_row["variants"]), ["a", "z"])
            self.assertEqual(ordered_row["sampling_order"], expected_order)
            arms = {"cpython": ordered_row["cpython"], "ryupy": ordered_row["ryupy"],
                    **{"variant:" + k: v for k, v in ordered_row["variants"].items()}}
            order = ordered_row["sampling_order"][1]
            self.assertEqual([(label, arms[label]["wall_ms"][1], arms[label]["maxrss"][1]) for label in order],
                             [("ryupy", 202, 202*1024), ("variant:z", 302, 302*1024),
                              ("variant:a", 402, 402*1024), ("cpython", 102, 102*1024)])
            saved_env, rows = report.load(path)
            table = "\n".join(report.compare_table([result], saved_env, rows))
            self.assertIn("仅描述性原始观察", table)
            self.assertIn("不判定版本性能改善或退化", table)
            # A caller's claimed identity/qualification cannot change historical reporting.
            fake_env = {**saved_env, "host": "same", "qualified": True, "source_sha256": "claimed", "artifact_sha256": "claimed"}
            self.assertEqual(table, "\n".join(report.compare_table([result], fake_env, rows)))
            self.assertEqual(path.read_bytes(), original_bytes)
            for field in ("ledger", "source_sha256", "artifact_sha256", "qualified", "host_dose", "loaded_runtime"):
                self.assertNotIn(field, row)
                self.assertNotIn(field, saved_env)
            with self.assertRaisesRegex(ValueError, "测量协议不同"):
                report.validate_comparison("aot", True, {**saved_env, "measurement_protocol": "direct-wall-v4"}, rows)
            print("MOCK_ROTATIONS_SHAPE_ONLY", result.sampling_order, "v3 no per-sample identity or qualification", flush=True)

    def test_partial_attempt_is_present_in_order_but_not_sample_series(self):
        with tempfile.TemporaryDirectory(prefix="receipt-partial-") as directory:
            root = Path(directory)
            paths, _ = make_text_inputs(root)
            bench = Benchmark("partial", paths["source"], variants=[Variant("z", {"RYUPY_PIC": "0"})])
            plan = measure.Plan(root, sys.executable, 0, 3, True, False, root, "aot")
            for failed, status in (
                (measure.Sample(1, 2, {}, b"wrong\n", b"exit7\n", 7), "variant-failed"),
                (measure.Sample(1, 2, {}, b"same\n", b"unexpected-stderr\n", 0), "mismatch"),
            ):
                with self.subTest(status=status):
                    calls = []
                    def sample(command, env, cwd, stats_env):
                        label = ("variant:z" if env.get("RYUPY_PIC") == "0" else
                                 "cpython" if command[0] == sys.executable else "ryupy")
                        calls.append(label)
                        if len(calls) == 6:  # oracle, first full rotation, then RyuPy and failed variant
                            return failed
                        return measure.Sample(1, 2, {}, b"same\n", b"", 0)
                    with patch.object(measure, "build_case", return_value=(paths["entry_text"], 4, "", "ok")), \
                         patch.object(measure, "run_once", side_effect=sample):
                        result = measure.measure_bench(plan, paths["cli_text"], None, bench)
                    self.assertEqual(result.status, status)
                    self.assertEqual(calls, ["cpython", "cpython", "ryupy", "variant:z", "ryupy", "variant:z"])
                    self.assertEqual(result.sampling_order, [["cpython", "ryupy", "variant:z"], ["ryupy", "variant:z"]])
                    self.assertEqual([len(result.cpython.wall_ms), len(result.ryupy.wall_ms),
                                      len(result.variants["z"].wall_ms)], [1, 2, 1])
                    self.assertIsNone(report.speedup(result))
                    path = root / (status + ".json")
                    report.save(path, recorded_shape(result), [result])
                    _, rows = report.load(path)
                    row = rows["partial"]
                    self.assertEqual(row["status"], status)
                    self.assertNotIn("ledger", row)
                    self.assertNotIn("exit_code", row["variants"]["z"])
                    print("MOCK_PARTIAL_ATTEMPT", status, result.sampling_order,
                          "retained successful arrays only", [1,2,1], flush=True)

    def test_no_cpython_measured_oracle_only_is_not_comparable(self):
        with tempfile.TemporaryDirectory(prefix="receipt-oracle-only-") as directory:
            root = Path(directory)
            paths, _ = make_text_inputs(root)
            bench = Benchmark("no_cp", paths["source"], variants=[Variant("z", {"RYUPY_PIC": "0"})])
            plan = measure.Plan(root, sys.executable, 0, 2, False, False, root, "aot")
            calls = []
            def sample(command, env, cwd, stats_env):
                calls.append((command[0] == sys.executable, stats_env, str(measure.HARNESS) in command))
                return measure.Sample(1, 2, {"main_ms": 3} if stats_env else {}, b"same\n", b"", 0)
            with patch.object(measure, "build_case", return_value=(paths["entry_text"], 4, "", "ok")), \
                 patch.object(measure, "run_once", side_effect=sample):
                result = measure.measure_bench(plan, paths["cli_text"], None, bench)
            self.assertEqual(result.status, "ok")
            self.assertEqual(result.sampling_order, [["ryupy", "variant:z"], ["variant:z", "ryupy"]])
            self.assertIsNone(result.cpython)
            self.assertIsNone(report.speedup(result))
            self.assertEqual(sum(cp for cp, _, _ in calls), 1)
            self.assertFalse(any(harness for _, _, harness in calls))
            print("ORACLE_ONLY_NO_CP_MEASUREMENT", result.sampling_order, flush=True)

    def test_current_environment_reports_context_not_identity_qualification(self):
        with tempfile.TemporaryDirectory(prefix="receipt-env-") as directory:
            def command_output(command):
                if command[0] == "git":
                    return "" if "status" in command else "fixture-short-sha"
                if command[0] == "dotnet":
                    return "fixture-sdk"
                if command[0] == sys.executable:
                    return "3.12.13"
                return "unknown"
            with patch.object(report, "_command_output", side_effect=command_output) as calls:
                env = report.environment(Path(directory), sys.executable, 4, 1, "aot", native=True)
            self.assertEqual(env["measurement_protocol"], "direct-wall-v3")
            self.assertEqual(env["sampling_order"], "cyclic_rotation_per_measured_round_after_independent_warmup")
            self.assertEqual(env["commit"], "fixture-short-sha")
            self.assertIn("--short", calls.call_args_list[-1].args[0])
            self.assertEqual((env["runs"], env["warmup"], env["backend"], env["native"]), (4, 1, "aot", True))
            for field in ("source_sha256", "artifact_sha256", "ledger", "host_dose", "loaded_runtime", "qualified"):
                self.assertNotIn(field, env)
            self.assertIn("sampling_order", "\n".join(report.environment_lines(env)))
            print("V3_CONTEXT_ONLY", env["measurement_protocol"], "no loaded-runtime or natural host-dose identity", flush=True)

    def test_declared_text_identity_only_not_execution_identity(self):
        with tempfile.TemporaryDirectory(prefix="receipt-declared-text-") as directory:
            root = Path(directory)
            paths, contents = make_text_inputs(root)
            # No recursive directory walk, no binary load, no arbitrary filesystem access.
            before = {name: digest(path.read_bytes()) for name, path in paths.items()}
            self.assertEqual(before, {name: digest(value) for name, value in contents.items()})
            paths["source"].write_bytes(b'# changed source\nprint("same")\n')
            paths["dependency_text"].write_bytes(b"changed declared harmless text dependency\n")
            after = {name: digest(path.read_bytes()) for name, path in paths.items()}
            self.assertNotEqual(before["source"], after["source"])
            self.assertNotEqual(before["dependency_text"], after["dependency_text"])
            self.assertEqual(before["cli_text"], after["cli_text"])
            self.assertEqual(before["entry_text"], after["entry_text"])
            paths["dependency_text"].unlink()
            with self.assertRaises(FileNotFoundError):
                paths["dependency_text"].read_bytes()
            print("DECLARED_TEXT_IDENTITY_ONLY", json.dumps({"before": before, "after": after}, sort_keys=True),
                  "dependency missing after removal; no executable/loaded identity or host-dose claim", flush=True)

if __name__ == "__main__":
    print("V4_DIAGNOSTIC_ONLY_CURRENT_V3_PRODUCT_NO_NEW_QUALIFIER", BASE, TREE, flush=True)
    unittest.main(verbosity=2)
