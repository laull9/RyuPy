import history
import builtins as native
actual=native.exec
history.held.append(actual)
def f():
    return 1
actual("new_name=91")
