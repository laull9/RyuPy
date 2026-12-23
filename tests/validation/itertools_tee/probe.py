"""原 NetworkX 3.3 的 pairwise 与公共 tee 回归；只验证函数体和独立输入，不代表整包成功。

用固定 CPython 3.12.13 执行：
python3.12 -IBS tests/validation/itertools_tee/probe.py <可信原包 networkx 子目录> <ryupy 可执行文件>
CLI 需有 CilEntryProbe。弱引用为 CP 行为依据，对应托管可达性另见 PyTeeTests。
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(command, cwd, **extra):
    proc = subprocess.run(command, cwd=cwd, capture_output=True, env={**os.environ, **extra}, timeout=120)
    check(not proc.returncode and not proc.stderr, (command, proc.returncode, proc.stderr[-1000:]))
    return proc.stdout


def original(folder, tmp):
    src = folder / "utils/misc.py"
    content = src.read_bytes()
    check(digest(content) == "8321c188d6030898d85f5ab9f6a0be0ee582a299cddf84f7c0477f7a71fdf2c9", "misc.py")
    statement = content.splitlines(keepends=True)[19]
    check(statement == b"from itertools import chain, tee\n", statement)
    body = content[content.index(b'def pairwise(iterable, cyclic=False):'):content.index(b'def groups(many_to_one):')]
    command = """for n in [0,1,2,5,58,115]:
    for cycle in [False,True]:
        print(n,cycle,list(pairwise(iter(range(n)),cycle)))
"""
    imported = """from pathlib import Path
import sys
base = Path(sys.argv[1])
sys.path.insert(0, str(base.parent))
import networkx
from networkx.utils.misc import pairwise
if networkx.__version__ != '3.3' or Path(networkx.__file__).resolve() != base / '__init__.py':
    raise RuntimeError('wrong package')
if Path(pairwise.__code__.co_filename).resolve() != base / 'utils/misc.py':
    raise RuntimeError('wrong function')
"""
    cp = run([sys.executable, "-IBS", "-c", imported + command, folder], tmp)
    print("原模块", digest(content), "原函数区间", digest(body))
    return statement + body + command.encode(), cp


def jit(cli, tmp, key, source, original_output=None):
    script = tmp / (key + ".py")
    script.write_bytes(source)
    cp = run([sys.executable, "-IBS", script.name], tmp)
    if original_output is not None:
        check(cp == original_output, "原包输出与独立函数不同")
    out = tmp / key
    subprocess.run([cli, script.name, "--native", "--mode", "jit", "-o", out], cwd=tmp, check=True, timeout=120)
    internal = out / "internal"
    pe = internal / (key + ".dll")
    runtime = internal / "RyuPy.Runtime.dll"
    if "RYUPY_RUNTIME_DIR" in os.environ:
        check(runtime.read_bytes() == (Path(os.environ["RYUPY_RUNTIME_DIR"]) / runtime.name).read_bytes(), "运行时")
    trace = tmp / (key + ".jsonl")
    script.unlink()
    result = run(["dotnet", pe], out, RYUPY_TEST_CIL_ENTRIES=str(trace))
    check(result == cp, (key, "与 CP 输出不同"))
    rows = [json.loads(line) for line in trace.read_bytes().splitlines()]
    check(rows[0]["kind"] == "module" and rows[0]["module"] == "__main__", "缺少入口")
    if original_output is not None:
        calls = [row for row in rows if row["kind"] == "function"]
        check(len(calls) == 12 and all(row["module"] == "__main__" and row["file"] == script.name
                                       and row["qualname"] == "pairwise" and row["first_line"] == 2
                                       for row in calls), "函数入口凭据")
    print(key, "源", digest(source), "PE", digest(pe.read_bytes()), "运行时", digest(runtime.read_bytes()),
          "stdout", len(result), digest(result))


def main():
    check(sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == "cpython", "预期 CPython 3.12.13")
    folder, cli = [Path(x).resolve(strict=True) for x in sys.argv[1:]]
    base = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as root:
        tmp = Path(root)
        lifetime = run([sys.executable, "-IBS", base / "lifetime.py"], tmp)
        check(lifetime == b"True\n" * 4, "CP 弱引用边界")
        print("CLI", digest(cli.read_bytes()))
        probe, full = original(folder, tmp)
        jit(cli, tmp, "pairwise_exact", probe, full)
        for suffix in ("", "_protocol", "_lifecycle"):
            key = "m3_6_itertools_tee" + suffix
            jit(cli, tmp, key, (base.parents[1] / "e2e" / "phase3" / (key + ".py")).read_bytes())


if __name__ == "__main__":
    main()
