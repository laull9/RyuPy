"""固定双 CPython 先独立执行各用例，再用同一入口比原生 CLI；有任何差异即为红。"""
import argparse
from pathlib import Path
import os
import subprocess
import tempfile

p = argparse.ArgumentParser()
for key in ("py39", "py312", "ryupy"):
    p.add_argument("--" + key, type=lambda v: str(Path(v).resolve()), required=True)
args = p.parse_args()
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
for k in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "RYUPY_RUNTIME_DIR"):
    env.pop(k, None)
def run(cmd, work):
    r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, timeout=60)
    return r.returncode, r.stdout, r.stderr
for py, version in [(args.py39, "3.9.25"), (args.py312, "3.12.13")]:
    if run([py, "-ESc", "import platform;print(platform.python_version())"], None) != (0, (version+"\n").encode(), b""):
        raise SystemExit("错误的 CPython 对照版本：" + version)

# 3.9 在再次调用函数时使用替换后的内建表，3.12 保留创建时的表。未指定目标版本不得混成一个通过率。
with tempfile.TemporaryDirectory() as d:
    source = str(Path(__file__).with_name("builtin_version.py").resolve())
    outputs = [run([py, "-EBS", source], d) for py in (args.py39, args.py312)]
    # 只登记差异及同次运行的两个输出；不以其中一个解释器的结果代替另一版。
    if any(rc or err or not out for rc, out, err in outputs) or outputs[0] == outputs[1]:
        raise SystemExit(f"未重现替换内建表的版本差异：{outputs!r}")
    print("function_builtin_replacement: 独立版本证据，不计通用通过数", [x[1] for x in outputs])
red = 0
for name in ("retained", "delayed", "alias"):
    with tempfile.TemporaryDirectory() as d:
        entry = Path(d) / "entry.py"
        entry.write_bytes((Path(__file__).parent / (name + ".py")).read_bytes())
        left, right = [run([py, "-EBS", str(entry)], d) for py in (args.py39, args.py312)]
        if left != right or left[0] or left[2] or not left[1]:
            raise SystemExit(f"{name}: invalid CPython controls: {left!r} {right!r}")
        got = run([args.ryupy, "--native", "run", str(entry)], d)
        if got != left:
            print(f"{name}: RED, CP stdout={left[1]!r}, RyuPy exit={got[0]} stdout={got[1]!r} stderr={got[2].decode('utf-8', errors='replace').splitlines()[:1]!r}")
            red += 1
        else:
            print(f"{name}: PASS ({len(left[1])} bytes)")
raise SystemExit(int(red != 0))
