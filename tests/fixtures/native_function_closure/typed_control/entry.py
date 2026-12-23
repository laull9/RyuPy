from numeric import bump
def make(value):
    def read():
        return value
    return read
f=make(9)
print("cold",f.__closure__[0].cell_contents,f(),bump(41))
