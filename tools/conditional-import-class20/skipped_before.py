from origin import make, choose
if not choose():
    from origin import make as Factory
try:
    print(Factory is make, Factory() == 17)
except NameError:
    print('unbound')
class Factory: pass
print(Factory is make, Factory() == 17)
