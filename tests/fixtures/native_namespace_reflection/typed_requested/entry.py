import subject
try:
    print("requested",subject.__dict__["bump"](41))
except AttributeError:
    print("typed-reflection-refused")
print("typed",subject.bump(41))
