# Compiled ordinary nested declarations. No generated source or external imports.
events = []


def make_pair():
    def bootstrap(*args, _owner=None, **kwargs):
        events.append(("enter", args, _owner is alias))
        before = _owner.__code__
        _owner.__code__ = forward.__code__
        # The current invocation is still the OLD body. A recursive call reads the new body.
        nested = alias(*args, **kwargs)
        events.append(("leave", before.co_name, _owner.__code__.co_name, _owner is alias))
        return nested

    def projected(user, path, count, *, mode, **extra):
        return handler(user, path, count, mode=mode, **extra)

    return bootstrap, projected


def primary(user, path, count, *, mode=None, **extra):
    events.append(("primary", user, path, count, mode, extra))
    return path


def alternate(user, path, count, *, mode=None, **extra):
    events.append(("alternate", user, path, count, mode, extra))
    return count


def failed(*args, **kwargs):
    raise LookupError("delegate")


wrapper, forward = make_pair()
alias = wrapper
handler = primary
defaults = (None, 7)
wrapper.__defaults__ = defaults
kw = wrapper.__kwdefaults__
kw["mode"] = "cold"
kw["_owner"] = wrapper
original = alias.__code__
print("before", original.co_name, original.co_argcount, original.co_kwonlyargcount, alias.__name__)
print("first", wrapper("A", tag=8), events)
print("after", wrapper is alias, wrapper.__name__, wrapper.__qualname__,
      alias.__code__ is forward.__code__, alias.__code__.co_argcount, alias.__code__.co_kwonlyargcount,
      alias.__defaults__ is defaults, alias.__kwdefaults__ is kw)
kw["mode"] = "new"
handler = alternate
print("next", wrapper("B", mode=None), alias("C", path="k", x=5))
alias.__defaults__ = (False, 0)
print("reset", wrapper("D"))
for invalid in range(3):
    try:
        if invalid == 0:
            alias()
        elif invalid == 1:
            alias(1, user=9)
        else:
            alias(1, 2, 3, 4)
    except TypeError as error:
        print("binding", invalid, str(error))
handler = failed
try:
    alias(2)
except LookupError as exc:
    print("raised", exc.args)
handler = primary
alias.__code__ = original
print("restored", wrapper.__code__ is original, alias("E"), events)
