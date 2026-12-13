"""C0 手写执行链：直接对象调用、原生反向回调、新线程及关闭回调均留下具名帧。"""
import atexit
import threading


def direct_leaf():
    return 21


def direct_outer():
    return direct_leaf() * 2


def callback_leaf():
    return 7


def raising_leaf():
    raise ValueError('audit exception preserved')


def resumed_generator():
    yield 1
    yield 2


def thread_leaf():
    assert direct_leaf() == 21


def shutdown_leaf():
    print('audit shutdown observed', flush=True)


# 相同文件、短名，不同类/行；另复制一次只改限定名，另一次只改行号。
class First:
    def shared():
        return 3


class Second:
    def shared():
        return 5


def run_calls():
    assert First.shared() + Second.shared() == 8
    code = First.shared.__code__
    if hasattr(code, 'co_qualname'):  # 其他 ABI 的禁用审计对照不要求 3.11 新字段。
        assert type(First.shared)(code.replace(co_qualname='Other.shared'), globals())() == 3
    assert type(First.shared)(code.replace(co_firstlineno=998), globals())() == 3
    assert direct_outer() == 42
    assert native_callback(callback_leaf) == 7
    try:
        native_callback(raising_leaf)
    except ValueError as error:
        assert error.args == ('audit exception preserved',)
    else:
        raise AssertionError('native callback exception was lost')
    assert list(resumed_generator()) == [1, 2]
    worker = threading.Thread(target=thread_leaf)
    worker.start()
    worker.join()
    atexit.register(shutdown_leaf)
