class Factory:
    pass
print(type(Factory()).__name__)
from origin import dispatch as Factory
print(Factory())
