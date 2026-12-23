"""真实 CPython 正反例；每个版本在退出即丢弃的进程内测试实例字段和注册表。"""
import codecs
import io
import sys

if not __debug__ or sys.implementation.name != "cpython" or sys.version_info[:3] not in ((3, 9, 25), (3, 12, 13)):
    raise ValueError(sys.version)


def expected(callback):
    try:
        callback()
    except Exception as err:
        print(f"{type(err).__name__}:{err}")
        return
    raise ValueError("required exception")


k = codecs.lookup("utf-8")
assert isinstance(k, tuple) and type(k) is codecs.CodecInfo and issubclass(type(k), tuple)
assert not isinstance(tuple(k), codecs.CodecInfo)
assert repr(k).startswith("<codecs.CodecInfo object for encoding utf-8 at 0x")
assert k[-1] is k.streamwriter and k._is_text_encoding
print(f"{type(k).__module__}.{type(k).__name__} {len(k)} {k.name}")
copy = codecs.CodecInfo(k[0], k[1])
assert len(copy) == 4 and copy[2] is copy[3] is copy.name is None
alias = codecs.lookup("utf8")
assert alias is not k and alias == k and hash(alias) == hash(k)
seen = []
for label in ("utf-8", "UTF 8", "utf_8", "u8", "utf", "utf8", "utf8_ucs2", "utf8.ucs2",
              "utf8_ucs4", "cp65001", "utf八8"):
    other = codecs.lookup(label)
    assert other == k and codecs.lookup("!!" + label + "!!!") is other
    seen.append(other)
    print(f"{label}:{next(i for i, item in enumerate(seen) if item is other)}:{other.name}")
assert codecs.lookup("utf8.ucs2") is not codecs.lookup("utf8_ucs2")
for i, name in enumerate(("encode", "decode", "streamreader", "streamwriter",
                          "incrementalencoder", "incrementaldecoder")):
    slot = getattr(k, name)
    assert slot is getattr(alias, name) and (i >= 4 or slot is k[i]) and callable(slot)
    print(f"{name}:{slot.__module__}.{slot.__name__}")
assert k.count(k[0]) == 1 and k.index(k[1]) == 1
assert type(k[:]) is tuple and k[:] == k


def assign():
    k[0] = None


expected(assign)
saved = k.encode
data, count = saved("𝄞字")
text, consumed = k.decode(input=data, errors="strict")
print(f"{data.hex().upper()}:{count}:{text}:{consumed}")
assert (data, count) == k.encode("𝄞字")
d, e = k.incrementaldecoder(), k.incrementalencoder()
assert type(d) is k.incrementaldecoder and not isinstance(d, k.incrementalencoder)
assert e.encode("𝄞字", True) == data and e.getstate() == 0
assert d.decode(b"\xe4") == ""
state = d.getstate()
expected(lambda: d.decode(b"A", True))
assert state == d.getstate()
d.reset()
d.setstate(state)
print(f"{state[0].hex().upper()}:{state[1]}:{d.decode(bytes([184, 173]), True)}")
stream = io.BytesIO()
r, w = k[2](stream), k[3](stream)
assert r.stream is w.stream is stream and type(r) is k.streamreader and type(w) is k.streamwriter
w.write("𝄞字")
r.seek(0)
print(f"{stream.getvalue().hex().upper()}:{r.read(1)}:{r.read()}")
k.name = "changed"
assert codecs.lookup("utf_8").name == "changed" and alias.name == "utf-8"
k.encode = "shadow"
assert k[0] is saved and k.encode == "shadow" and saved("𝄞字") == (data, count)
del k.encode
expected(lambda: k.encode)
assert k[0] is saved
k.__dict__["encode"] = saved
assert k.encode is saved
k.name = "utf-8"
expected(lambda: saved(b"A"))
expected(lambda: saved(None))
expected(lambda: saved())
expected(lambda: saved("x", 3))
expected(lambda: k[1](data, 3))
expected(lambda: k[1]())
expected(lambda: saved("x", errors="strict"))
expected(lambda: k[1]("x"))
expected(lambda: k[1](b"\xe4"))
expected(lambda: codecs.lookup("a\0"))
expected(lambda: codecs.lookup("𐐀\ud800"))
expected(lambda: codecs.lookup(None))
# 与原型未支持分开：CPython 对这些调用不是统一返回空值或 NotImplementedError。
for absent in ("utf.8", "custom"):
    try:
        codecs.lookup(absent)
    except LookupError:
        continue
    raise ValueError(absent)
for present in ("ascii", "latin-1", "utf-8-sig"):
    assert codecs.lookup(present).name
assert saved("A", "ignore") == (b"A", 1)
assert r.read(1, -1, True) == ""
