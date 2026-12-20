from origin import make, choose
class Factory: pass
try:
    if choose():
        raise ValueError("test")
except ValueError:
    from origin import make as Factory
print(Factory is make, Factory() == 17)
