import numbers
from numbers import Number, Complex, Real, Rational, Integral
from decimal import Decimal
from collections import deque
print("same", Number is numbers.Number, Complex is numbers.Complex, Real is numbers.Real, Rational is numbers.Rational, Integral is numbers.Integral)
print("subclass", issubclass(Integral,Rational),issubclass(Rational,Real),issubclass(Real,Complex),issubclass(Complex,Number),issubclass(Number,Real))
def report(x):
    print(type(x).__name__, isinstance(x,Number),isinstance(x,Complex),isinstance(x,Real),isinstance(x,Rational),isinstance(x,Integral),issubclass(type(x),Number),issubclass(type(x),Complex),issubclass(type(x),Real),issubclass(type(x),Rational),issubclass(type(x),Integral))
report(True)
report(42)
report(int("1000000000000000000000000000000000000000000000000000000"))
report(2.25)
report(complex(3,2))
report(Decimal("0.25"))
report(deque([1]))
report("42")
