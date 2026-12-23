"""Test-only source ownership -> static layout call sites. Does not generate method bodies."""
import ast
import hashlib
import json
from pathlib import Path


def check(b):
    if not b:
        raise ValueError("unsupported source shape")


def ident(s):
    return s.isascii() and s.isidentifier() and not s.startswith("__")


def doc(n):
    return isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and type(n.value.value) is str


def strings(n):
    check(all(isinstance(e, ast.Constant) and type(e.value) is str for e in n.elts))
    return tuple(e.value for e in n.elts)


def freeze(data):
    body = ast.parse(data).body
    starts = [0]
    for line in data.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    if body and doc(body[0]):
        body = body[1:]
    check(body and isinstance(body[0], ast.ImportFrom))
    imp = body[0]
    check(imp.level == 0 and imp.module == "collections.abc" and len(imp.names) == 1)
    item = imp.names[0]
    check(item.name == "Mapping")
    root = item.asname or item.name
    check(ident(root))
    body = body[1:]
    public = None
    if body and isinstance(body[0], ast.Assign):
        stmt = body[0]
        check(len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) and
              stmt.targets[0].id == "__all__" and isinstance(stmt.value, ast.List))
        public = strings(stmt.value)
        body = body[1:]
    check(0 < len(body) <= 64)
    names = {root: (-1, 0)}
    result = []
    for i, cls in enumerate(body):
        check(isinstance(cls, ast.ClassDef) and ident(cls.name) and cls.name not in names)
        check(not cls.decorator_list and not cls.type_params and not cls.keywords and len(cls.bases) == 1)
        base = cls.bases[0]
        check(isinstance(base, ast.Name) and base.id in names)
        parent, depth = names[base.id]
        check(depth < 3)
        slots = None
        methods = set()
        for j, n in enumerate(cls.body):
            if j == 0 and doc(n) or isinstance(n, ast.Pass):
                continue
            if isinstance(n, ast.Assign):
                check(slots is None and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                      and n.targets[0].id == "__slots__" and isinstance(n.value, ast.Tuple))
                slots = strings(n.value)
                check(len(slots) <= 2 and len(set(slots)) == len(slots) and all(map(ident, slots)))
                check(not slots or parent == -1)
                continue
            check(isinstance(n, ast.FunctionDef) and not n.decorator_list and not n.type_params)
            check(ident(n.name) or n.name in {"__len__", "__getitem__", "__iter__", "__init__",
                                             "__str__", "__repr__", "__getstate__", "__setstate__"})
            check(n.name not in methods)
            methods.add(n.name)
            a = n.args
            check(not n.returns and not a.defaults and not a.kwonlyargs and not a.vararg and not a.kwarg
                  and not a.posonlyargs and a.args and all(not arg.annotation for arg in a.args))
            for x in ast.walk(n):
                check(not isinstance(x, (ast.Global, ast.Nonlocal, ast.ClassDef)))
                if isinstance(x, ast.Name):
                    check(x.id not in ("__class__", "super"))
        check(not methods.intersection(slots or ()))
        names[cls.name] = (i, depth + 1)
        result.append((starts[cls.lineno - 1] + cls.col_offset,
                       starts[cls.end_lineno - 1] + cls.end_col_offset,
                       cls.name, parent, slots))
    check(public is None or public == tuple(r[2] for r in result))
    return result


def controls():
    head = "from collections.abc import Mapping as Alias\n"
    a = "class A(Alias):\n    __slots__ = ('_z','_a')\n"
    b = "class B(A):\n    __slots__ = ()\n"
    source = head + a + b + "class C(B): pass\n"
    check([r[3] for r in freeze(source.encode())] == [-1, 0, 1])
    bad = [source.replace("collections.abc", other) for other in ("mimic", ".collections.abc")]
    bad += [source.replace("Mapping", "MutableMapping"), head + a + a, source+"class D(C): pass",
            head+b+a, head + a + "class B(A,Alias): pass", head+"@decorate\n"+a, head+"Alias=object\n"+a,
            head+a+"del A\n"+b, head+a+"from other import *\n"+b,
            head+a+"if True:\n    class B(A): pass", head+a+"class B(A, metaclass=Meta): pass",
            head+a+"class B(A): __slots__=('x',)", head+a+"class B(A): __slots__=[]",
            head+a+"class B(A): __slots__=names", head+a+"class B(A): __slots__=(); __slots__=()",
            head+a+"class B(A):\n    def __new__(cls): pass", head+a+"    def f(self, v=side()): pass",
            head+a+"    def f(self):\n        global A\n        A = object",
            head+a+"    def _a(self): pass", head+a.replace("'_a'", "'_z'"),
            head+a.replace("'_a'", "'__dict__'"), head+a.replace("'_a'", "'a.b'")]
    for text in bad:
        try:
            freeze(text.encode())
        except ValueError:
            continue
        raise AssertionError(text)
    return len(bad)


def emit(data, destination):
    check(hashlib.sha256(data).hexdigest() == "42eea4ba93955415ca3941419173a1fb861012e3cbe9de953f22446990b96de1")
    plan = freeze(data)
    check(len(plan) == 11 and sum(p == -1 for _,_,_,p,_ in plan) == 5)
    table, code = [], []
    for i, (start, end, name, parent, slots) in enumerate(plan):
        serial = json.dumps(None if slots is None else ",".join(slots))
        table.append(f'new({start},{end},"{name}",{parent},{serial}),')
        basis = "root" if parent < 0 else f"c{parent}"
        code.append(f"var c{i} = plan.Prepare({i},{start},{end},[{basis}]);")
        if slots is not None:
            args = ",".join(map(json.dumps,slots))
            code.append(f'var d{i} = new PyTuple([{args}]);')
            code.append(f'c{i}.SetAttr("__slots__", d{i});')
        code.append(f"plan.Seal({i}, c{i});")
        code.append(f"Assert.Same({basis}, Assert.Single(c{i}.DirectBasesTuple().Items));")
        if slots is not None:
            code.append(f'Assert.Same(d{i}, c{i}.Attributes["__slots__"]);')
            for key in slots:
                code.append(f'Assert.Same(c{i},Assert.IsType<PyInstanceSlotDescriptor>(c{i}.Attributes["{key}"]).Owner);')
        else:
            code.append(f'Assert.False(c{i}.Attributes.ContainsKey("__slots__"));')
        code.append(f"Assert.Equal({str(slots is None).lower()}, c{i}.HasInstanceDictionary);")
        code.append(f"Assert.NotEmpty(c{i}.AbcAbstractNames!);")
    destination.write_text("""using Xunit;
namespace RyuPy.Runtime.Tests;
public partial class MappingSourceTests
{
    [Fact]
    public void EntireVerifiedFileStorageOnly() => Frame(Code, () =>
    {
        var root = PyAbc.RootType("Mapping");
        var plan = new MappingLayout(Code, [
""" + "\n".join(table) + "\n]);\n" + "\n".join(code) + "\n});\n}\n")
    print("Source plan:", plan, "rejected controls:", controls(), flush=True)
