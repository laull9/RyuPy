events = []
def calculate(x):
    events.append("old")
    return x + 1
def inside(x):
    return calculate(x)
