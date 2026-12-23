import subject as owner
import decoy
def inspect(owner):
    return owner.__dict__
dictionary=inspect(decoy)
print("shadow", decoy is not owner, dictionary is decoy.namespace(), dictionary["value"], owner.bump(41))
