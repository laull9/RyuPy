class Error(ValueError):
    item=property(str)
obj=Error("actual")
print(obj.item)
