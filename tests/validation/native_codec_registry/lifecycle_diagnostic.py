"""独立真实旧红：每个生命周期阶段均执行，不能由首个缺属性遮盖其余控制。"""
import codecs
import io

class Sentinel(Exception):
    pass

def report(label, action, callback):
    try:
        print(label, action, "ok", callback())
    except (AttributeError, TypeError, ValueError, NotImplementedError) as error:
        print(label, action, "error", type(error).__name__, str(error))

def base_binding():
    stream = io.BytesIO()
    first = stream.close
    second = stream.close
    return (type(first).__name__, hasattr(first,"__self__"),
            getattr(first,"__self__",None) is stream, first is second, first == second)

def closed(factory):
    stream = io.BytesIO()
    wrapper = factory(stream)
    before = wrapper.closed
    stream.close()
    return (wrapper.stream is stream, before, wrapper.closed, stream.closed)

def direct(factory):
    stream = io.BytesIO()
    wrapper = factory(stream)
    method = wrapper.close
    result = method()
    return (result is None, method() is None, wrapper.closed, stream.closed,
            method.__self__ is stream, method == stream.close)

def normal(factory):
    stream = io.BytesIO()
    wrapper = factory(stream)
    with wrapper as value:
        identity = value is wrapper and value.stream is stream and not stream.closed
    return (identity, wrapper.closed, stream.closed)

def exceptional(factory):
    stream = io.BytesIO()
    wrapper = factory(stream)
    sentinel = Sentinel("marker")
    try:
        with wrapper as value:
            assert value is wrapper and value.stream is stream
            raise sentinel
    except Sentinel as actual:
        return (actual is sentinel, wrapper.closed, stream.closed)
    raise AssertionError("exceptional context silently suppressed sentinel")

def after_close(factory, reader):
    stream = io.BytesIO()
    wrapper = factory(stream)
    stream.close()
    try:
        if reader:
            wrapper.read()
        else:
            wrapper.write("A")
    except ValueError as error:
        return (wrapper.stream is stream, stream.closed, str(error))
    raise AssertionError("closed operation did not fail")

report("BytesIO", "binding", base_binding)
for label in ("utf8","ascii","latin1"):
    info = codecs.lookup(label)
    for reader in (False, True):
        factory = info.streamreader if reader else info.streamwriter
        key = label + (":reader" if reader else ":writer")
        report(key, "closed", lambda: closed(factory))
        report(key, "direct", lambda: direct(factory))
        report(key, "normal", lambda: normal(factory))
        report(key, "exceptional", lambda: exceptional(factory))
        report(key, "after-close", lambda: after_close(factory, reader))
