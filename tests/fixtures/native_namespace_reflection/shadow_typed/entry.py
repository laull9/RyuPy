import subject as owner
import decoy
def inspect(owner):
    return owner.__dict__
print("shadow",inspect(decoy)["value"],owner.bump(41))
