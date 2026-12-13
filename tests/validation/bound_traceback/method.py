# 这里只测替换；旧实现必须在真实方法查找处抛 AttributeError。
try:
    raise KeyError("seed")
except KeyError as source:
    tail = source.__traceback__

target = ValueError("target")
try:
    reraise(ValueError, target, tail)
except AttributeError as error:
    print("unsupported", str(error), error.__traceback__.tb_next.tb_lineno)
except ValueError as caught:
    head = caught.__traceback__.tb_next
    print("selected", caught is target, head.tb_lineno, head.tb_next is tail)
