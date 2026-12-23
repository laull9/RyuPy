"""Click 8.1.7 文本流独立探针。每次只跑一个场景，不加入固定项目计数。"""
import gc
import io
import sys
import time
import weakref

import click
from click._compat import _FixupStream, _NonClosingTextIOWrapper


TOKEN = "尾"
PAYLOAD = b"\xe5\xb0\xbe"


def check(condition, detail):
    if not condition:
        raise AssertionError(detail)


class Sink(io.BytesIO):
    """保留关闭前的写入事实；关闭后不读取 getvalue()。"""

    def __init__(self):
        super().__init__()
        self.events = []

    def write(self, data):
        self.events.append(bytes(data))
        return super().write(data)

    def flush(self):
        self.events.append("flush")
        return super().flush()

    def close(self):
        self.events.append("close")
        return super().close()


class Ordinary(io.TextIOWrapper):
    pass


def pending(raw, ordinary):
    cls = Ordinary if ordinary else _NonClosingTextIOWrapper
    stream = cls(raw, "utf-8", "strict", newline="", write_through=False)
    adapter = stream.buffer
    if ordinary:
        check(adapter is raw, "ordinary buffer")
    else:
        check(type(adapter) is _FixupStream and adapter._stream is raw, "Click adapter")
    check(stream.write(TOKEN) == 1, "short text write")
    check(not raw.closed and raw.getvalue() == b"" and not raw.events, "not pending")
    return stream


def collected(ref):
    # 不要求 del 语句即同步完成；观测不到回收时不得判为成功。
    deadline = time.monotonic() + 3
    while True:
        gc.collect()
        if ref() is None:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError("collection not observed within fence")
        time.sleep(0.01)


def retained(raw):
    check(not raw.closed and raw.getvalue() == PAYLOAD, "lost data or closed sink")
    check(raw.events == [PAYLOAD, "flush"], raw.events)
    check(raw.write(b"!") == 1 and raw.getvalue() == PAYLOAD + b"!", "binary marker")


def fail_flush(stream, raw, closing):
    def fault():
        raw.events.append("fault")
        raise OSError("before text flush")

    adapter = stream.buffer
    stream.flush = fault
    try:
        if closing:
            stream.close()
        else:
            stream.detach()
    except OSError as error:
        check(str(error) == "before text flush", "wrong failure")
    else:
        raise AssertionError("flush failure swallowed")
    finally:
        del stream.flush
    if closing:
        check(raw.closed and raw.events == ["fault", "close"], raw.events)
        return
    check(stream.buffer is adapter and not raw.closed, "failed detach lost ownership")
    check(raw.getvalue() == b"" and raw.events == ["fault"], "failed detach drained")
    check(stream.detach() is adapter, "retry returned a different adapter")
    check(not raw.closed and raw.getvalue() == PAYLOAD, "retry lost bytes")
    check(raw.events == ["fault", PAYLOAD, "flush"], raw.events)


def run(case):
    check(click.__version__ == "8.1.7", "wrong Click")
    raw = Sink()
    if case == "echo":
        # 说明为什么 echo(nl=False) 不能代替 pending 场景。
        stream = _NonClosingTextIOWrapper(raw, "utf-8", "strict", newline="")
        click.echo(TOKEN, file=stream, nl=False, color=False)
        retained(raw)
        stream.detach()
    else:
        stream = pending(raw, case == "ordinary")
        if case == "detach":
            adapter = stream.buffer
            check(stream.detach() is adapter, "wrong detached adapter")
            try:
                stream.write("x")
            except ValueError:
                pass
            else:
                raise AssertionError("write after detach")
            retained(raw)
        elif case in ("drop", "ordinary"):
            ref = weakref.ref(stream)
            alias = stream
            del stream
            gc.collect()
            check(ref() is alias and not raw.closed and not raw.events, "premature teardown")
            del alias
            collected(ref)
            if case == "ordinary":
                check(raw.closed and raw.events == [PAYLOAD, "flush", "close"], raw.events)
            else:
                retained(raw)
        elif case == "close":
            stream.close()
            check(raw.closed and raw.events == [PAYLOAD, "flush", "close"], raw.events)
        elif case in ("fault-detach", "fault-close"):
            fail_flush(stream, raw, case == "fault-close")
        else:
            raise ValueError(case)
    print(case, raw.closed, raw.events)


if __name__ == "__main__":
    run(sys.argv[1])
