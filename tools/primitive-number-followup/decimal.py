from decimal import Decimal
x=Decimal("0.100")
try:
    print("Decimal",x.as_integer_ratio())
except NotImplementedError:
    print("Decimal unimplemented")
