import default_subject as owner
from default_subject import target as saved

def replacement(x, extra=9):
    return ("replacement", x, extra)

def swap():
    print("argument")
    owner.target = replacement
    return 1

print("initial", owner.full(2))
print("mixed", owner.invoke(swap), owner.target is replacement, saved(4))
owner.target = saved
print("restore", owner.full(2))
