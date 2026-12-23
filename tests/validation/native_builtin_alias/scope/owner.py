import history
from builtins import exec as actual
history.held.append(actual)
def f():
    return 1
actual("new_name=91")
