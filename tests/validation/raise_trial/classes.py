# 动态传入内建异常类：旧运行时把合法的原因类当成错误，不能只认进程成功。
def deliver(target, reason):
    raise target from reason


original = ValueError("saved")
try:
    deliver(original, KeyError)
except ValueError as caught:
    print(caught is original, type(caught.__cause__) is KeyError, caught.__suppress_context__)
except TypeError as wrong:
    print(str(wrong))
