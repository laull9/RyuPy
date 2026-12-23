"""独立 codec stream 生命周期；只有真实 BytesIO，不用消费者特化或析构模拟。"""
import codecs
import io

class Sentinel(Exception):
    pass

def closed_error(method, *args):
    try:
        method(*args)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("closed stream operation unexpectedly succeeded")

for label, text in (("utf8","字"), ("ascii","A"), ("latin1","Æ")):
    info = codecs.lookup(label)
    data = text.encode(label)
    for reader in (False, True):
        factory = info.streamreader if reader else info.streamwriter
        source = io.BytesIO(data if reader else b"")
        wrapper = factory(source)
        assert wrapper.stream is source and not wrapper.closed and not source.closed
        if reader:
            assert wrapper.read() == text
        else:
            assert wrapper.write(text) is None
            assert source.getvalue() == data
        close = wrapper.close
        assert close() is None and wrapper.closed and source.closed
        assert close() is None
        error = closed_error(wrapper.read if reader else wrapper.write, *([] if reader else [text]))
        assert wrapper.__enter__() is wrapper and wrapper.__exit__(None,None,None) is None
        print(label, reader, "direct", wrapper.closed, source.closed, error)

        source = io.BytesIO(data if reader else b"")
        wrapper = factory(source)
        with wrapper as result:
            assert result is wrapper and result.stream is source and not result.closed
            if reader:
                assert result.read() == text
            else:
                assert result.write(text) is None and source.getvalue() == data
        assert source.closed and wrapper.closed
        print(label, reader, "normal", wrapper.closed, source.closed)

        source = io.BytesIO(data if reader else b"")
        wrapper = factory(source)
        sentinel = Sentinel(label)
        try:
            with wrapper as result:
                assert result is wrapper and not source.closed
                raise sentinel
        except Sentinel as caught:
            assert caught is sentinel and wrapper.closed and source.closed
            print(label, reader, "exception", caught is sentinel, wrapper.closed, source.closed)
        else:
            raise AssertionError("context silently suppressed sentinel")
