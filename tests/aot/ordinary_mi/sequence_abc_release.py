"""原生序列 ABC 受限单文件：真实同模块图及独立拒绝对照。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))
from run_projects_onefile import build, relocate

POSITIVE = """
from collections.abc import Sequence as S, KeysView as K, ValuesView, ItemsView, MutableSet
class Shelf(S):
    def __len__(self):
        return 3
    def __getitem__(self, i):
        return (3, 7, 8)[i]
class Upper(Shelf):
    pass
class Green(K, S):
    def __getitem__(self, i):
        return tuple(self._mapping)[i]
class Purple(ItemsView, S):
    pass
class Coral(ValuesView, S):
    pass
class Orange(MutableSet, S):
    pass
print(Upper()[1], len(Upper()), issubclass(Upper, S), isinstance(Upper(), Shelf))
print(Green.__bases__[0] is K, Green.__bases__[1] is S, Green.__mro__[0] is Green)
for cls in [Purple, Coral, Orange]:
    try:
        cls()
    except TypeError:
        print("abstract")
"""
POISON = """
from collections.abc import Sequence as Original
import collections.abc as module
class Sequence(Original):
    pass
Sequence.__module__ = "__main__"
module.Sequence = Sequence
"""
FAKE = """
import poison
from collections.abc import Sequence as Root
class Child(Root):
    print("body")
print("published")
"""
HOOK = """
from collections.abc import Sequence
class Bad(Sequence):
    def __mro_entries__(self, bases):
        return ()
print("published")
"""
LATE_IMPORT = """
from collections.abc import Sequence
class A(Sequence):
    pass
from collections.abc import MutableSequence
class B(MutableSequence):
    pass
"""


def verify(cli, root, name, code, *, poison=False, expected_error=None, rejected=False):
    case = root / name
    inputs = case / "source"
    evidence = case / "evidence"
    inputs.mkdir(parents=True)
    evidence.mkdir()
    entry = inputs / "main.py"
    entry.write_text(code, encoding="utf-8")
    if poison:
        (inputs / "poison.py").write_text(POISON, encoding="utf-8")
    cp = subprocess.run([sys.executable, "-BS", entry], cwd=case, capture_output=True,
                        timeout=30, check=True)
    assert not cp.stderr
    row, executable = build(cli, entry, [], inputs / "out", evidence, os.environ)
    if rejected:
        assert row["status"] == "unsupported" and "多继承C3" in row["detail"], row
        assert not list(inputs.rglob("*.dll")) and executable is None
        print(name, "编译期拒绝", flush=True)
        return
    assert executable is not None, row
    result, streams = relocate(executable, inputs, evidence)
    assert result["failure"] is None
    if expected_error:
        assert result["exit"] == 1 and streams[0] == b"" and expected_error in streams[1], streams
    else:
        assert result["exit"] == 0 and streams == (cp.stdout, cp.stderr), streams
    print(name, "原生单文件搬迁校验通过", flush=True)


def main(cli):
    assert sys.implementation.name == "cpython"
    assert ".".join(map(str, sys.version_info[:3])) == (TESTS / "pinned-python.txt").read_text().strip()
    with tempfile.TemporaryDirectory(prefix="ryupy-sequence-abc-") as tmp:
        root = Path(tmp)
        verify(cli, root, "positive", POSITIVE)
        verify(cli, root, "false-root", FAKE, poison=True,
               expected_error=b"NotImplementedError: native class bases outside the sequence ABC contract")
        verify(cli, root, "mro-hook", HOOK,
               expected_error=b"NotImplementedError: lexical class factory does not support class protocol __mro_entries__")
        verify(cli, root, "late-root", LATE_IMPORT, rejected=True)


if __name__ == "__main__":
    if not __debug__ or sys.platform != "linux" or len(sys.argv) != 2:
        raise SystemExit("用启用断言的 Linux Python 指定本次 Release CLI")
    main(Path(sys.argv[1]).resolve(strict=True))
