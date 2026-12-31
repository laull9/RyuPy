# CP-only behavior, never compiled by RyuPy: actual user subclass repr overrides.
class IntegerDerived(int):
    def __repr__(self):
        return "int-subclass"
class FloatDerived(float):
    def __repr__(self):
        return "float-subclass"
a, b = IntegerDerived(42), FloatDerived(-0.0)
print("cp-only-subclass", repr(a), int.__repr__(a), repr(b), float.__repr__(b))
print("cp-only-bound", int.__repr__.__get__(a, IntegerDerived)(),
      float.__repr__.__get__(b, FloatDerived)())
print("cp-only-bool-own", int.__repr__ is bool.__repr__, int.__repr__(True), bool.__repr__(True))
