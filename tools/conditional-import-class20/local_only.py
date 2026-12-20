from origin import make
class Factory: pass
def helper():
    from origin import make as Factory
    return Factory
print(helper() is make)
print(Factory is make, Factory() == 17)
