import sys
def target()->int:
    return 8
def direct_zero()->int:
    return target()
def replacement():
    return "legal no-parameter string"
owner=sys.modules["__main__"]
saved=owner.target
assert saved is target
print("initial",direct_zero())
owner.target=owner.target
print("same reference",direct_zero())
owner.target=replacement
assert owner.target is replacement
print("actual and internal",owner.target(),direct_zero(),saved())
owner.target=saved
print("restore",direct_zero())
