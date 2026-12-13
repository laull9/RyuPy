"""隔离素材生成器：从锁定发布包逐字摘取测试类，原包和全项目验收保持独立。"""
import ast
import hashlib
from pathlib import Path
import subprocess
import sys
import tarfile


def run(path, source, lines):
    path.write_bytes(source.encode())
    result = subprocess.run(
        [sys.executable, "-IBS", str(path)], capture_output=True, check=True,
    )
    assert result.stdout.decode().splitlines() == lines and not result.stderr, result
    print(path.name, hashlib.sha256(path.read_bytes()).hexdigest(), *lines)


def main():
    assert sys.flags.isolated and sys.flags.no_site and __debug__
    assert sys.implementation.name == "cpython" and sys.version_info[:3] in ((3, 9, 25), (3, 12, 13))
    archive, root = map(Path, sys.argv[1:])
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == "935dc3b529c262f6cf76e50877d35a4bd3c1de194fd41f47a2b7ae8f19971f30"
    with tarfile.open(archive) as tf:
        path = "attrs-23.2.0/src/attr/_make.py"
        assert tf.getmember(path).isfile()
        source = tf.extractfile(path).read().decode()
    node, = [s for s in ast.parse(source).body if isinstance(s, ast.ClassDef) and s.name == "_CacheHashWrapper"]
    assert (node.lineno, node.end_lineno) == (82, 95)
    raw = ast.get_source_segment(source, node)
    print("class", hashlib.sha256(raw.encode()).hexdigest())
    root.mkdir()
    probe = """
x = Holder(-1)
row = x.__reduce__()
print(type(x) is Holder, Holder.__base__ is int, Holder.__mro__[1] is int)
print(isinstance(x, int), isinstance(x, bool), hash(x), int(x), int.__index__(x))
print(row[0] is type(None), row[0]() is None, len(row[1]), row[1] is x.__reduce__()[1])
over = (31,)
print(x.__reduce__(int, over)[1] is over, Holder.__reduce__(x)[0] is type(None))
"""
    lines = ["True True True", "True False -2 -1 -1", "True True 0 True", "True True"]
    run(root / "locked.py", "\n" * 81 + raw + probe.replace("Holder", node.name), lines)
    plain = "class Holder(int):\n    def __reduce__(thing, f=type(None), args=()):\n        return f, args\n"
    run(root / "renamed.py", plain + probe, lines)
    run(root / "bare.py", "class N(int): pass\nprint(type(N(1)) is N, hash(N(2)))\n", ["True 2"])
    # 以下都是 CPython 合法、有可观察差异的程序；不可静默擦掉类体或当成普通整数。
    changes = {
        "hash": ("class N(int):\n    def __hash__(self): return 7\nprint(hash(N(3)))", "7"),
        "new": ("class N(int):\n    def __new__(cls, x): return 11\nprint(N(3))", "11"),
        "slots": ("class N(int): __slots__ = ()\nprint(hasattr(N(3), '__dict__'))", "False"),
        "index": ("class N(int):\n    def __index__(self): return 8\nprint(N(1).__index__())", "8"),
        "decorated": ("def replace(cls): return int\n@replace\nclass N(int): pass\nprint(N is int)", "True"),
        "default": ("def side(): print(77); return int\n" + plain.replace("type(None)", "side()"), "77"),
        "reversed": (plain.replace("return f, args", "return args, f") + "print(Holder(0).__reduce__()[0])", "()"),
        "shadow_type": ("def type(x): return str\n" + plain + "print(Holder(2).__reduce__()[0] is str)", "True"),
    }
    for name, (body, expected) in changes.items():
        run(root / ("reject_" + name + ".py"), body + "\n", [expected])
    # 同名普通类仍按普通类处理，不是预期编译失败的反例。
    run(root / "shadow.py", "class int: pass\nclass N(int): pass\nprint(isinstance(N(), int), isinstance(3, int))\n", ["True False"])


if __name__ == "__main__":
    main()
