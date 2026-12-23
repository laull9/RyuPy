class Error(ValueError):
    @property
    def item(self):
        return 100
obj=Error("test")
try:
    obj.item=3
except AttributeError:
    print("missing setter")
try:
    del obj.item
except AttributeError:
    print("missing deleter")
print(obj.item)
