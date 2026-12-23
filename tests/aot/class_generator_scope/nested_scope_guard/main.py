class Owner:
    values=tuple((lambda: x) for x in (1,2))
print(Owner.values[0]())
