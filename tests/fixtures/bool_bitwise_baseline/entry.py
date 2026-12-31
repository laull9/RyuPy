"""Ordinary Python exact-boolean bitwise baseline; no special adapters."""
import operator

def truthrow(mode, op, a, b, value):
    print("T", mode, op, repr(a), repr(b), type(value).__name__,
          repr(value), value is True, value is False)

truthrow("literal", "and", False, False, False & False)
truthrow("literal", "and", False, True, False & True)
truthrow("literal", "and", True, False, True & False)
truthrow("literal", "and", True, True, True & True)
truthrow("literal", "or", False, False, False | False)
truthrow("literal", "or", False, True, False | True)
truthrow("literal", "or", True, False, True | False)
truthrow("literal", "or", True, True, True | True)
truthrow("literal", "xor", False, False, False ^ False)
truthrow("literal", "xor", False, True, False ^ True)
truthrow("literal", "xor", True, False, True ^ False)
truthrow("literal", "xor", True, True, True ^ True)

def annotated(a: bool, b: bool) -> None:
    truthrow("annotated", "and", a, b, a & b)
    truthrow("annotated", "or", a, b, a | b)
    truthrow("annotated", "xor", a, b, a ^ b)

for a in (False, True):
    for b in (False, True):
        annotated(a, b)
        truthrow("ordinary", "and", a, b, a & b)
        truthrow("ordinary", "or", a, b, a | b)
        truthrow("ordinary", "xor", a, b, a ^ b)
        x = a
        x &= b
        truthrow("augmented", "and", a, b, x)
        x = a
        x |= b
        truthrow("augmented", "or", a, b, x)
        x = a
        x ^= b
        truthrow("augmented", "xor", a, b, x)

def introw(mode, op, a, b, value):
    print("I", mode, op, repr(a), repr(b), type(value).__name__, repr(value))

def intpairs(a, b):
    introw("direct", "and", a, b, a & b)
    introw("direct", "or", a, b, a | b)
    introw("direct", "xor", a, b, a ^ b)
    x = a
    x &= b
    introw("augmented", "and", a, b, x)
    x = a
    x |= b
    introw("augmented", "or", a, b, x)
    x = a
    x ^= b
    introw("augmented", "xor", a, b, x)

for a in (False, True):
    for b in (0, 1, 2, -7, (1 << 80) + 3, -(1 << 80) - 3):
        intpairs(a, b)
        intpairs(b, a)
intpairs(-7, (1 << 80) + 3)
intpairs((1 << 80) + 3, -7)

for a in (False, True):
    for b in (False, True):
        introw("old", "add", a, b, a + b)
        introw("old", "sub", a, b, a - b)
        introw("old", "mul", a, b, a * b)
        introw("old", "lshift", a, b, a << b)
        introw("old", "rshift", a, b, a >> b)

class Probe:
    def __and__(self, other):
        print("C", "and", other is True)
        return self
    def __or__(self, other):
        print("C", "or", other is True)
        return self
    def __xor__(self, other):
        print("C", "xor", other is True)
        return self
    def __rand__(self, other):
        print("C", "rand", other is True)
        return self
    def __ror__(self, other):
        print("C", "ror", other is True)
        return self
    def __rxor__(self, other):
        print("C", "rxor", other is True)
        return self
    def __iand__(self, other):
        print("C", "iand", other is True)
        return self
    def __ior__(self, other):
        print("C", "ior", other is True)
        return self
    def __ixor__(self, other):
        print("C", "ixor", other is True)
        return self

p = Probe()
print("R", "and", (p & True) is p)
print("R", "or", (p | True) is p)
print("R", "xor", (p ^ True) is p)
print("R", "rand", (True & p) is p)
print("R", "ror", (True | p) is p)
print("R", "rxor", (True ^ p) is p)
q = p
q &= True
print("R", "iand", q is p)
q = p
q |= True
print("R", "ior", q is p)
q = p
q ^= True
print("R", "ixor", q is p)
x = True
x &= p
print("R", "bool-iand-reflected", x is p)
x = True
x |= p
print("R", "bool-ior-reflected", x is p)
x = True
x ^= p
print("R", "bool-ixor-reflected", x is p)

# Existing module export scope is independently observed, not repaired here.
for name in ("and_", "or_", "xor", "iand", "ior", "ixor"):
    print("U", name, hasattr(operator, name))
print("finished boolean-bitwise")
