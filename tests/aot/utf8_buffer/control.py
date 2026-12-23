"""CPython 接受的通用能力，候选仍须保守拒绝；不能把拒绝计为兼容。"""
from io import BytesIO, TextIOWrapper
def probe():
    b = BytesIO(b"ab")
    w = TextIOWrapper(b, encoding="utf-8")
    print(w.read(1))
    try: print(w.tell())
    except NotImplementedError: print("rejected opaque cookie")
    print(w.read())
    try:
        class Other(TextIOWrapper):
            pass
        print(Other is not TextIOWrapper)
    except NotImplementedError: print("rejected subclass")
    try: print(TextIOWrapper(BytesIO(), encoding="ascii").encoding)
    except NotImplementedError: print("rejected encoding")
probe()
