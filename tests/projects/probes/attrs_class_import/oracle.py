"""从已核验 attrs 源码摘录真实条件分支。仅 CP 对照可以导入原包。"""
import abc
import ast
from hashlib import sha256
from pathlib import Path
import sys
import tarfile
import tempfile

assert __debug__ and sys.flags.isolated and sys.flags.no_site
assert sys.implementation.name == "cpython" and sys.version_info[:3] in ((3, 9, 25), (3, 12, 13))
archive, output = map(Path, sys.argv[1:])
assert sha256(archive.read_bytes()).hexdigest() == "935dc3b529c262f6cf76e50877d35a4bd3c1de194fd41f47a2b7ae8f19971f30"
with tempfile.TemporaryDirectory() as root:
    with tarfile.open(archive) as tf:
        tf.extractall(root, filter="data")
    lib = Path(root) / "attrs-23.2.0/src"
    sys.path.insert(0, str(lib))
    from attr import _make, _compat

    assert Path(_make.__file__) == lib / "attr/_make.py"
    assert Path(_compat.__file__) == lib / "attr/_compat.py"
    source = Path(_make.__file__).read_text().splitlines(keepends=True)
    check = Path(_compat.__file__).read_text().splitlines(keepends=True)[14]
    assert check.strip() == "PY310 = sys.version_info[:2] >= (3, 10)"
    cls, = [s for s in ast.parse("".join(source)).body if isinstance(s, ast.ClassDef) and s.name == "_ClassBuilder"]
    branch, = [s for s in cls.body if isinstance(s, ast.If) and s.lineno == 802]
    statement = branch.body[0]
    assert isinstance(statement, ast.Import) and statement.names[0].name == "abc"
    assert (cls.lineno, statement.lineno, statement.col_offset, statement.end_lineno,
            statement.end_col_offset, branch.end_lineno) == (681, 803, 8, 803, 18, 829)
    lines = ["\n"] * branch.end_lineno
    lines[0] = "import sys\n"
    lines[14] = check
    lines[680] = source[680]
    lines[801:] = source[801:branch.end_lineno]
    body = "".join(lines)
    output.write_bytes((body + 'print(PY310, hasattr(_ClassBuilder, "abc"))\n').encode())
    assert not hasattr(_make, "abc")
    builder = _make._ClassBuilder
    selected = sys.version_info[:2] >= (3, 10)
    assert _compat.PY310 is selected
    assert ("abc" in vars(builder)) is selected
    if selected:
        assert builder.abc is abc is sys.modules["abc"]
    assert builder.build_class.__code__.co_firstlineno == (805 if selected else 820)

    print(sys.version_info[:3], "selected", selected, "method", builder.build_class.__code__.co_firstlineno,
          "binding", "abc" in vars(builder), "module", abc.__spec__.origin)
    print("branch", sha256("".join(lines[801:]).encode()).hexdigest(), "excerpt", sha256(output.read_bytes()).hexdigest())
