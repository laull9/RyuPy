from decimal import Decimal
def report(x):
    try:
        print(type(x).__name__, x.as_integer_ratio())
    except AttributeError:
        print(type(x).__name__, "attribute")
    except NotImplementedError:
        print(type(x).__name__, "unimplemented")
    except OverflowError:
        print(type(x).__name__, "overflow")
    except ValueError:
        print(type(x).__name__, "valueerror")
report(True)
report(int("1000000000000000000000000000000000000000000000000000000"))
report(0.1)
report(-0.0)
report(1.25)
report(float("5e-324"))
report(float("1.7976931348623157e308"))
report(float("nan"))
report(float("inf"))
report(Decimal("0.100"))
