from origin import make
class Factory: pass
from origin import make as Factory
print(Factory is make, Factory() == 17)
