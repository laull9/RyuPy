def target(x, extra=2):
    return ("original", x, extra)

def invoke(callback):
    return (target(callback(), 3), target(4))

def full(x):
    return target(x, 5)
