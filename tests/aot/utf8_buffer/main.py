"""UTF-8 文本/二进制双视图：验证共享游标、生命周期、绑定方法和异常恢复。"""
from io import BytesIO, TextIOWrapper, IOBase, TextIOBase

def roundtrip(nl, line, through):
    raw = BytesIO()
    w = TextIOWrapper(raw, encoding="utf-8", newline=nl, line_buffering=line, write_through=through)
    print(type(w) is TextIOWrapper, w.buffer is raw, w.write.__self__ is w, isinstance(w, IOBase), isinstance(w, TextIOBase))
    print(w.encoding, w.errors, w.line_buffering, w.write_through, w.write("甲😀"), raw.tell())
    print(w.write("\nx\r"), raw.tell(), w.tell(), raw.getvalue())
    w.seek(0)
    print(repr(w.read(1)), raw.tell(), repr(w.read(1)), repr(w.read()), repr(w.newlines))
    print(w.detach() is raw, w.buffer is None, raw.closed)
    for method in (w.flush, w.close, w.detach, w.read):
        try: method()
        except ValueError as e: print(str(e))
    print(raw.write(b"!"), raw.getvalue())

roundtrip(None, False, False)
roundtrip("\r\n", True, False)
roundtrip("", False, True)

# UTF-8 码点和通用换行在 8192 字节块界上分段。
for payload in (b"a" * 8191 + "😀".encode() + b"\r\n!", b"a" * 8191 + b"\r\nx\ry\n"):
    b = BytesIO(payload)
    s = TextIOWrapper(b, encoding="utf-8")
    print(len(s.read(8191)), b.tell(), repr(s.read(1)), repr(s.read()), repr(s.newlines))
    s.seek(0)
    print(repr(s.newlines), s.write("!"), b.tell(), s.read(0), b.tell())
    s.close()
    print(b.closed, s.closed, s.buffer is b, s.close())
    try: s.write(42)
    except TypeError as err: print(str(err))

b = BytesIO(b"\xff")
w = TextIOWrapper(b, encoding="utf-8")
try: w.read()
except UnicodeDecodeError as err: print(str(err), b.tell())
try: w.write("\ud800")
except UnicodeEncodeError as err: print(str(err), b.tell())
b.close()
print(w.closed, w.close())
try: TextIOWrapper(b, encoding="utf-8")
except ValueError as err: print(str(err))

# 失败的增量解码不能提交尾字节。有限读到 EOF 的错误可重复；直接 read-all 没有先前尾字节。
for bad in (b"\xc2", b"\xe0\x80", b"\xe2\x82", b"\xed\xa0", b"\xf4\x90", b"\xf0\x9f\x98"):
    for pad in (0, 8190, 8191):
        raw = BytesIO(b"x" * pad + bad)
        w = TextIOWrapper(raw, encoding="utf-8")
        for size in (pad + 1, -1):
            try: print("ok", len(w.read(size)), raw.tell())
            except UnicodeDecodeError as err: print("bad", str(err), raw.tell())
        print(w.detach() is raw)
