import numbers
class Plain(numbers.Number): pass
print('nominal', isinstance(Plain(),numbers.Number),issubclass(Plain,numbers.Real))
for c in [numbers.Complex,numbers.Real,numbers.Rational,numbers.Integral]:
    print(c.__name__, sorted(c.__abstractmethods__))
    try:
        c()
    except TypeError:
        print('abstract')
try:
    numbers.Integral.register(numbers.Number)
except RuntimeError as e:
    print(type(e).__name__,str(e))
