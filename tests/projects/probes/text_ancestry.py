"""独立类定义身份检查；必须在本轮 CPython 与临时 B 逐字节一致。"""
import io
import sys


class Journal(io.TextIOWrapper):
    def __del__(self):
        self.detach()


class Report(Journal):
    pass


class TextIOWrapper:
    pass


print(Journal.__base__ is io.TextIOWrapper, Report.__bases__[0] is Journal)
print(Report.__mro__ is Report.__mro__, Report.__mro__[2:] == io.TextIOWrapper.__mro__)
print(issubclass(Report, Journal), issubclass(Report, io.TextIOWrapper),
      issubclass(Report, io.TextIOBase), issubclass(Report, io.IOBase))
print(isinstance(sys.stdout, (Journal, Report)), isinstance(sys.stdout, io.TextIOWrapper))
print(isinstance(TextIOWrapper(), TextIOWrapper), issubclass(TextIOWrapper, io.TextIOWrapper))
