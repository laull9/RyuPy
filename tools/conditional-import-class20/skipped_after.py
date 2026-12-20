from origin import make, choose
class Factory: pass
if not choose():
    from origin import make as Factory
print(Factory is make, Factory() == 17)
