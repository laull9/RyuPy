def evaluate(code,g,l):
    return eval(code,g,l)
def capture(change,code,g,l):
    return eval(change(code),g,l)
