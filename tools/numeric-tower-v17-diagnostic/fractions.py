from fractions import Fraction
from numbers import Number, Complex, Real, Rational, Integral
from decimal import Decimal
x=Fraction(10,14)
y=Fraction(Decimal("0.125"))
print(type(x).__name__, x.numerator, x.denominator, y.as_integer_ratio())
print("tower",isinstance(x,Number),isinstance(x,Complex),isinstance(x,Real),isinstance(x,Rational),isinstance(x,Integral))
print("arithmetic",x+y,2*x,x/Fraction(5,7),hash(Fraction(2,1))==hash(2),Fraction(1,10)==0.1)
