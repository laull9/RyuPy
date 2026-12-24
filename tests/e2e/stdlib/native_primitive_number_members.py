def report(x):
    print("type", type(x).__name__)
    try:
        r=x.real
        print("real", r, type(r).__name__, r is x)
    except AttributeError:
        print("missing real")
    try:
        i=x.imag
        print("imag", i, type(i).__name__)
    except AttributeError:
        print("missing imag")
    try:
        print("fraction", x.numerator, x.denominator, type(x.numerator).__name__, x.numerator is x)
    except AttributeError:
        print("missing rational")
    try:
        c=x.conjugate()
        print("conjugate", c, type(c).__name__, c is x)
    except AttributeError:
        print("missing conjugate")
report(True)
report(int("1000000000000000000000000000000000000000000000000000000"))
report(-1.25)
report(-0.0)
report(complex(2,-3))
