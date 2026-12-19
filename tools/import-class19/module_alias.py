import origin as Factory
print(Factory.dispatch())
class Factory:
    pass
print(type(Factory()).__name__)
