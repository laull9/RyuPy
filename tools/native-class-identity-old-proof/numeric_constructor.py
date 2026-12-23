import numbers
roots=[numbers.Number,numbers.Complex,numbers.Real,numbers.Rational,numbers.Integral]
for v in [True,0,2**100,0.5,complex(0,0.5),[],{},'x',object()]:
    print(type(v).__name__, [isinstance(v,c) for c in roots],[issubclass(type(v),c) for c in roots])
class Numeric:
    def __int__(self): return 1
    def __float__(self): return 2.0
    def __index__(self): return 3
class Child(Numeric): pass
print('before',issubclass(Numeric,numbers.Number),issubclass(Child,numbers.Rational))
print('register',numbers.Rational.register(Numeric) is Numeric)
print('after',isinstance(Child(),numbers.Rational),issubclass(Numeric,numbers.Real),issubclass(Child,numbers.Integral))
print('mro', [c.__name__ for c in Child.__mro__])
