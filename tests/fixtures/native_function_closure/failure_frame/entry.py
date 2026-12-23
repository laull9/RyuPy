def make(n,out,fail):
    value=n
    def read():
        return value
    out.append(read)
    if fail:
        raise ValueError()
    return read
held=[]
try:
    make(13,held,True)
except ValueError:
    print("failed")
fresh=make(29,held,False)
old=held[0]
a=old.__closure__[0]
b=fresh.__closure__[0]
print("distinct",old is not fresh,a is not b,a.cell_contents,b.cell_contents)
a.cell_contents=31
print("alive",old(),fresh())
old.__dict__["__closure__"]="fake"
print("descriptor",old.__closure__[0] is a,old.__dict__["__closure__"])
