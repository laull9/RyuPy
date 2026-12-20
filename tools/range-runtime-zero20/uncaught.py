# 有界诊断：即使错误地接受零步长，也不会挂住。
def bounded_zero(begin: int, end: int, stride: int) -> int:
    for i in range(begin, end, stride):
        print("unexpected body", i)
        break
    else:
        print("unexpected else")
    return 0

bounded_zero(3, 0, 0)
