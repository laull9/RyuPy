# 在真实上游函数的下游显式抛出异常；此夹具不导入、替代或评价 codec。
import typing as t

failure = ValueError("sentinel")
token = object()
calls = []


class Stream:
    encoding = token
    errors = "strict"


def is_ascii_encoding(encoding):
    calls.append(encoding is token)
    raise failure


def _make_text_stream(*args, **kwargs):
    raise AssertionError("unexpected stream conversion")


def disabled(stream, fallback):
    return False


def unreachable(stream):
    raise AssertionError("unexpected reader lookup")


# UPSTREAM
try:
    _force_correct_text_stream(Stream(), None, None, disabled, unreachable)
except ValueError as error:
    first = error.__traceback__.tb_next
    second = first.tb_next
    last = second.tb_next
    print(error is failure, calls)
    print(first.tb_frame.f_code.co_name, first.tb_lineno)
    print(second.tb_frame.f_code.co_name, second.tb_lineno)
    print(last.tb_frame.f_code.co_name, last.tb_lineno, last.tb_next is None)
