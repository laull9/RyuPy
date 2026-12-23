"""保留 registry_protocol.py.pending 原件；本切对三个真正支持的标准编码做公开对象/错误/状态差分。"""
import codecs
import io

def expect(error, callback):
    try:
        callback()
    except error as exc:
        print(type(exc).__name__, ascii(str(exc)))
        return exc
    raise AssertionError("expected error")

for key, alias, canonical, text in (
    ("utf-8", "utf8", "utf-8", "𝄞字"),
    ("ascii", "646", "ascii", "abc"),
    ("latin-1", "iso8859-1", "iso8859-1", "Æß"),
):
    codec = codecs.lookup(key)
    other = codecs.lookup(alias)
    assert type(codec) is codecs.CodecInfo and isinstance(codec, tuple) and len(codec) == 4
    assert codec.name == canonical and codec._is_text_encoding
    assert codecs.lookup("!!" + key.upper().replace("-", " / ") + "!!") is codec
    assert other is not codec and codec == other and hash(codec) == hash(other)
    for i, field in enumerate(("encode", "decode", "streamreader", "streamwriter")):
        assert codec[i] is getattr(codec, field) is other[i] and callable(codec[i])
    assert codec.incrementalencoder is other.incrementalencoder and codec.incrementaldecoder is other.incrementaldecoder
    encoded = text.encode(key)
    assert codec.encode(text) == (encoded, len(text))
    assert codec.decode(encoded) == (text, len(encoded))
    assert codecs.encode(text,key) == encoded and codecs.decode(encoded,key) == text
    encoder = codec.incrementalencoder()
    decoder = codec.incrementaldecoder()
    assert type(encoder) is codec.incrementalencoder and type(decoder) is codec.incrementaldecoder
    assert encoder.getstate() == 0 and decoder.getstate() == (b"", 0)
    assert encoder.encode(text, True) == encoded
    prefix = decoder.decode(encoded[:1])
    state = decoder.getstate()
    if key == "utf-8":
        assert state == (encoded[:1], 0)
    decoder.reset()
    assert decoder.getstate() == (b"", 0)
    decoder.setstate(state)
    assert prefix + decoder.decode(encoded[1:], True) == text
    assert decoder.getstate() == (b"", 0)
    buf = io.BytesIO()
    writer = codec.streamwriter(buf)
    reader = codec.streamreader(buf)
    assert writer.stream is reader.stream is buf
    assert type(writer) is codec.streamwriter and type(reader) is codec.streamreader
    writer.write(text)
    assert buf.getvalue() == encoded
    reader.seek(0)
    assert reader.read(1) + reader.read() == text
    print(key, canonical, text, encoded.hex(), len(text), state)
    err = expect(UnicodeEncodeError, lambda: codec.encode("x\ud800"))
    print("encode fields", err.encoding, ascii(err.object), err.start, err.end, err.reason)
    assert codec.encode("x\ud800", "replace") == (b"x?", 2)
    assert codec.encode("x\ud800", "ignore") == (b"x", 2)
    saved = codec.encode
    codec.name = "changed"
    codec.encode = "shadow"
    assert codecs.lookup(key).name == "changed" and other.name == canonical
    assert codec[0] is saved and codec.encode == "shadow" and codecs.encode(text,key) == encoded
    del codec.encode
    try:
        codec.encode
    except AttributeError:
        print("mutable fields", codec[0] is saved, codec.__dict__ is codec.__dict__)
    else:
        raise AssertionError("deleted field survived")
    codec.__dict__["encode"] = saved
    codec.name = canonical
    manual = codecs.CodecInfo(saved, codec.decode)
    assert len(manual) == 4 and manual[:2] == codec[:2] and manual.streamreader is manual.streamwriter is manual.name is None

for key, bad in (("utf-8", b"\xe4"), ("utf-8", b"\xed\xa0\x80"), ("ascii", b"A\x80\xffB")):
    codec = codecs.lookup(key)
    err = expect(UnicodeDecodeError, lambda: codec.decode(bad))
    print("decode fields", err.encoding, err.object.hex(), err.start, err.end, err.reason)
    print("replace", ascii(codec.decode(bad, "replace")[0]), "ignore", ascii(codec.decode(bad, "ignore")[0]))

d = codecs.lookup("utf8").incrementaldecoder()
assert d.decode(b"\xe4") == ""
old = d.getstate()
expect(UnicodeDecodeError, lambda: d.decode(b"A", True))
assert d.getstate() == old
print("recovered", d.decode(b"\xb8\xad", True))

for label in ("utf-8", "UTF 8", "utf_8", "u8", "utf", "utf8", "utf8_ucs2", "utf8.ucs2",
              "utf8_ucs4", "cp65001", "utf八8"):
    codec = codecs.lookup(label)
    assert codec.name == "utf-8" and codecs.lookup("!!" + label + "!!!") is codec
assert codecs.lookup("utf8.ucs2") is not codecs.lookup("utf8_ucs2")
assert codecs.lookup("iso8859.1") is not codecs.lookup("iso8859_1")
assert codecs.lookup("iso8859.1") == codecs.lookup("iso8859_1")
class Key(str):
    def lower(self):
        raise RuntimeError("not called")
    def __str__(self):
        raise RuntimeError("not called")
assert codecs.lookup(Key("utf🚀8")) is codecs.lookup("utf-8")
for absent in ("!!!", "utf.8", "x🚀y", "Example / Unregistered+42"):
    expect(LookupError, lambda: codecs.lookup(absent))
expect(TypeError, lambda: codecs.lookup(encoding="utf8"))
expect(TypeError, lambda: codecs.lookup(None))
expect(TypeError, lambda: codecs.lookup(b"UTF-8"))
expect(ValueError, lambda: codecs.lookup("x\0"))
expect(UnicodeEncodeError, lambda: codecs.lookup("\0𐐀\ud800\udc00"))
print("registry complete", True)
