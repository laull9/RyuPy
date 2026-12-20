from origin import make, choose
if choose():
    from origin import make as Factory
print(Factory is make, Factory() == 17)
class Factory: pass
print(Factory is make, Factory() == 17)
