# 在活动的处理器内，原因表达式抛出的错误不得给目标追加伪帧或改写已有异常链。
def fail(error):
    raise error


def deliver(value, error):
    raise value from fail(error)


outer = RuntimeError("active")
saved = ValueError("untouched")
reason = KeyError("kept")
try:
    raise saved from reason
except ValueError as old:
    previous = old.__traceback__

marker = LookupError("expression")
try:
    raise outer
except RuntimeError:
    try:
        deliver(saved, marker)
    except LookupError as caught:
        print(caught is marker, caught.__context__ is outer)
        print(saved.__traceback__ is previous, saved.__context__ is None)
        print(saved.__cause__ is reason, saved.__suppress_context__)
