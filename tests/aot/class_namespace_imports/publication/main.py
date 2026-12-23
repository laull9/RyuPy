def peek():
    try:
        return Owner
    except NameError:
        return "unbound"
class Owner:
    seen=peek()
    import math as local
    value=local.sqrt(9)
print(Owner.seen, Owner.value)
