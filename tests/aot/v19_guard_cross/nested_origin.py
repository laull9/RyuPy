tag=5
namespace=globals()
def outer(x):
    def inner():
        return x+tag
    return inner
callback=outer(7)
