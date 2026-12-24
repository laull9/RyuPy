print("initialization effect")

def stable(x: int) -> int:
    return x + 1

def inside(x: int) -> int:
    return stable(x)

def replacement(x):
    return ("unfrozen", x)
