"""仅观察当前包内的真实顶层 import 指令，不替换 loader 或导入函数。"""
import ast
import dis
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import types

assert __debug__ and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
assert sys.version_info[:3] in ((3, 9, 25), (3, 12, 13))
entry, package = (Path(s).resolve(strict=True) for s in sys.argv[1:])
root = package.name
assert root not in sys.modules and not sys.gettrace() and not sys.getprofile()
sys.path.insert(0, str(package.parent))
sources = {p: p.read_bytes() for p in package.rglob("*.py")}
statements = {}
for path, raw in sources.items():
    for stmt in ast.parse(raw).body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            assert (str(path), stmt.lineno) not in statements
            statements[str(path), stmt.lineno] = stmt

events, nested, loaded, done, opcodes, pending = [], [], [], {}, {}, {}
publications, bindings, partial = {}, [], []


def owner(name):
    obj = sys.modules[name]
    assert type(obj) is types.ModuleType and obj.__spec__.name == name
    assert obj.__file__ == obj.__spec__.origin == obj.__spec__.loader.get_filename(name)
    assert Path(obj.__file__) in sources
    return obj


def trace(frame, event, arg):
    code = frame.f_code
    d = frame.f_globals
    if event == "call":
        if code.co_name != "<module>" or Path(code.co_filename) not in sources:
            return
        name = d["__name__"]
        m = owner(name)
        assert vars(m) is d and m.__spec__._initializing and name not in loaded
        loaded.append(name)
        opcodes[code] = {i.offset: (i.opname, i.argval) for i in dis.get_instructions(code)}
        frame.f_trace_lines = False
        frame.f_trace_opcodes = True
        return trace
    name = d["__name__"]
    if event == "return":
        done[name] = id(owner(name))
    if event != "opcode":
        return trace
    if name in pending:
        line, target, key, bound, previous, position = pending.pop(name)
        value = d[bound]
        assert value is vars(owner(target))[key] and tuple(d).index(bound) == position
        if previous.startswith("module:"):
            assert isinstance(value, type)
        bindings.append([name, line, target, key, bound, position, previous])
        publications[name, bound] = (target, key, id(value))
    op, key = opcodes[code][frame.f_lasti]
    line = frame.f_lineno
    stmt = statements.get((code.co_filename, line))
    if not stmt:
        if op == "IMPORT_NAME":
            nested.append([name, line, key])
        return trace
    level = getattr(stmt, "level", 0)
    if level:
        assert level == 1
        target = root + ("." + stmt.module if stmt.module else "")
    if op == "IMPORT_NAME":
        if not level:
            events.append([name, line, key, "absolute"])
        else:
            assert key == (stmt.module or "")
            if target not in sys.modules:
                state = "cold"
            elif owner(target).__spec__._initializing:
                state = "initializing"
                assert target == root and name not in done and name.split(".")[-1] not in vars(owner(root))
                for a in stmt.names:
                    src, slot, token = publications[root, a.name]
                    parent = vars(owner(root))
                    assert id(owner(src)) == done[src] and id(parent[a.name]) == token
                    assert parent[a.name] is vars(owner(src))[slot]
                    partial.append([name, line, src, slot, a.name, tuple(parent).index(a.name), len(parent)])
            else:
                state = "warm"
                assert id(owner(target)) == done[target]
            events.append([name, line, target, state])
    if level and op == "STORE_NAME":
        alias, = (a for a in stmt.names if (a.asname or a.name) == key)
        prior = "new"
        if key in d:
            if d[key] is vars(owner(target))[alias.name]:
                prior = "same"
            else:
                assert type(d[key]) is types.ModuleType and d[key] is owner(target)
                prior = "module:" + target
        pos = tuple(d).index(key) if key in d else len(d)
        pending[name] = (line, target, alias.name, key, prior, pos)
    return trace


out, err = io.StringIO(), io.StringIO()
with redirect_stdout(out), redirect_stderr(err):
    sys._getframe().f_trace_opcodes = True
    sys.settrace(trace)
    try:
        exec(compile(entry.read_bytes(), str(entry), "exec"),
             {"__name__": "__main__", "__file__": str(entry)})
    finally:
        sys.settrace(None)
assert not err.getvalue() and not pending and set(loaded) == set(done)
assert all(id(owner(n)) == i and not owner(n).__spec__._initializing for n, i in done.items())
print(json.dumps(dict(output=out.getvalue(), nested=nested, events=events, bindings=bindings, partial=partial,
                      loaded={n: sha256(sources[Path(owner(n).__file__)]).hexdigest() for n in loaded})))
