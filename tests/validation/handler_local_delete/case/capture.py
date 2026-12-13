# 独立 JIT：删除的是本帧私有槽，不是被捕获的 limit 或 func。
def wrap(func):
    limit = 0
    def wrapper(*args):
        nonlocal limit
        while True:
            try:
                return func(*args[limit:])
            except TypeError as te:
                tb = te.__traceback__
                if tb is None or te.__traceback__ is not tb:
                    raise RuntimeError('missing traceback')
                del tb
                if limit >= 2:
                    raise
                limit += 1
    return wrapper
