import getopt


def shadow(value):
    return value


class Override(ValueError):
    def with_traceback(self, value):
        return self, value


class Static(ValueError):
    @staticmethod
    def with_traceback(value):
        return value


class Descriptor(ValueError):
    @property
    def with_traceback(self):
        print("read")
        return shadow


value = Override("x")
bound = value.with_traceback
print(value.with_traceback(11)[0] is value, bound(12)[1])
value.with_traceback = shadow
print(value.with_traceback(13), bound(14)[0] is value)
print(Static().with_traceback(15))
print(Descriptor().with_traceback(16))
option = getopt.GetoptError("msg")
saved = option.with_traceback
option.with_traceback = shadow
print(option.with_traceback(17), saved(None) is option)
option.with_traceback = None
try:
    option.with_traceback(None)
except TypeError:
    print("not callable")
del option.with_traceback
print(option.with_traceback(None) is option)
