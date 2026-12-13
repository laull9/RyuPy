"""只在 CPython 端归因原包动态代码的形状；不向编译器回传正文或权限。"""
import ast
import collections
import hashlib
import json
from pathlib import Path
import runpy
import sys


def classify(root, entry):
    origin = str(root / "attr/_make.py")
    scripts, events, lines, params = [], [], collections.Counter(), []
    marker = None

    def observe(frame, event, arg):
        nonlocal marker
        if frame.f_code.co_filename != origin:
            return
        if event == "call" and frame.f_code.co_name == "_compile_and_eval":
            assert marker is None
            marker = frame
            caller = frame.f_back
            while caller.f_code.co_name != "<module>":
                caller = caller.f_back
            value = frame.f_locals
            scripts.append((caller.f_code.co_filename == str(entry),
                            value["script"], value["locs"] is None))
        elif event == "return" and frame is marker:
            marker = None
        elif event == "call" and frame.f_code.co_name == "_make_hash":
            params.append(frame.f_locals["cache_hash"])
        elif event == "line":
            lines[frame.f_lineno] += 1
        return observe

    def audit(event, args):
        if marker is not None and event in {"compile", "exec"}:
            if event == "compile":
                source = args[0]
                if isinstance(source, bytes):
                    source = source.decode()
                assert source == scripts[-1][1]
            events.append(event)

    sys.path.insert(0, str(root))
    sys.addaudithook(audit)
    sys.settrace(observe)
    try:
        runpy.run_path(str(entry), run_name="__main__")
    finally:
        sys.settrace(None)
    assert Path(sys.modules["attr._make"].__file__).resolve() == Path(origin)
    assert events == ["compile", "exec"] * 73
    assert lines[317] == lines[318] == 73 and lines[94] == 1 and not lines[95]
    assert lines[803] == int(sys.version_info[:2] >= (3, 10))
    assert lines[2793] > 0 and not lines[1763] and params == [False] * 16
    rows = []
    for at_entry, script, shared in scripts:
        node, = ast.parse(script).body
        if isinstance(node, ast.ClassDef):
            base, = node.bases
            assert isinstance(base, ast.Name) and base.id == "tuple" and shared
            shape = "tuple"
        else:
            assert isinstance(node, ast.FunctionDef) and not shared
            shape = node.name
        rows.append((at_entry, shape, hashlib.sha256(script.encode()).hexdigest()))
    assert collections.Counter(shape for _, shape, _ in rows) == {
        "tuple": 17, "__eq__": 18, "__init__": 16, "__hash__": 16, "__repr__": 6,
    }
    assert [name for at_entry, name, _ in rows if at_entry] == [
        "tuple", "__repr__", "__eq__", "__init__",
    ]
    return rows


if __name__ == "__main__":
    assert __debug__ and sys.flags.no_site and sys.flags.dont_write_bytecode
    assert sys.implementation.name == "cpython" and sys.version_info[:3] in ((3, 9, 25), (3, 12, 13))
    src, sample, log = map(Path, sys.argv[1:])
    log.write_text(json.dumps(classify(src.resolve(), sample.resolve())))
