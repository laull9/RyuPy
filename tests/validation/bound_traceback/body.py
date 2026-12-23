# 由调用方提供真实 reraise，不修改函数正文。
def fail(error):
    raise error


def seed(error):
    try:
        fail(error)
    except ValueError as caught:
        return caught.__traceback__


def exercise(kind, error, requested):
    try:
        reraise(ValueError, error, requested)
    except ValueError as caught:
        tb = caught.__traceback__
        body = tb.tb_next
        print(kind, caught is error, body.tb_frame.f_code.co_name, body.tb_lineno,
              body.tb_next is requested, tb.tb_next is not requested)


def shadow(tb):
    raise LookupError("shadow")


def trap(self, tb):
    raise KeyError("trap")


class Custom(ValueError):
    pass


previous = ValueError("previous")
target = ValueError("target")
other = seed(previous)
old = seed(target)
print("distinct", old is not other, old.tb_next is not other.tb_next)
exercise("same", target, old)
exercise("replace", target, other)
exercise("clear", target, None)
exercise("both-empty", ValueError("fresh"), None)
exercise("construct", None, other)
print("preserved", previous.__traceback__ is other, old.tb_next.tb_next is None)

bound = target.with_traceback
print("bind", bound.__self__ is target, bound(other) is target, target.__traceback__ is other)
print("clear", bound(None) is target, target.__traceback__ is None)
bound(other)
for bad in (False, 0, "traceback", ValueError()):
    try:
        bound(bad)
    except TypeError as exc:
        print("bad", str(exc), target.__traceback__ is other)
try:
    reraise(ValueError, target, 11)
except TypeError as exc:
    print("invalid", exc.__traceback__.tb_next.tb_lineno, target.__traceback__ is other)
try:
    bound(tb=None)
except TypeError:
    print("keyword", target.__traceback__ is other)
try:
    bound()
except TypeError as exc:
    print("arity", str(exc), target.__traceback__ is other)

custom = Custom("custom")
saved = custom.with_traceback
custom.with_traceback = shadow
try:
    reraise(Custom, custom, other)
except LookupError as caught:
    print("instance", str(caught), custom.__traceback__ is None)
print("retained", saved(other) is custom, custom.__traceback__ is other)
second = Custom("second")
retained = second.with_traceback
Custom.with_traceback = trap
try:
    reraise(Custom, second, other)
except KeyError as caught:
    print("class", str(caught), second.__traceback__ is None)
retained(other)
exercise("bypass", second, other)

active = RuntimeError("active")
reason = KeyError("reason")
try:
    raise active
except RuntimeError:
    try:
        raise target.with_traceback(other) from reason
    except ValueError as current:
        print("chain", current is target, current.__cause__ is reason, current.__context__ is active,
              current.__suppress_context__, current.__traceback__.tb_next is other)
