# 版本边界：调用成功后的 __bool__ 抛错，3.9 跟随 if 行、3.12 跟随操作数行。
events = []
failure = ValueError("sentinel")
active = RuntimeError("active")


class Decision:
    def __bool__(self):
        events.append("bool")
        raise failure


def make():
    events.append("call")
    return Decision()


def choose():
    if (
        make()
    ):
        return True
    return False


try:
    raise active
except RuntimeError:
    try:
        choose()
    except ValueError as error:
        tb = error.__traceback__.tb_next
        print(events, error is failure, error.__context__ is active)
        print(tb.tb_frame.f_code.co_name, tb.tb_lineno)
        print(tb.tb_next.tb_frame.f_code.co_name, tb.tb_next.tb_lineno, tb.tb_next.tb_next is None)
