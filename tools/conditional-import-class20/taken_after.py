from origin import make, choose
class Factory: pass
if choose():
    from origin import make as Factory
print(Factory is make, Factory() == 17)
