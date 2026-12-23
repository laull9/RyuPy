class Other:
    def __call__(self,receiver):
        print("arbitrary getter")
        return 100
class Error(ValueError):
    item=property(Other())
obj=Error("test")
print(obj.item)
