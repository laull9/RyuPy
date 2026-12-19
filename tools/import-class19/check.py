"""同名导入与类以源码执行顺序共享模块公开槽。"""
import os
from pathlib import Path
import subprocess
import sys

old, candidate, cp39 = sys.argv[1:]
root = Path(__file__).resolve().parent
env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
for name, rows, known_red in (("binding.py", 3, True), ("unaliased.py", 10, True),
                              ("module_alias.py", 2, False), ("class_then_import.py", 2, False)):
    path = root / name
    results = {}
    for label, command in (("CP312", [sys.executable, "-BS"]), ("CP39", [cp39, "-BS"]),
                           ("baseline", [old, "--native", "run"]), ("candidate", [candidate, "--native", "run"])):
        result = subprocess.run(command + [path], cwd=root, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=120)
        results[label] = (result.returncode, result.stdout, result.stderr)
        print(name, label, *results[label], flush=True)
    expected = results["CP312"]
    assert expected[0] == 0 and not expected[2] and expected[1].count(b"\n") == rows
    assert results["CP39"] == expected
    if known_red:
        assert results["baseline"][0] == 1 and b"'NoneType' object is not callable" in results["baseline"][2]
    assert results["candidate"] == expected
