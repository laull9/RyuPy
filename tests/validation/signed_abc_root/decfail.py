from abc import ABCMeta
Root=65
def fail(x):
    print("decorating",type(x) is ABCMeta,Root)
    raise ValueError("failed")
try:
    @fail
    class Root(metaclass=ABCMeta):
        pass
except ValueError as e:
    print(str(e),Root)
