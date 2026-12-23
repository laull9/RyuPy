import builtins as native
from builtins import eval as evaluate
from builtins import exec as run
def consume(code,g,l):
    return evaluate(code,g,l)
def via_module(code,g,l):
    return native.eval(code,g,l)
def direct(g,l):
    native.exec("result = quantity + 4",g,l)
def captured(change,g,l):
    native.exec("captured = quantity + 9",change(g),l)
def dynamic(source,g,l):
    run(source,g,l)
def implicit():
    run("marker = 1")
