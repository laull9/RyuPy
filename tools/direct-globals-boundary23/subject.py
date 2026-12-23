counter = 7

def namespace():
    return globals()

def current():
    return counter

def write(value):
    global counter
    counter = value
