# 独立于第三方：区分编码本身、关键字绑定及接收对象种类。故意捕获 TypeError 以记录原始原因。
for tag, raw in [("bytes", b"A\xc3\xa9"), ("bytearray", bytearray(b"A\xc3\xa9"))]:
    print(tag, "default", raw.decode())
    print(tag, "pos", raw.decode("utf-8"))
    try:
        print(tag, "keyword", raw.decode(encoding="utf-8"))
    except TypeError as exc:
        print(tag, "keyword-TypeError", str(exc))
    try:
        print(tag, "dynamic", raw.decode(**{"encoding":"utf-8"}))
    except TypeError as exc:
        print(tag, "dynamic-TypeError", str(exc))
    try:
        print(tag, "unknown", raw.decode(encoding="no-such-ryupy-codec"))
    except LookupError:
        print(tag, "unknown-LookupError")
    except TypeError as exc:
        print(tag, "unknown-TypeError", str(exc))
    try:
        print(tag, "bad", raw.decode(rogue="utf-8"))
    except TypeError:
        print(tag, "bad-TypeError")
