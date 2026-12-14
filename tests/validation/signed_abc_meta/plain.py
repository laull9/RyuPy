from io import StringIO
class Ordinary:
    pass
class Child(Ordinary):
    pass
print(type(Ordinary) is type, type(Child) is type, Child.__class__ is type)
print(type(Child()) is Child, type(StringIO) is type, type(StringIO()) is StringIO)
