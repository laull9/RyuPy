class Handler:
    def __call__(self, key, value):
        print("callback", key, value)
class Container:
    __setattr__ = Handler()
x = Container()
try:
    x.v = 3
except NotImplementedError:
    print("unsupported")
print(hasattr(x, "v"))
