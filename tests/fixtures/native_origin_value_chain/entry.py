import larch
a,b,c,d=larch.reveal()
b.append(13)
print(a is c,a is larch.last,b is larch.second,a is b,d is None)
print(a,b,larch.seed.payload is b,larch.overwrite.replacement is a)
