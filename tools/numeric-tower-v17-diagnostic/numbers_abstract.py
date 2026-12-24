import numbers
from abc import ABCMeta
for root in (numbers.Number,numbers.Complex,numbers.Real,numbers.Rational,numbers.Integral):
    print(root.__name__,root.__module__,type(root) is ABCMeta, sorted(root.__abstractmethods__),[x.__name__ for x in root.__mro__])
    try:
        value=root()
        print("constructed",type(value) is root, isinstance(value,numbers.Number))
    except TypeError:
        print("abstract")
try:
    numbers.Integral.register(numbers.Number)
except RuntimeError:
    print("cycle rejected")
print("fixed",issubclass(numbers.Number,numbers.Integral))
