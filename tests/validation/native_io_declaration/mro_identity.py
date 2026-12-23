import io
class Facade(io.TextIOWrapper):
    pass
for owner in (io.TextIOWrapper, io.StringIO, io.TextIOBase, Facade):
    first = owner.mro
    second = owner.mro
    print(first is second, first == second, first.__self__ is owner,
          first.__name__, first.__qualname__, getattr(first, "__class__", None) is type(first))
saved = Facade.mro
Facade.__qualname__ = "Renamed"
print(saved.__qualname__, Facade.mro.__qualname__)
