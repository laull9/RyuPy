# 单列版本边界：3.9 裸抛恢复进入处理器时的旧链；3.12 使用当前头。
def repeat(value):
    try:
        raise value
    except ValueError as current:
        current.with_traceback(None)
        raise


error = ValueError("current")
try:
    repeat(error)
except ValueError as caught:
    tb = caught.__traceback__
    print(caught is error, tb.tb_lineno, tb.tb_next is None)
    if tb.tb_next is not None:
        print(tb.tb_next.tb_lineno, tb.tb_next.tb_next is None)
