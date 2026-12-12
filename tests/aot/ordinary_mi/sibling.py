# Two native sibling diamonds sharing the same left branch and ordinary ancestors.
class Base:
    def __call__(self, value):
        return self.convert(value)

    def chain(self):
        return "base"

class Scalar(Base):
    def convert(self, value):
        return self.cast(value)

    def chain(self):
        return "scalar/" + super().chain()

class Bounds(Scalar):
    def __init__(self, low, high, *, strict=False):
        self.low = low
        self.high = high
        self.strict = strict

    def convert(self, value):
        number = super().convert(value)
        if number < self.low:
            return self.lower()
        return min(self.high, number)

    def chain(self):
        return "bounds/" + super().chain()

class Whole(Scalar):
    cast = int

    def chain(self):
        return "whole/" + super().chain()

class Decimal(Scalar):
    cast = float

    def chain(self):
        return "decimal/" + super().chain()

class WholeBand(Bounds, Whole):
    def lower(self):
        return self.low + 1 if self.strict else self.low

class DecimalBand(Bounds, Decimal):
    def __init__(self, low, high, *, strict=False):
        if strict:
            raise TypeError("strict decimal bound")
        super().__init__(low, high, strict=strict)

    def lower(self):
        return self.low

for cls, branch in [(WholeBand, Whole), (DecimalBand, Decimal)]:
    print(cls.__bases__ == (Bounds, branch))
    print(cls.__mro__ == (cls, Bounds, branch, Scalar, Base, object))
    print(cls.convert is Bounds.convert, cls.cast is branch.cast)
    print(cls.__init__ is Bounds.__init__)
i = WholeBand(1, 7, strict=True)
f = DecimalBand(-0.75, 2.25)
print(i.chain(), f.chain())
print(i("0"), i("4"), i("9"))
print(f("-1"), f("1.5"), f("10"))
try:
    DecimalBand(0.0, 1.0, strict=True)
except TypeError as error:
    print(str(error))
