class Unsafe(int):
    def __new__(cls,value):
        return int.__new__(cls,value)
print(Unsafe(9))
