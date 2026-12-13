"""直接异常构造应与保存的别名一样，保留完整求值、身份和异常链。"""
events = []


def mark(label, value):
    events.append(label)
    return value


def fail():
    events.append("raise-in-call")
    raise RuntimeError("outer")


class Lazy:
    def __repr__(self):
        events.append("repr")
        return "custom"

    def __str__(self):
        events.append("str")
        return "display"


a = Lazy()
error = LookupError(mark("first", "missing"), mark("second", a))
print("constructed", events)
print("pair", error.args[0], len(error.args), str(error), events)
print("shape", LookupError().args, LookupError(None).args, ValueError("").args, TypeError(3, 4).args)
print("single", str(RuntimeError(a)), events)
try:
    LookupError(mark("again", "x"), fail(), mark("not reached", 3))
except RuntimeError as raised:
    print("aborted", raised.args)
print("after", events)
try:
    ValueError(mark("pos", 3), detail=mark("kw", 4))
except TypeError as rejected:
    print("kw-error", str(rejected), events)
try:
    raise ValueError("before")
except ValueError as cause:
    try:
        raise LookupError("after", a) from cause
    except LookupError as child:
        print("cause", child.__cause__ is cause, child.__context__ is cause, len(child.args), str(child))
print("star", Exception(*(1, None, 3)).args, RuntimeError(*("first", "last")).args)
print("key", KeyError("a", "b").args, str(KeyError("one")))
print("syntax", SyntaxError("here").args)
saved = LookupError
copy = saved("missing", a)
print("alias", copy.args == error.args, type(error) is saved, error.args[1] is a)
print("control", StopIteration(3, 4).value, SystemExit(3, 4).code)
try:
    assert False, None
except AssertionError as implicit:
    print("assert", implicit.args)


class Child(ValueError):
    pass


def mark(value):
    print("argument", value)
    return value


try:
    raise Child("tag", 4)
except ValueError as e:
    print("child", type(e) is Child, isinstance(e, Exception), e.args, str(e))
try:
    Child(mark("pos"), detail=mark("kw"))
except TypeError as e:
    print("rejected", type(e).__name__)
else:
    print("accepted")


class Tagged(ValueError):
    def __init__(self, message, *, detail):
        self.detail = detail


class Inherited(Tagged):
    pass


for cls in (Tagged, Inherited):
    err = cls(mark("value"), detail=mark("tag"))
    print("tagged", type(err) is cls, err.args, err.detail, str(err))
