class Base:
    pass
class Owner(Base):
    values=tuple(x+1 for x in (1,2))
print(Owner.values)
