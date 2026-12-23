"""输入重放合同：分布、排序及配对防误报；不依赖已安装的 RyuPy。"""
from collections import Counter
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records_controls as control


class RecordsControlsTests(unittest.TestCase):
    def test_distributions_are_reproducible_and_separate(self):
        cases = dict(control.cases())
        self.assertEqual(cases, dict(control.cases()))
        original = cases["ordered"]
        shuffled = cases["shuffled"]
        self.assertNotEqual(original, shuffled)
        self.assertCountEqual(original, shuffled)
        self.assertEqual(control.oracle(original), control.oracle(shuffled))
        for name, expected in (("ordered", {1875: 32}), ("shuffled", {1875: 32}),
                               ("skew", {12000: 4, 1: 12000}), ("wide", {2: 30000})):
            data = cases[name]
            self.assertEqual(60000, len(data))
            self.assertTrue(all(u.isascii() and len(u) == 3 for u, _, _ in data))
            self.assertEqual(expected, Counter(Counter((u, a) for u, a, _ in data).values()))
            if name in ("skew", "wide"):
                self.assertEqual([r[1:] for r in data], [r[1:] for r in shuffled])

    def test_oracle_uses_first_seen_for_ties_and_double_purchase(self):
        # 字典序会把 aaa 排在 zzz 前，不能取代首次出现顺序。
        rows = [("zzz", "buy", 4), ("aaa", "view", 9), ("zzz", "cart", 1)]
        self.assertEqual(control.oracle(rows), b"zzz           9     1\naaa           9     0\n")

    def test_source_anchor_must_be_unique(self):
        original = control.SOURCE.read_text(encoding="utf-8")
        replay = control.replay_source(original)
        self.assertEqual(original.split("records = parse(text)")[1],
                         replay.split("records = parse(text)")[1])
        for broken in ("", original + original):
            with self.assertRaises(ValueError):
                control.replay_source(broken)

    def test_same_cli_copy_is_not_a_comparison(self):
        with tempfile.TemporaryDirectory(dir=control.measure.get_safe_external_dir(control.ROOT)) as tmp:
            root = Path(tmp)
            a, b = root / "old", root / "new"
            a.write_bytes(b"same")
            b.write_bytes(a.read_bytes())
            with self.assertRaisesRegex(ValueError, "CLI 内容相同"):
                control.products(root, root / "not-used.py", a, b)

    def test_stale_output_stderr_exit_and_modified_input_fail(self):
        with tempfile.TemporaryDirectory(dir=control.measure.get_safe_external_dir(control.ROOT)) as tmp:
            root = Path(tmp)
            path = root / "records.csv"
            data = b"zzz,buy,4"
            path.write_bytes(data)
            expected = control.oracle([("zzz", "buy", 4)])
            stale = control.oracle([("zzz", "buy", 5)])
            for out, err, code in [(stale, b"", 0), (expected, b"warning", 0), (expected, b"", 2)]:
                sample = control.measure.Sample(1, 0, {}, out, err, code)
                with patch.object(control.measure, "run_once", return_value=sample):
                    with self.assertRaises(ValueError):
                        control.checked(["mock"], root, expected, data)

            def tamper(*args):
                path.write_bytes(b"zzz,buy,5")
                return control.measure.Sample(1, 0, {}, expected, b"")

            with patch.object(control.measure, "run_once", side_effect=tamper):
                with self.assertRaisesRegex(ValueError, "执行中"):
                    control.checked(["mock"], root, expected, data)
                with self.assertRaisesRegex(ValueError, "执行前"):
                    control.checked(["mock"], root, expected, data)

    def test_six_permutations_and_paired_ratios(self):
        # 只验驱动，伪样本不进入任何计时报告。
        from argparse import Namespace
        commands = {label: [label] for label in ("CP", "A", "B")}

        def sample(command, *args):
            return {"ms": {"CP": 10, "A": 4, "B": 3}.get(command[0], 1), "rss_bytes": 0}

        with tempfile.TemporaryDirectory(dir=control.measure.get_safe_external_dir(control.ROOT)) as tmp:
            with patch.object(control, "products", return_value=(commands, {})), \
                    patch.object(control, "cases", return_value=[("mock", [("abc", "buy", 1)])]), \
                    patch.object(control, "checked", side_effect=sample):
                options = Namespace(old=None, new=None, check_only=False, runs=6)
                result = control.run(Path(tmp), options)["cases"]["mock"]
        self.assertEqual(len(set(row["order"] for row in result["samples"])), 6)
        self.assertEqual(result["median_b_over_a"], 0.75)
        self.assertEqual(result["b_faster"], 6)


if __name__ == "__main__":
    unittest.main()
