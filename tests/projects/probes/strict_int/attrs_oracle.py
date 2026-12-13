"""CPython 3.9/3.12 整数子类语义对照。参数为锁定源码包、未修改的入口；不写兼容率。"""
import copy
import hashlib
import operator
from pathlib import Path
import pickle
import runpy
import sys
import tarfile
import tempfile

assert sys.flags.isolated and sys.flags.no_site and __debug__
assert sys.implementation.name == "cpython"
assert sys.version_info[:3] in ((3, 9, 25), (3, 12, 13))
archive, entry = map(Path, sys.argv[1:])
assert hashlib.sha256(archive.read_bytes()).hexdigest() == "935dc3b529c262f6cf76e50877d35a4bd3c1de194fd41f47a2b7ae8f19971f30"
assert hashlib.sha256(entry.read_bytes()).hexdigest() == "60d381f0618f73918588f70355992688335a039b2561afbe505f7902ef9411d5"
with tempfile.TemporaryDirectory() as root:
    with tarfile.open(archive) as tf:
        tf.extractall(root, filter="data")
    lib = Path(root) / "attrs-23.2.0/src"
    sys.path.insert(0, str(lib))
    runpy.run_path(str(entry), run_name="__main__")
    import attrs
    from attr import _make
    assert Path(_make.__file__) == lib / "attr/_make.py"
    wrapper = _make._CacheHashWrapper
    assert wrapper.__base__ is int and wrapper.__mro__ == (wrapper, int, object)

    @attrs.define(frozen=True, slots=False, cache_hash=True)
    class Record:
        key: int

    obj = Record(8)
    assert vars(obj)["_attrs_cached_hash"] is None
    normal = hash(obj)
    raw = obj.__hash__()
    assert type(normal) is int and type(raw) is wrapper and normal == raw
    assert vars(obj)["_attrs_cached_hash"] is raw and obj.__hash__() is raw
    assert raw.__reduce__() == (type(None), ())
    def roundtrip(x):
        return pickle.loads(pickle.dumps(x))
    for copier in (copy.copy, copy.deepcopy, roundtrip):
        assert copier(raw) is None
        other = copier(obj)
        cached = vars(other)["_attrs_cached_hash"]
        assert cached is (raw if copier is copy.copy else None)
        assert hash(other) == normal
        assert (other.__hash__() is raw) == (copier is copy.copy)
        print(copier.__name__, "保留" if cached is raw else "清空")

    log = []
    class Independent(int):
        def __int__(self):
            log.append("int")
            return 6
        def __hash__(self):
            log.append("hash")
            return -7
        def __index__(self):
            log.append("index")
            return 7

    src = Independent(3)
    assert wrapper(src) == 6 and log == ["int"]
    log.clear()
    assert wrapper("100", src) == 9 and not log
    assert hash(src) == -7 and log == ["hash"]
    log.clear()
    class Host:
        def __hash__(self):
            return value
    for cls in (wrapper, Independent):
        for n in (0, 1, -1, -(2**63), 2**61 + 3, 2**63 - 1, 2**63 + 3, -(2**90)):
            value = cls(n)
            assert type(value) is cls and isinstance(value, int) and not isinstance(value, bool)
            assert value == n and type(value + 1) is int
            assert int.__index__(value) == n and type(int.__index__(value)) is int
            idx = operator.index(value)
            assert (idx is value) == (sys.version_info[:2] == (3, 9))
            assert idx == n and type(idx) is (cls if sys.version_info[:2] == (3, 9) else int)
            assert Host().__hash__() is value
            expected = hash(n) if n < -(2**63) or n >= 2**63 or n == -1 else n
            assert type(hash(Host())) is int and hash(Host()) == expected and not log
            if cls is wrapper:
                assert cls(value) is not value and int.__new__(cls, value) is not value
                assert hash(value) == hash(n)
                d = {value: 1}
                d[n] = 2
                assert len(d) == 1 and next(iter(d)) is value and d[value] == 2
    print("index", sys.version_info[:3], "same" if idx is value else "exact-int", "slots", log)
