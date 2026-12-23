"""独立比较真实原始与借用编码器流的绑定身份，不以同名函数冒充。"""
import codecs
import io

def arity_error(close, kwargs):
    try:
        if kwargs:
            close(value=1)
        else:
            close(1)
    except TypeError as exc:
        return str(exc)
    raise AssertionError("close accepted excess argument")

base = io.BytesIO()
first = base.close
second = base.close
assert first.__self__ is base and second.__self__ is base
assert first is not second and first == second and hash(first) == hash(second)
print(first.__name__, first.__qualname__, type(first).__name__, arity_error(first, False), arity_error(second, True), base.closed)
for label in ("utf8","ascii","latin1"):
    info = codecs.lookup(label)
    for factory in (info.streamreader, info.streamwriter):
        stream = io.BytesIO()
        wrapper = factory(stream)
        a = wrapper.close
        b = stream.close
        assert a.__self__ is stream and b.__self__ is stream and a is not b and a == b
        assert hash(a) == hash(b)
        assert a() is None and b() is None and stream.closed and wrapper.closed
        print(label, a.__name__, a.__qualname__, a == b, stream.closed)
