import subject as owner
class Decoy:
    pass
def inspect(owner):
    return owner.__dict__
other=Decoy()
other.value=7
try:
    print("class-shadow",inspect(other)["value"],owner.bump(41))
except AttributeError as exc:
    print("class-dict-unavailable",type(exc).__name__,owner.bump(41))
