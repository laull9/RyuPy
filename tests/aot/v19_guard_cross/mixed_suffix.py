from grove import origin, side
print("named", origin, side.value, side.other)
import nested_origin
print("nested", nested_origin.callback())
def legacy_factory(x):
    def get(receiver):
        return x, receiver
    return get
legacy = legacy_factory(13)
bound = legacy.__get__(0)
print("legacy", bound.__func__ is legacy, bound.__self__ == 0, bound())
try:
    bound = nested_origin.callback.__get__(0)
except (AttributeError, NotImplementedError) as e:
    print("nested descriptor", type(e).__name__)
else:
    print("nested descriptor", bound.__func__ is nested_origin.callback)
