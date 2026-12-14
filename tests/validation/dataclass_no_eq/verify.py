"""Isolated laboratory gate. Use two fresh target dirs, no RYUPY_RUNTIME_DIR."""
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CASES = {
    "legacy": "from dataclasses import dataclass\n\n\n@dataclass\nclass Mutable:\n    n: int\n\n\n@dataclass(frozen=True)\nclass Value:\n    n: int\n\n\nprint(Mutable(4) == Mutable(4), Mutable.__hash__ is None, len({Value(5), Value(5)}))\n",
    "dctest": "from dataclasses import dataclass, FrozenInstanceError\n\n\n@dataclass(eq=False)\nclass Item:\n    n: int\n\n\n@dataclass(frozen=True, eq=False)\nclass Frozen:\n    n: int\n\n\n@dataclass(eq=False, frozen=False)\nclass Unhashed:\n    n: int\n    __hash__ = None\n\n\n@dataclass(eq=False, frozen=True)\nclass Same:\n    n: int\n\n    def __eq__(self, other):\n        return self.n == other.n\n\n\n@dataclass(eq=False)\nclass Parity:\n    n: int\n\n    def __eq__(self, other):\n        return self.n % 2 == other.n % 2\n\n    def __hash__(self):\n        return self.n % 2 + 5\n\n\na, b = Item(2), Item(2)\nd = {a: 10, b: 11}\na.n = 3\nprint('mutable', a == b, len(d), d[a], d[b], len({a, b}), repr(a))\nf, g = Frozen(5), Frozen(5)\nprint('frozen', f == g, len({f, g}), {f: 9}[f], repr(f))\ntry:\n    f.n = 7\nexcept FrozenInstanceError:\n    print('blocked', f.n)\nprint('explicit', Unhashed.__hash__ is None)\ntry:\n    hash(Unhashed(1))\nexcept TypeError as exc:\n    print(str(exc))\nprint('implicit', Same.__hash__ is None, Same(4) == Same(4))\ntry:\n    hash(Same(4))\nexcept TypeError as exc:\n    print(str(exc))\nx, y = Parity(4), Parity(8)\nprint('own', x == y, hash(x), len({x, y}), {x: 12}[y])\n\n\n@dataclass\nclass Default:\n    n: int\n\n\n@dataclass(frozen=True)\nclass Value:\n    n: int\n\n\nprint('legacy', Default(1) == Default(1), Default.__hash__ is None,\n      Value(5) == Value(5), len({Value(5), Value(5)}))\n",
    "dcbase": "from dataclasses import dataclass\n\n\nclass Base:\n    def __eq__(self, other):\n        return self.n == other.n\n\n    def __hash__(self):\n        return 7\n\n\n@dataclass(eq=False)\nclass Child(Base):\n    n: int\n\n\n@dataclass(eq=False, frozen=True)\nclass Seal(Base):\n    n: int\n\n\ndef distinct(self, other):\n    return self is other\n\n\ndef new_hash(self):\n    return 8\n\n\nu, v, m, n = Child(1), Child(1), Seal(2), Seal(2)\nprint('inherited', Child.__eq__ is Base.__eq__, Child.__hash__ is Base.__hash__,\n      Seal.__eq__ is Base.__eq__, Seal.__hash__ is Base.__hash__)\nprint('before', u == v, m == n, hash(u), hash(m), len({u, v, m, n}))\nBase.__eq__ = distinct\nBase.__hash__ = new_hash\nprint('rebound', Child.__eq__ is distinct, Child.__hash__ is new_hash,\n      Seal.__eq__ is distinct, Seal.__hash__ is new_hash)\nprint('after', u == v, m == n, hash(u), hash(m), len({u, v, m, n}))\nBase.__hash__ = None\nprint('none', Child.__hash__ is None, Seal.__hash__ is None)\ntry:\n    hash(u)\nexcept TypeError as exc:\n    print(str(exc))\ntry:\n    hash(m)\nexcept TypeError as exc:\n    print(str(exc))\n",
    "dcidentity": "from dataclasses import dataclass\n\n\ndef equal(self, other):\n    return self is other\n\n\ndef hashed(self):\n    return 37\n\n\nclass Parent:\n    __eq__ = equal\n    __hash__ = hashed\n\n\n@dataclass(eq=False)\nclass Plain:\n    n: int\n\n\n@dataclass(eq=False, frozen=True)\nclass Frozen:\n    n: int\n\n\n@dataclass(eq=False)\nclass Child(Parent):\n    n: int\n\n\n@dataclass(eq=False, frozen=True)\nclass Own:\n    n: int\n    __eq__ = equal\n    __hash__ = hashed\n\n\nfor cls in (Plain, Frozen, Child, Own):\n    print(cls.__name__, '__eq__' in cls.__dict__, '__hash__' in cls.__dict__)\nprint(Plain.__eq__ is object.__eq__, Frozen.__eq__ is object.__eq__,\n      Plain.__hash__ is object.__hash__, Frozen.__hash__ is object.__hash__)\nprint(Child.__eq__ is equal, Own.__eq__ is equal, Child.__hash__ is hashed, Own.__hash__ is hashed)\n",
    "dcneg": "from dataclasses import dataclass\n\n\n@dataclass(eq=False, unsafe_hash=True)\nclass Unsafe:\n    n: int\n\n\n@dataclass(frozen=True, eq=False, unsafe_hash=True)\nclass FrozenUnsafe:\n    n: int\n\n\nfor cls in (Unsafe, FrozenUnsafe):\n    print(cls.__name__, cls(4) == cls(4), hash(cls(4)) == hash((4,)))\ntry:\n    @dataclass(eq=False, unsafe_hash=True)\n    class Conflict:\n        n: int\n\n        def __hash__(self):\n            return 22\nexcept TypeError as exc:\n    print(str(exc))\n"
}
EXPECTED = {
    "legacy": "True True 1\n",
    "dctest": "mutable False 2 10 11 2 Item(n=3)\nfrozen False 2 9 Frozen(n=5)\nblocked 5\nexplicit True\nunhashable type: 'Unhashed'\nimplicit True True\nunhashable type: 'Same'\nown True 5 1 12\nlegacy True True True 1\n",
    "dcbase": "inherited True True True True\nbefore True True 7 7 2\nrebound True True True True\nafter False False 8 8 4\nnone True True\nunhashable type: 'Child'\nunhashable type: 'Seal'\n",
    "dcidentity": "Plain False False\nFrozen False False\nChild False False\nOwn True True\nTrue True True True\nTrue True True True\n",
    "dcneg": "Unsafe False True\nFrozenUnsafe False True\nCannot overwrite attribute __hash__ in class Conflict\n"
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(path, argv, env=None):
    path.mkdir()
    (path / 'argv.json').write_text(json.dumps(list(map(str, argv))))
    p = subprocess.run(argv, env=env, cwd=path, capture_output=True, timeout=60)
    (path / 'exit').write_text(str(p.returncode))
    (path / 'stdout').write_bytes(p.stdout)
    (path / 'stderr').write_bytes(p.stderr)
    return p


def clean(trace):
    return (trace.count(b'execve(') == 1 and b'execveat(' not in trace
            and not re.search(rb'libpython|ryupy\.cpython|cpython-provider\.json|\.py[coz]?"', trace, re.I))


def main():
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _, out, cp9, cp12, *clis = sys.argv
    assert len(clis) in (0, 2)
    assert clean(b'execve("/usr/bin/dotnet")')
    assert not any(clean(b'execve("dotnet") ' + x) for x in (
        b'execve("other")', b'execveat(', b'LIBPYTHON', b'.py"', b'.pyc"', b'RyuPy.CPython.dll'))
    out = Path(out).resolve()
    out.mkdir()
    failed = []
    tools = {}
    for tag, cli in zip(('stock','candidate'), clis):
        exe = Path(cli).resolve(strict=True)
        lib, = exe.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        tools[tag] = {'path': str(exe), 'compiler': sha(exe), 'embedded': sha(lib)}
    (out / 'tools.json').write_text(json.dumps(tools))
    if clis:
        assert tools['stock']['embedded'] != tools['candidate']['embedded']
    for key, code in CASES.items():
        folder = out / key
        folder.mkdir()
        (folder / 'input.sha256').write_text(hashlib.sha256(code.encode()).hexdigest())
        with tempfile.TemporaryDirectory() as w:
            src = Path(w) / 'entry.py'
            src.write_text(code)
            for cp, v in [(cp9,'3.9.25'),(cp12,'3.12.13')]:
                assert subprocess.check_output([cp, '-IBS', '-c', 'import platform; print(platform.python_version())']).strip() == v.encode()
                p = run(folder / v, [cp, '-IBS', src])
                assert (p.returncode, p.stdout, p.stderr) == (0, EXPECTED[key].encode(), b'')
            for tag, cli in zip(('stock','candidate'), clis):
                target = Path(w) / tag
                argv = [Path(cli).resolve(strict=True), '--native', 'build', src, '--diagnostic-stages', '-o', target]
                p = run(folder / tag, argv)
                (folder / tag / 'binding.json').write_text(json.dumps(tools[tag]))
                if key == 'dcneg' or (tag == 'stock' and key != 'legacy'):
                    # marker-site HIR rejection, not another missing feature
                    line = next(i for i, s in enumerate(code.splitlines(), 1) if s.startswith('@dataclass('))
                    if not (p.returncode == 1 and b'[E0100]' in p.stderr and b'dataclass ' in p.stderr
                            and f'entry.py:{line}:2'.encode() in p.stderr and b'@dataclass(eq=False' in p.stderr):
                        failed.append((key, tag, 'negative diagnostic'))
                    continue
                if p.returncode:
                    failed.append((key, tag, 'compile'))
                    continue
                assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                               x.name in ('RyuPy.CPython.dll', 'cpython-provider.json') or
                               x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in target.rglob('*'))
                plan, = target.rglob('entry.source-plan.json')
                shutil.copyfile(plan, folder / tag / 'plan.json')
                mods = json.loads(plan.read_bytes())['modules']
                assert mods['__main__']['provider'] == 'user_source'
                assert Path(mods['__main__']['source']).resolve(strict=True) == src
                assert mods['dataclasses']['provider'] == 'csharp_runtime'
                assert all(v['provider'] in ('user_source','csharp_runtime') for v in mods.values())
                assert src.read_text() == code
                app = folder / tag / '移 动'
                shutil.copytree(target, app)
        for tag in tools:
            app = folder / tag / '移 动'
            if not app.exists():
                continue
            assert not src.exists()
            dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
            dll = app / 'internal/entry.dll'
            runtime = dll.with_name('RyuPy.Runtime.dll')
            (folder / tag / 'dotnet.json').write_text(json.dumps([sha(dll), sha(runtime)]))
            env = dict(PATH='/missing', DOTNET_ROOT=str(dotnet.parent), HOME=str(folder),
                       PYTHONPATH='/missing', PYTHONHOME='/missing', LC_ALL='C.UTF-8')
            assert sha(runtime) == tools[tag]['embedded']
            trace = folder / tag / 'trace.txt'
            for arm, cmd in [('plain', [dotnet, dll]),
                             ('traced', [shutil.which('strace'), '-f', '-s', '4096', '-e', 'trace=%file,execve,execveat',
                                         '-o', trace, '--', dotnet, dll])]:
                p = run(folder / tag / arm, cmd, env)
                if (p.returncode, p.stdout, p.stderr) != (0, EXPECTED[key].encode(), b''):
                    failed.append((key, tag, arm, 'runtime'))
            if not clean(trace.read_bytes()):
                failed.append((key, tag, 'traced', 'provider or process drift'))
    print('Dual CP only' if not clis else 'JIT parity diagnostics', failed)
    assert not failed


if __name__ == '__main__':
    main()
