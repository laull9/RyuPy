def keep(cls):
    return cls
@keep
class Owner:
    values=tuple(x+1 for x in (1,2))
print(Owner.values)
