def make():
    class Owner:
        values=tuple(x+1 for x in (1,2))
    return Owner
print(make().values)
