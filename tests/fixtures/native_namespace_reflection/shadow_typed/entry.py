import subject as owner
class Decoy:
    pass
def inspect(owner):
    return owner.__dict__
other=Decoy()
other.value=7
print("shadow",inspect(other)["value"],owner.bump(41))
