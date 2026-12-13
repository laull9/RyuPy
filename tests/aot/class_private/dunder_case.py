class __Caps:
    __tag__ = 3
    def __init__(self):
        self.__x__ = 4
    def check(self):
        return self.__tag__, self.__x__
class ___:
    __tag = 8
print(__Caps().check(), ___.__tag)
