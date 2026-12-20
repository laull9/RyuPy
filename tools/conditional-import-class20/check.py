import json
import os
from pathlib import Path
import subprocess
import sys

ryupy, cp39 = sys.argv[1:3]
root = Path(__file__).resolve().parent
env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
fixtures = {
    "taken_after": b"True True\n",
    "skipped_after": b"False False\n",
    "taken_before": b"True True\nFalse False\n",
    "skipped_before": b"unbound\nFalse False\n",
    "local_only": b"True\nFalse False\n",
    "direct": b"True True\n",
}
verdict = {}
for name, output in fixtures.items():
    expected = (0, output, b"")
    for label, command in (("cp312", [sys.executable, "-BS"]), ("cp39", [cp39, "-BS"]),
                           ("native", [ryupy, "--native", "run"])):
        result = subprocess.run(command + [str(root / f"{name}.py")], cwd=root, env=env,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        observed = (result.returncode, result.stdout, result.stderr)
        print(label, name, repr(observed), flush=True)
        if label != "native":
            assert observed == expected, (name,label,observed)
        else:
            verdict[name] = observed == expected
print("CONDITIONAL_IMPORT_BASELINE", json.dumps(verdict, sort_keys=True), flush=True)
assert verdict["direct"], "previous direct-import green control regressed"
