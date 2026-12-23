"""探针只改变调用方；不修改上游文件。"""
import io
from click._compat import _NonClosingTextIOWrapper, _FixupStream

def fault():
    raise ValueError("fault")

def check(close):
    raw = io.BytesIO()
    w = _NonClosingTextIOWrapper(raw, "utf-8", "strict", newline="")
    adapter = w.buffer
    assert type(w) is _NonClosingTextIOWrapper
    assert type(adapter) is _FixupStream
    assert adapter._stream is raw
    assert w._stream is adapter
    assert w.write.__self__ is w
    assert w.write("尾") == 1
    assert not raw.closed and raw.getvalue() == b""
    w.flush = fault
    try:
        if close:
            w.close()
        else:
            w.detach()
    except ValueError as exc:
        assert str(exc) == "fault"
    else:
        raise AssertionError("swallowed fault")
    del w.flush
    if close:
        print("close", raw.closed)
        return
    assert w.buffer is adapter and not raw.closed and raw.getvalue() == b""
    print("detach", w.detach() is adapter, raw.closed, raw.getvalue())
    assert raw.write(b"!") == 1
    try:
        w.write("x")
    except ValueError as exc:
        print("after", str(exc), raw.getvalue())
    else:
        raise AssertionError("unexpected reattach")

check(False)
check(True)
