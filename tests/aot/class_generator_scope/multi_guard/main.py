class Owner:
    values=tuple(x+y for x in (1,2) for y in (3,4))
print(Owner.values)
